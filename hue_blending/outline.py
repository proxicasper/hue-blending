"""The shape of the brush as a thin line, where Krita cannot show its own."""
import math

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QConicalGradient, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from .tip_shape import ROUND

STAYS = 900         # milliseconds after the last change
LARGEST = 3000.0    # pixels across
AROUND = 16         # places around it, where the colours below are looked at


def around(middle, across):
    """Those places, for an outline there: from the right, against the clock."""
    turns = (2 * math.pi * i / AROUND for i in range(AROUND))
    return [middle + across / 2 * QPointF(math.cos(turn), -math.sin(turn)) for turn in turns]


def against(below, line):
    """The colour of Krita's own outline on that colour. line: the one chosen for it in Krita"""
    return QColor(*(part * (255 - under) // 255 for part, under in zip(line.getRgb()[:3], below.getRgb()[:3])))


class Outline(QWidget):
    """While the size slider moves: some tablets stop reporting the pen while a finger is down. And while hue blending
    paints: Krita has another brush in hand then."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.gone = QTimer(self)
        self.gone.setSingleShot(True)
        self.gone.setInterval(STAYS)
        self.shape, self.across, self.turn, self.colours = ROUND, 1.0, 0.0, None
        self.gone.timeout.connect(self.hide)
        self.hide()

    def tell(self, shape, middle, across):
        """For a moment."""
        self.put(shape, middle, across)
        self.gone.start()

    def put(self, shape, middle, across, turn=0.0, colours=None):
        """Until it is hidden. turn: in degrees. colours: thin and in those, one for each place around it. Otherwise white"""
        self.gone.stop()
        self.shape, self.across, self.turn, self.colours = shape, min(across, LARGEST), turn, colours
        box = shape.edge.boundingRect()
        size = int(2 * self.across * math.hypot(max(-box.left(), box.right()), max(-box.top(), box.bottom()))) + 8
        self.setGeometry(middle.x() - size // 2, middle.y() - size // 2, size, size)
        self.show()
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(QRectF(self.rect()).center())
        p.rotate(self.turn)
        p.scale(self.across, self.across)
        for brush, thick in self.lines():
            pen = QPen(brush, thick)
            pen.setCosmetic(True)           # as thick at every size
            p.strokePath(self.shape.edge, pen)

    def lines(self):
        """What it is drawn with: [(brush, how thick)]"""
        if self.colours is None:
            return [(QBrush(QColor(0, 0, 0, 200)), 3), (QBrush(QColor(255, 255, 255, 230)), 1.2)]
        ring = QConicalGradient(0, 0, self.turn)        # the places stay where they are when the brush turns
        for i, colour in enumerate((*self.colours, self.colours[0])):
            ring.setColorAt(i / len(self.colours), colour)
        return [(QBrush(ring), 1)]
