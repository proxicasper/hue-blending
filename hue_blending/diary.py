"""Short notes of what this add-on is doing, for when Krita stops working and leaves no word about it.

They are in Krita's resource folder: ..._diary.txt is of this time. If Krita did not close as usual,
the next start keeps that one as ..._crash.txt, the file to send along with a bug report.
Nothing personal goes in: no names of files, brushes or people, and nothing of the drawing.
"""
import faulthandler
import os
import re
import time

from krita import Krita
from PyQt5.QtCore import QT_VERSION_STR, QSysInfo
from PyQt5.QtWidgets import QApplication

from .krita_folder import resource_folder

LIMIT, KEPT = 200_000, 20_000       # bytes; when there are more, only the last ones stay
STUCK = 15          # seconds without a sign of life, during a stroke, until it notes where Krita is
CLOSED = "closed as usual"
_file = None
_alive = 0.0        # when watch() was last told that all is well, 0 while it does not watch


def place(which):
    return os.path.join(resource_folder(), "%s_%s.txt" % (__package__, which))


def start():
    global _file
    try:
        keep_crash()
        _file = open(place("diary"), "wb", buffering=0)     # every note is out at once, whatever happens next
    except OSError:
        return          # it goes without
    note(__package__, "| Krita", Krita.instance().version(), "| Qt", QT_VERSION_STR, "|", QSysInfo.prettyProductName(),
         QSysInfo.kernelVersion(), QSysInfo.currentCpuArchitecture())
    if not faulthandler.is_enabled():
        faulthandler.enable(_file)
    QApplication.instance().aboutToQuit.connect(close)


def keep_crash():
    """Keep what was noted last time, unless Krita closed as usual."""
    try:
        with open(place("diary"), encoding="utf-8", errors="replace") as file:
            words = file.read()
    except FileNotFoundError:
        return
    if words and not words.rstrip().endswith(CLOSED):
        with open(place("crash"), "w", encoding="utf-8") as file:
            file.write(re.sub(r'File ".*[\\/]', 'File "', words))       # folders can have someone's name in them


def note(*words):
    if _file is None:
        return
    try:
        if os.fstat(_file.fileno()).st_size > LIMIT:
            shorten()
        _file.write(("%s %s\n" % (time.strftime("%H:%M:%S"), " ".join(map(str, words)))).encode())
    except OSError:
        pass            # a full disk is no reason to stop drawing


def shorten():
    with open(place("diary"), "rb") as file:
        first = file.readline()
        file.seek(-KEPT, os.SEEK_END)
        file.readline()             # the rest of a line
        last = file.read()
    _file.seek(0)
    _file.truncate()
    _file.write(first + last)


def watch():
    """Krita is alive. If this is not said again in time, note where it got stuck."""
    global _alive
    now = time.monotonic()
    if _file is not None and now - _alive > 1:          # it starts a thread each time
        _alive = now
        faulthandler.dump_traceback_later(STUCK, file=_file)


def watch_no_more():
    global _alive
    if _alive:
        _alive = 0.0
        faulthandler.cancel_dump_traceback_later()


def close():
    global _file
    watch_no_more()
    note(CLOSED)
    if _file is not None:
        faulthandler.disable()
        _file.close()
        _file = None
