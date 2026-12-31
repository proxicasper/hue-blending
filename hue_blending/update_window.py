"""New versions with Krita's own windows, for the add-ons that have no page of their own for it."""
from krita import Krita
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QCheckBox, QMessageBox

from .language import said
from .release import TITLE
from .settings import keep, setting
from .updates import WANTED, Updates, watch_the_end

ACTION = "%s: check for updates" % TITLE
TOLD = 5000         # milliseconds a message stays on the picture


def view():
    window = Krita.instance().activeWindow()
    found = window.activeView() if window else None
    return found if found is not None and found.document() is not None else None


def tell(words):
    if view() is not None:
        view().showFloatingMessage(said(words), QIcon(), TOLD, 1)


class UpdateWindow:
    def __init__(self, changed=lambda: None):
        """changed(): what label() says is something else"""
        self.follow, self.asked = changed, False        # asked: someone waits for the answer
        self.updates = Updates(tell, self.idle, self.changed)
        self.begin = self.updates.begin
        self.closing = watch_the_end()
        self.begin()

    @staticmethod
    def idle():
        return view() is not None and not QApplication.mouseButtons()

    def label(self):
        """For a button that opens this."""
        words, call, more = self.updates.offer()
        return "%s: %s" % (words, more) if call is None and more else "%s to %s" % (words, more) if self.updates.found() and call else words

    def open(self):
        """Look now, and tell what came of it."""
        self.asked = True
        self.updates.check() if self.updates.offer()[1] else self.changed()

    def changed(self):
        self.follow()
        if self.asked and self.updates.reply is None:
            self.asked = False
            QTimer.singleShot(0, self.answer)

    def answer(self):
        words, call, more = self.updates.offer()
        found = self.updates.found() if call else None
        box = QMessageBox(QMessageBox.NoIcon, TITLE, "", QMessageBox.NoButton, QApplication.activeWindow())
        daily = QCheckBox(said("Look for new versions once a day"))
        daily.setChecked(setting(WANTED, False))
        box.setCheckBox(daily)
        update = news = None
        if found:
            box.setText("%s %s is out." % (TITLE, found["version"]))
            box.setInformativeText(said(self.updates.says))         # what went wrong, if anything did
            box.setEscapeButton(box.addButton(said("Later"), QMessageBox.RejectRole))
            news = box.addButton(said("What's new"), QMessageBox.HelpRole)
            update = box.addButton(said("Update"), QMessageBox.AcceptRole)
            box.setDefaultButton(update)
        else:
            box.setText(said(more if call else words))
            box.setInformativeText("" if call else said(more or ""))
            box.addButton(QMessageBox.Ok)
        box.exec_()
        pressed = box.clickedButton()
        keep(WANTED, daily.isChecked())
        box.deleteLater()
        if update is not None and pressed is update:
            self.updates.bring()
            self.asked = self.updates.reply is not None
        elif news is not None and pressed is news:
            self.updates.read_more()
