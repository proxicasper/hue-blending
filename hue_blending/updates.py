"""New versions: notices them, brings them, and puts them in place when Krita closes. This is all that ever goes online.

Only when the user wants it, GitHub is asked once a day what the newest release is. That sends nothing about the user or
the drawings, though GitHub sees the address of the computer, as every website does. As long as PROJECT in release.py is
empty, none of this is there.
"""
import hashlib
import io
import json
import os
import re
import shutil
import stat
import time
import zipfile

from krita import Krita
from PyQt5.QtCore import QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication, QMessageBox

from .krita_folder import resource_folder
from .language import said
from .release import PROJECT, TITLE, VERSION, WHERE
from .settings import keep, setting

NAME = __package__
WANTED, LAST, FOUND = "updates", "updates_looked", "updates_found"       # settings
NEWEST = "/releases/latest"
DAY, SOON, AGAIN = 24 * 3600, 4000, 20000       # seconds; milliseconds before the first look, and until the next try
LARGEST_ANSWER, LARGEST, UNPACKED, MOST = 1 << 20, 50 << 20, 200 << 20, 3000        # bytes, and files
TIMEOUT = 30000
PART = r"(?!\.)[\w .()+-]+"
FILE = re.compile(r"%s(/%s)+|%s\.(desktop|action)" % (NAME, PART, NAME))
NEEDED = (NAME + "/__init__.py", NAME + "/release.py", NAME + ".desktop", NAME + ".action")


class NoUpdate(Exception):
    """The text is for the user."""


def api():
    return PROJECT.replace("https://github.com/", "https://api.github.com/repos/") + NEWEST


def ours(address):
    """Whether that is a download of the same people. The project itself may have another name by now."""
    return str(address).startswith(PROJECT.rpartition("/")[0] + "/") and "/releases/download/" in address


def numbers(version):
    """(1, 2) of "v1.2", or None if it is something else."""
    found = re.fullmatch(r"v?(\d{1,6}(?:\.\d{1,6}){0,3})", str(version))
    return tuple(int(part) for part in found[1].split(".")) if found else None


def newer(version):
    now, then = numbers(version), numbers(VERSION)
    long = max(len(now or ()), len(then))
    return now is not None and now + (0,) * (long - len(now)) > then + (0,) * (long - len(then))


def read_answer(data):
    """{version, address, sum} of the newest release, or None if that is not newer. GitHub adds the sum itself."""
    try:
        release = json.loads(data)
        file = next(file for file in release["assets"] if file["name"] == NAME + ".zip")
        version, address, digest = release["tag_name"], file["browser_download_url"], file["digest"]
    except (ValueError, LookupError, TypeError, StopIteration):
        raise NoUpdate("There is no version to download yet.") from None
    if not newer(version):
        return None
    if not ours(address) or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(digest)):
        raise NoUpdate("The new version cannot be checked, so it was not downloaded.")
    return {"version": version.lstrip("v"), "address": address, "sum": digest[7:]}


# -- putting it in place ----------------------------------------------------------------
def home():
    """Where Krita has its add-ons."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def unpack(data, found, folder):
    """Into a folder beside this add-on, for put_in_place. Nothing in the file decides where it goes."""
    if hashlib.sha256(data).hexdigest() != found["sum"]:
        raise NoUpdate("The download was damaged. Please try again.")
    target = os.path.join(folder, NAME + ".part")
    shutil.rmtree(target, ignore_errors=True)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = [part for part in archive.infolist() if not part.is_dir()]
            names = {part.filename for part in files}
            fine = (len(files) <= MOST and sum(part.file_size for part in files) <= UNPACKED and names.issuperset(NEEDED)
                    and all(FILE.fullmatch(part.filename) and not stat.S_ISLNK(part.external_attr >> 16) for part in files))
            if not fine or ('"%s"' % found["version"]).encode() not in archive.read(NAME + "/release.py"):
                raise NoUpdate("The new version is not packed as it should be, so it was not installed.")
            for part in files:
                place = os.path.join(target, *part.filename.split("/"))
                os.makedirs(os.path.dirname(place), exist_ok=True)
                with open(place, "wb") as file:
                    file.write(archive.read(part))
        ready = os.path.join(folder, NAME + ".new")
        shutil.rmtree(ready, ignore_errors=True)
        os.rename(target, ready)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError):
        raise NoUpdate("The download was damaged. Please try again.") from None
    except OSError:
        raise NoUpdate("The new version could not be saved.") from None


def is_ready(folder=None):
    return os.path.isdir(os.path.join(folder or home(), NAME + ".new"))


def put_in_place(folder=None, actions=None):
    """When Krita closes, as it still reads from the old files until then. The old version stays if anything goes wrong."""
    folder, actions = folder or home(), actions or os.path.join(resource_folder(), "actions")
    new, old, now = (os.path.join(folder, NAME + ending) for ending in (".new", ".old", ""))
    if not is_ready(folder):
        return
    try:
        shutil.rmtree(old, ignore_errors=True)
        os.rename(now, old)
        try:
            os.rename(os.path.join(new, NAME), now)
        except OSError:
            os.rename(old, now)
            return
        os.makedirs(actions, exist_ok=True)
        os.replace(os.path.join(new, NAME + ".desktop"), os.path.join(folder, NAME + ".desktop"))
        shutil.copyfile(os.path.join(new, NAME + ".action"), os.path.join(actions, NAME + ".action"))
    except OSError:
        pass            # Windows keeps files that are open. The next time, then
    if os.path.isfile(os.path.join(now, "__init__.py")) and not os.path.isdir(os.path.join(new, NAME)):
        shutil.rmtree(new, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)


def watch_the_end():
    """For an add-on that isn't told otherwise when Krita closes. Gives what has to be kept."""
    notifier = Krita.instance().notifier()
    notifier.setActive(True)
    notifier.applicationClosing.connect(put_in_place)
    return notifier


