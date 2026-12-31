"""The shape of the brush in use, for what is shown while its size or opacity changes."""
import math

from krita import Preset
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QImage, QPainter, QPainterPath, QPolygonF, QTransform

from . import tool_brush
from .brush_settings import BrushSettings
from .brush_tip import LARGEST
from .resources import resources
from .tip_picture import shape_of

FINE = 160          # points across, in which the edge is looked for
SEEN = 0.05         # what is fainter than this part of the strongest place is outside, about as Krita has it
SPECK = 12          # shorter edges than that are only grain


class TipShape:
    """picture: white on see-through, or None for a brush that has no tip of its own. wide: how wide that is, and
    edge: a path around it, both for a brush that is 1 across, with its middle at 0, 0."""

    def __init__(self, picture=None, wide=1.0):
        self.picture, self.wide = picture, wide
        self.edge = QPainterPath()
        if picture is not None:
            self.edge = edge_of(picture, wide)
        if self.edge.isEmpty():
            self.picture = None
            self.edge.addEllipse(QPointF(0, 0), 0.5, 0.5)

    def paint(self, p, middle, across, colour):
        """In one colour."""
        if self.picture is None:
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawEllipse(middle, across / 2, across / 2)
            return
        inked = QImage(self.picture)
        q = QPainter(inked)
        q.setCompositionMode(QPainter.CompositionMode_SourceIn)
        q.fillRect(inked.rect(), colour)
        q.end()
        wide = across * self.wide
        high = wide * inked.height() / inked.width()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(middle.x() - wide / 2, middle.y() - high / 2, wide, high), inked)


ROUND = TipShape()


def of_brush():
    """That of the brush in use."""
    preset = resources("preset").get(tool_brush.name())
    if preset is None:
        return ROUND
    brush = BrushSettings(Preset(preset).toXML())
    if brush.tip is None:
        return ROUND
    picture = shape_of(brush)
    if picture.width() < 2:
        return ROUND
    turn = -math.degrees(float(brush.tip.get("angle", 0)))
    if turn:
        picture = picture.transformed(QTransform().rotate(turn), Qt.SmoothTransformation)
    return TipShape(picture, picture.width() / LARGEST)


def edge_of(picture, wide):
    """Follows the edge of what is painted, from one point to the next."""
    small = picture.scaled(FINE, FINE, Qt.KeepAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_Alpha8)
    across, down, line = small.width(), small.height(), small.bytesPerLine()
    dots = small.constBits().asstring(line * down)
    least = max(1, max(dots) * SEEN)
    inside = {(x, y) for y in range(down) for x in range(across) if dots[y * line + x] >= least}
    steps = {}          # the sides of all these points that have nothing beyond them: {start: [ends]}, going around
    for x, y in inside:
        for beyond, start, end in (((x, y - 1), (x, y), (x + 1, y)), ((x + 1, y), (x + 1, y), (x + 1, y + 1)),
                                   ((x, y + 1), (x + 1, y + 1), (x, y + 1)), ((x - 1, y), (x, y + 1), (x, y))):
            if beyond not in inside:
                steps.setdefault(start, []).append(end)
    path, scale = QPainterPath(), wide / across
    while steps:
        first = now = next(iter(steps))
        around = []
        while now in steps:
            then = steps[now].pop()
            if not steps[now]:
                del steps[now]
            # the middle of every side: that makes stairs into slopes
            around.append(QPointF(((now[0] + then[0]) / 2 - across / 2) * scale, ((now[1] + then[1]) / 2 - down / 2) * scale))
            now = then
            if now == first:
                break
        if len(around) >= SPECK:
            path.addPolygon(QPolygonF(around))
            path.closeSubpath()
    return path
