"""The shape of the brush as a thin line, where Krita cannot show its own."""
import math

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from .tip_shape import ROUND

STAYS = 900         # milliseconds after the last change
LARGEST = 3000.0    # pixels across


class Outline(QWidget):
    """While the size slider moves: some tablets stop reporting the pen while a finger is down. And while hue blending
    paints: Krita has another brush in hand then."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.gone = QTimer(self)
        self.gone.setSingleShot(True)
        self.gone.setInterval(STAYS)
        self.shape, self.across, self.turn = ROUND, 1.0, 0.0
        self.gone.timeout.connect(self.hide)
        self.hide()

    def tell(self, shape, middle, across):
        """For a moment."""
        self.put(shape, middle, across)
        self.gone.start()

    def put(self, shape, middle, across, turn=0.0):
        """Until it is hidden. turn: in degrees"""
        self.gone.stop()
        self.shape, self.across, self.turn = shape, min(across, LARGEST), turn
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
        for colour, thick in ((QColor(0, 0, 0, 200), 3), (QColor(255, 255, 255, 230), 1.2)):
            pen = QPen(colour, thick)
            pen.setCosmetic(True)           # as thick at every size
            p.strokePath(self.shape.edge, pen)