# -- asking and bringing ------------------------------------------------------------------
class Updates:
    def __init__(self, tell, idle=lambda: True, changed=lambda: None):
        """tell(text): a short message, idle(): whether nobody is drawing now, changed(): offer() says something else"""
        self.message, self.idle, self.changed = tell, idle, changed
        self.net = None
        self.reply = self.then = None       # what is on its way, and what gets it
        self.largest = 0
        self.says = ""                      # how the last try went
        self.started = False

    def found(self):
        """The newer version that is known of, or None."""
        found = setting(FOUND, None)
        return found if isinstance(found, dict) and newer(found.get("version")) else None

    def begin(self, asks=False):
        """Look a little later, once each time Krita runs. asks: whether that may ask for permission"""
        if PROJECT and not self.started and (asks or setting(WANTED, False)):
            self.started = True
            QTimer.singleShot(SOON, self.look)

    def look(self):
        """By itself, and only while nobody is drawing."""
        if not self.idle() or QApplication.activeModalWidget() is not None:
            QTimer.singleShot(AGAIN, self.look)
            return
        if setting(WANTED, None) is None:
            keep(WANTED, self.ask())
        if not setting(WANTED, False) or is_ready():
            return
        if abs(time.time() - setting(LAST, 0)) > DAY:
            self.check(quiet=True)
        else:
            self.tell()

    @staticmethod
    def ask():
        box = QMessageBox(QMessageBox.Question, said("Updates"), said("Look for new versions of %s?" % TITLE),
                          QMessageBox.NoButton, QApplication.activeWindow())
        box.setInformativeText(said("Once a day it asks GitHub whether there is one. Nothing about you or your drawings is sent."))
        box.addButton(said("No thanks"), QMessageBox.RejectRole)
        yes = box.addButton(said("Yes"), QMessageBox.AcceptRole)
        box.exec_()
        box.deleteLater()
        return box.clickedButton() is yes

    def tell(self):
        if self.found():
            self.message("%s %s is out. %s" % (TITLE, self.found()["version"], said(WHERE)))

    def check(self, quiet=False):
        def answered(data):
            keep(LAST, int(time.time()))
            keep(FOUND, read_answer(data))
            self.says = "" if self.found() else "Up to date"
            if quiet:
                self.tell()
        self.get(api(), LARGEST_ANSWER, answered, "Looking...")

    def bring(self):
        """Download the version that was found."""
        found = self.found()
        if found is None or not ours(found["address"]):
            return
        if os.path.islink(os.path.join(home(), NAME)) or not os.access(home(), os.W_OK):
            self.read_more()
            return

        def came(data):
            unpack(data, found, home())
            self.says = ""
            self.message("%s %s is ready. Restart Krita to use it" % (TITLE, found["version"]))
        self.get(found["address"], LARGEST, came, "Downloading...")

    @staticmethod
    def read_more():
        QDesktopServices.openUrl(QUrl(PROJECT + NEWEST))

    def get(self, address, largest, then, says):
        from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkRequest      # only here, so that nobody else needs it
        if self.reply is not None:
            return
        if self.net is None:
            self.net = QNetworkAccessManager(QApplication.instance())
        request = QNetworkRequest(QUrl(address))
        request.setHeader(QNetworkRequest.UserAgentHeader, TITLE)
        request.setRawHeader(b"Accept-Language", b"en")         # or Qt tells the language of the computer
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(TIMEOUT)
        self.says, self.largest, self.then = says, largest, then
        self.reply = self.net.get(request)
        self.reply.downloadProgress.connect(self.watch)
        self.reply.finished.connect(self.finish)
        self.changed()

    def watch(self, came, whole):
        if max(came, whole) > self.largest:
            self.reply.abort()

    def finish(self):
        reply, self.reply = self.reply, None
        try:
            if reply.error() == reply.ContentNotFoundError:
                raise NoUpdate("There is no version to download yet.")
            if reply.error() != reply.NoError or reply.bytesAvailable() > self.largest:
                raise NoUpdate("GitHub could not be reached.")
            self.then(bytes(reply.readAll()))
        except NoUpdate as problem:
            self.says = str(problem)
        finally:
            reply.deleteLater()
        self.changed()

    def offer(self):
        """What can be done now, as (words, what to call or None, a word beside it)."""
        if is_ready():
            return "The new version is ready", None, "Restart Krita"
        if self.reply is not None:
            return self.says, None, None
        found = self.found()
        if found is None:
            return "Check for updates", self.check, self.says or VERSION
        return "Update", self.bring, self.says or found["version"]
