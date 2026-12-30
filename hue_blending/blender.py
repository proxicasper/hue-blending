"""Turns the brush in use into one that blends, for as long as it is switched on.

While it is off, this does nothing at all: no timer runs and no events are looked at.
"""
import time

from krita import Krita
from PyQt5.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from . import krita_app
from .paint_smudge import CARRIERS, LAND, LIFT, MOVE, PaintSmudge, mixing_style, next_style
from .settings import keep, setting

LOOK = 200          # milliseconds between two looks at which brush is in use,
AWAKE, ASLEEP = 1.0, 2.0        # for so many seconds after something was pressed. Then only every so many seconds
TOLD = 2000         # how long a message stays on the picture
WATCHED = frozenset(LAND + MOVE + LIFT)
PRESSED = frozenset(LAND + LIFT + (QEvent.KeyPress, QEvent.KeyRelease, QEvent.Wheel))


def blended_elsewhere():
    """Whether another add-on with hue blending of its own is in use. Nothing should be blended twice."""
    studios = (getattr(extension, "studio", None) for extension in Krita.instance().extensions())
    return any(getattr(studio, "shown", False) for studio in studios)


def tell(words):
    view = krita_app.view()
    if view is not None:
        view.showFloatingMessage(words, QIcon(), TOLD, 1)


class Blender(QObject):
    changed = pyqtSignal()      # the switch, the mode or what status() says

    def __init__(self):
        super().__init__()
        keep("paint_mixing", False)     # a brush that does not paint would be a riddle after starting Krita
        self.smudge = PaintSmudge(lambda: not self.other_tool())
        self.pressed, self.said = False, ""
        self.used = self.looked = 0.0       # when something was pressed last, and when we looked last
        self.timer = QTimer(self)
        self.timer.setInterval(LOOK)
        self.timer.timeout.connect(self.look)

    # -- what can be chosen -----------------------------------------------------
    @property
    def on(self):
        return setting("paint_mixing", False)

    def switch(self):
        if self.smudge.busy():          # a stroke has to end the way it began
            return
        self.smudge.switch()
        if self.on and self.missing():
            self.smudge.switch()
            tell(self.missing())
        elif self.on:
            self.smudge.forget()        # the brush may have been changed since
            self.used = time.monotonic()
            QApplication.instance().installEventFilter(self)
            self.timer.start()
            tell("Hue blending on")
        else:
            self.pressed = False
            self.timer.stop()
            QApplication.instance().removeEventFilter(self)
            tell("Hue blending off")
        self.changed.emit()

    def set_mode(self, name):
        keep("mixing_style", name)
        self.changed.emit()

    def next_mode(self):
        next_style()
        tell("Hue blending: " + mixing_style())
        self.changed.emit()

    def switch_layers(self):
        keep("blend_layers", not setting("blend_layers", True))
        tell("Blending across layers" if setting("blend_layers", True) else "Blending one layer")
        self.changed.emit()

    # -- whether it can blend ---------------------------------------------------
    def missing(self):
        """What this computer or this Krita lacks, in words."""
        if self.smudge.card is False:
            return "Hue blending cannot use the graphics card of this computer."
        if self.smudge.card and self.smudge.carrier is None:
            return "Hue blending needs one of these brushes of Krita's: " + " or ".join(CARRIERS)
        return ""

    @staticmethod
    def other_tool():
        """What is in use instead of a brush that could blend, in words."""
        if blended_elsewhere():
            return "Another add-on does the hue blending now."
        if not krita_app.is_tool(krita_app.BRUSH_TOOL):
            return "Choose the Freehand Brush tool."
        if krita_app.action("erase_action").isChecked():
            return "The eraser is on."
        return ""

    def status(self):
        if not self.on:
            return self.missing() or "Off: your brush paints as usual."
        return self.other_tool() or self.smudge.obstacle() or "On: your brush blends."

    # -- while it is on ---------------------------------------------------------
    def look(self):
        """Get to know the brush, unless something is going on."""
        now = time.monotonic()
        if self.smudge.busy() or now - self.used > AWAKE and now - self.looked < ASLEEP:
            return
        self.looked = now
        if self.status() != self.said:
            self.said = self.status()
            self.changed.emit()
        if not (self.pressed or QApplication.mouseButtons() != Qt.NoButton or QApplication.activeModalWidget()
                or QApplication.activePopupWidget()):
            self.smudge.learn()

    def eventFilter(self, thing, ev):
        """Shows every stroke on the picture to the blending first. Krita always gets it as well."""
        kind = ev.type()
        if kind in PRESSED:
            self.used = time.monotonic()
        if kind in WATCHED and thing.isWidgetType() and krita_app.is_canvas(thing):
            if kind in LAND:
                self.pressed = True
                obstacle = ev.button() == Qt.LeftButton and not self.other_tool() and self.smudge.obstacle()
                if obstacle:
                    tell(obstacle)
            elif kind in LIFT:
                self.pressed = False
            self.smudge.see(thing, ev, kind)
        return False
