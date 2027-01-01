"""The pad to try a brush on: Krita's own scratch pad, borrowed for a while."""
import math
from contextlib import nullcontext

from PyQt5 import sip
from PyQt5.QtCore import QEvent, QPointF, Qt, QTimer
from PyQt5.QtGui import QTabletEvent
from PyQt5.QtWidgets import QApplication, QWidget

from .krita_app import part, slot, view

LINES, POINTS = 12, 600         # how much of what was drawn on the pad is painted again after a change
STEPS, HIDDEN = 60, 210
KINDS = {QEvent.TabletPress: "press", QEvent.TabletMove: "move", QEvent.TabletRelease: "lift",
         QEvent.MouseButtonPress: "press", QEvent.MouseMove: "move", QEvent.MouseButtonRelease: "lift"}
MOUSE = 1.0, 0, 0, 0.0          # pressure, tilt to both sides and rotation, as Krita paints with a mouse
SEND = {"press": QEvent.TabletPress, "move": QEvent.TabletMove, "lift": QEvent.TabletRelease}


class Pad(QWidget):
    """Krita's scratch pad in a frame of ours."""
    owners = {}         # {kind: the part of Krita that has one}. Looking for that takes a while, so only once
    painting = False    # whether we draw on one ourselves just now: nobody pressed there then

    def __init__(self):
        super().__init__()
        self.pad = self.gap = self.line = None
        self.lines = []
        self.sampled = True         # whether there is a stroke of ours on it, until it is cleared
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(120)
        self.soon.timeout.connect(lambda: self.paint_again())

    def borrow(self, zooms=True):
        """zooms: like the picture, as Krita has it. If not, a brush is as many points across as its size says."""
        self.pad = self.free_one()
        self.gap, self.limits = QWidget(), (self.pad.minimumSize(), self.pad.maximumSize())
        self.pad.setMinimumSize(0, 0)
        self.pad.setMaximumSize(16777215, 16777215)
        self.home = self.pad.parentWidget().layout()
        self.home.replaceWidget(self.pad, self.gap)
        self.pad.setParent(self)
        self.resizeEvent(None)
        self.pad.show()
        if not zooms:
            self.enlarge(1.0)
        self.pad.installEventFilter(self)
        self.lines, self.sampled = [], True
        self.soon.start(300)

    @staticmethod
    def free_one():
        """Krita has two of them, so one can be painted on while the other is on the screen."""
        for kind in ("KisPresetSaveWidget", "KisPaintOpPresetsEditor"):
            if kind not in Pad.owners or sip.isdeleted(Pad.owners[kind]):
                Pad.owners[kind] = part(kind)
            found = [w for w in Pad.owners[kind].findChildren(QWidget) if w.metaObject().className() == "KisScratchPad"]
            if found:
                return found[0]
        raise RuntimeError("no scratch pad is free")

    def resizeEvent(self, _ev):
        """Krita draws a dashed square in the corner of the pad, so that corner stays out of sight."""
        if self.pad is not None:
            self.pad.setGeometry(-HIDDEN, -HIDDEN, self.width() + HIDDEN, self.height() + HIDDEN)

    def give_back(self):
        if self.pad is None:
            return
        self.soon.stop()
        self.pad.removeEventFilter(self)
        self.wipe()
        if view() is not None:
            self.enlarge(view().canvas().zoomLevel() / self.devicePixelRatioF())
        self.home.replaceWidget(self.gap, self.pad)
        self.pad.setMinimumSize(self.limits[0])
        self.pad.setMaximumSize(self.limits[1])
        self.gap.deleteLater()
        self.pad = self.gap = self.line = None
        self.lines = []

    def enlarge(self, scale):
        slot(self.pad, "setOnScreenResolution", float(scale), float(scale))

    def wipe(self):
        slot(self.pad, "fillDefault")

    def clear(self):
        self.lines, self.sampled = [], False
        self.paint_again()

    def lending(self):
        """What the brush gets for as long as a stroke begins. Krita looks at it only then."""
        return nullcontext()

    def eventFilter(self, pad, ev):
        """Remember what is drawn, to paint it again with new settings."""
        what = KINDS.get(ev.type())
        if what is None or Pad.painting:
            return False
        if ev.type() not in SEND.values() and ev.button() == Qt.RightButton:
            return True
        held = (ev.pressure(), ev.xTilt(), ev.yTilt(), ev.rotation()) if ev.type() in SEND.values() else MOUSE
        if what == "press":
            self.line = []
            Pad.painting = True
            try:
                with self.lending():
                    QApplication.sendEvent(pad, ev)
            finally:
                Pad.painting = False
        if self.line is not None and len(self.line) < POINTS:
            self.line.append((QPointF(ev.pos()), *held))
        if what == "lift" and self.line:
            self.lines = (self.lines + [self.line])[-LINES:]
            self.line = None
        return what == "press"

    def sample(self, middle=0.16, deep=0.07, way=lambda part: math.sin(2 * math.pi * part),
               held=lambda pressure: (pressure, 0, 0, 0.0), stamp=False):
        """A wave that is pressed softly at both ends. way: how high it is there, from -1 to 1
        held: how the pen is held at that pressure, stamp: only one print in the middle"""
        wide, high = self.width(), self.height()
        if stamp:
            return [(QPointF(HIDDEN + wide / 2, HIDDEN + high * middle), *held(1.0))] * 2      # one alone leaves nothing
        return [(QPointF(HIDDEN + wide * (0.14 + 0.72 * i / STEPS),
                         HIDDEN + high * (middle - deep * way(i / STEPS))),
                 *held(max(0.03, math.sin(i / STEPS * math.pi)))) for i in range(STEPS + 1)]

    def paint_again(self, **where):
        if self.pad is None or self.line is not None:
            return
        Pad.painting = True
        try:
            self.wipe()
            with self.lending():
                for line in [self.sample(**where)] * self.sampled + self.lines:
                    self.draw(line)
        finally:
            Pad.painting = False

    def draw(self, line):
        kinds = ["press"] + ["move"] * (len(line) - 1) + ["lift"]
        for kind, (spot, pressure, across, along, turned) in zip(kinds, line + line[-1:]):
            QApplication.sendEvent(self.pad, QTabletEvent(
                SEND[kind], spot, QPointF(self.pad.mapToGlobal(spot.toPoint())), QTabletEvent.Stylus,
                QTabletEvent.Pen, 0.0 if kind == "lift" else pressure, across, along, 0.0, turned, 0, Qt.NoModifier, 1,
                Qt.LeftButton, Qt.NoButton if kind == "lift" else Qt.LeftButton))
