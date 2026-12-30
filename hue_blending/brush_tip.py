"""What the chosen brush looks like when it touches the paper, for the wet brush of paint_mixer.

Krita gives scripts no way to its brushes. So the brush touches Krita's scratch pad, out of sight: softly to
firmly from left to right, and several times below each other, because grain and chance make every touch different.
"""
import math
import os
import random
import time

from krita import ManagedColor, Preset
from PyQt5.QtCore import QEvent, QPointF, QRect, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QRadialGradient, QTabletEvent, qGray, qRgb
from PyQt5.QtWidgets import QApplication

from . import krita_app, tool_brush
from .brush_settings import BrushSettings
from .drawing_pad import HIDDEN, Pad
from .paint_mixer import Tip
from .resources import resources

PRESSURES = (0.1, 0.3, 0.5, 0.75, 1.0)
ROWS = 4
SMALLEST, LARGEST = 24, 200     # pixels across, of the brush on the pad
HALF = 1.3          # from the middle of a tile to its side, in radii of the brush, for tips that stick out
WAIT = 120          # milliseconds Krita gets to paint them
STROKE = 12         # moves of the pen, for brushes that leave nothing behind when they only touch
BETWEEN = 0.002     # seconds from one move to the next
STOPS = 16          # steps in which a soft tip gets fainter
FAINT = 0.04        # a tip that covers less than this is not worth using


def round_tip():
    """A soft round one, for when the brush has nothing to show."""
    image = QImage(64 * len(PRESSURES), 64, QImage.Format_Grayscale8)
    image.fill(Qt.black)
    p = QPainter(image)
    for column, pressure in enumerate(PRESSURES):
        middle, radius = QPointF(64 * column + 32, 32), 32 * (0.4 + 0.6 * pressure)
        soft = QRadialGradient(middle, radius)
        soft.setColorAt(0.3, Qt.white)
        soft.setColorAt(1.0, Qt.black)
        p.fillRect(64 * column, 0, 64, 64, soft)
    p.end()
    return Tip(image, PRESSURES, 1)


def learn(name, size):
    """The tip of that brush at that size. It takes a moment, so not while the pen is down."""
    view, found = krita_app.view(), resources("preset")
    if name not in found:
        return round_tip()
    own = BrushSettings(Preset(found[name]).toXML())
    turns = "drawingangle" in own.sensors("Rotation")
    if own.engine == "colorsmudge":         # it only moves paint, and there is none on the pad
        image = strengthened(drawn(own))
        return round_tip() if image is None else Tip(image, PRESSURES, ROWS, HALF, turns)
    before = view.currentBrushPreset(), view.brushSize(), view.paintingOpacity(), view.foregroundColor()
    active, erasing = tool_brush.State.active, tool_brush.State.erasing
    across = min(LARGEST, max(SMALLEST, size))
    try:
        if erasing:
            tool_brush.erase(False)
        view.activateResource(found[name])
        tool_brush.State.active = name
        view.setPaintingOpacity(1.0)
        view.setBrushSize(across)
        view.setForeGroundColor(ManagedColor.fromQColor(QColor("black"), view.canvas()))
        image = strengthened(touches(round(across * HALF)))
        if image is None:       # some brushes only paint once they move
            image = strengthened(touches(round(across * HALF), STROKE))
    finally:
        brush, size, opacity, colour = before
        view.setCurrentBrushPreset(brush)
        view.setForeGroundColor(colour)
        view.setBrushSize(size)
        view.setPaintingOpacity(opacity)
        if erasing:
            tool_brush.erase(True)
        tool_brush.State.active = active
    if image is None:
        image = strengthened(drawn(own))
    return round_tip() if image is None else Tip(image, PRESSURES, ROWS, HALF, turns)


def drawn(brush):
    """The touches of a brush that cannot paint any itself, from the picture or the numbers of its tip."""
    tile = round(LARGEST * HALF)
    image = QImage(tile * len(PRESSURES), tile * ROWS, QImage.Format_Grayscale8)
    image.fill(Qt.black)
    if brush.tip is None:
        return image
    shape, chance = shape_of(brush), random.Random(1)
    sizes, turns = brush.sensors("Size"), brush.sensors("Rotation")
    p = QPainter(image)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    for row in range(ROWS):
        for column, pressure in enumerate(PRESSURES):
            size = brush.strength("Size") * (height(sizes["pressure"], pressure) if "pressure" in sizes else 1.0)
            p.save()
            p.translate(tile * (column + 0.5), tile * (row + 0.5))
            p.rotate(-math.degrees(float(brush.tip.get("angle", 0))))
            if "fuzzy" in turns:
                p.rotate(360 * brush.strength("Rotation") * (chance.random() - 0.5))
            p.scale(size, size)
            p.drawImage(QPointF(-shape.width() / 2, -shape.height() / 2), shape)
            p.restore()
    p.end()
    return image


def shape_of(brush, across=LARGEST):
    """The tip, white on see-through."""
    if brush.mask is not None:
        shape = QImage(across, across, QImage.Format_ARGB32)
        shape.fill(Qt.transparent)
        soft = QRadialGradient(QPointF(0, 0), across / 2)
        fall = brush.mask.get("softness_curve") if brush.mask.get("id") == "soft" else None
        if fall:                # it has a curve of its own for how it gets fainter from the middle to the edge
            for step in range(STOPS + 1):
                soft.setColorAt(step / STOPS, QColor(255, 255, 255, round(255 * min(1.0, max(0.0, height(fall, step / STOPS))))))
        else:
            soft.setColorAt(min(0.98, max(0.0, float(brush.mask.get("hfade", 1)))), Qt.white)
            soft.setColorAt(1.0, QColor(255, 255, 255, 0))
        p = QPainter(shape)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(across / 2, across / 2)
        p.scale(1.0, float(brush.mask.get("ratio", 1)))
        p.setPen(Qt.NoPen)
        p.setBrush(soft if brush.mask.get("type") == "circle" else QColor("white"))
        whole = QRectF(-across / 2, -across / 2, across, across)
        (p.drawEllipse if brush.mask.get("type") == "circle" else p.drawRect)(whole)
        p.end()
        return shape
    name = brush.tip.get("filename", "")
    found = next((tip.image() for tip in resources("brush").values() if os.path.basename(tip.filename()) == name), None)
    if found is None or found.isNull():
        return QImage(1, 1, QImage.Format_ARGB32)
    paper = QImage(found.size(), QImage.Format_ARGB32)         # tips are dark on white or on nothing
    paper.fill(Qt.white)
    p = QPainter(paper)
    p.drawImage(0, 0, found)
    p.end()
    cover = paper.convertToFormat(QImage.Format_Grayscale8)
    cover.invertPixels()
    white = QImage(found.size(), QImage.Format_ARGB32)
    white.fill(Qt.white)
    white.setAlphaChannel(cover)
    return white.scaled(across, across, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def height(curve, at):
    """The value of a curve of Krita's, such as "0,0;0.5,0.2;1,1;", in between its points on a straight line."""
    points = [tuple(float(number) for number in point.split(",")[:2]) for point in curve.split(";") if point.strip()]
    for (x, low), (then, high) in zip(points, points[1:]):
        if at <= then:
            return low + (high - low) * max(0.0, at - x) / max(0.0001, then - x)
    return points[-1][1] if points else 1.0


def touches(tile, moves=0):
    """tile: points across, of the room for one touch. moves: how often the pen moves in it. All the touches in one grey picture, black where nothing is."""
    pad = Pad()
    pad.setAttribute(Qt.WA_DontShowOnScreen, True)
    pad.resize(tile * len(PRESSURES), tile * ROWS)
    try:
        pad.show()
        pad.borrow(zooms=False)
        pad.soon.stop()
        Pad.painting = True
        pad.wipe()
        for row in range(ROWS):
            for column, pressure in enumerate(PRESSURES):
                touch(pad.pad, QPointF(HIDDEN + tile * (column + 0.5), HIDDEN + tile * (row + 0.5)), pressure, moves, tile / 8)
        krita_app.settle(WAIT)
        seen = pad.pad.grab(QRect(HIDDEN, HIDDEN, pad.width(), pad.height())).toImage()
    finally:
        Pad.painting = False
        pad.give_back()
        pad.deleteLater()
    seen = seen.convertToFormat(QImage.Format_Grayscale8)
    seen.invertPixels()
    return seen


def touch(pad, spot, pressure, moves=0, reach=0):
    """Press the pen, move it in a small circle as often as asked, and lift it."""
    way = [spot + reach * QPointF(math.cos(turn), math.sin(turn)) for turn in
           (2 * math.pi * step / max(1, moves) for step in range(moves))]
    for kind, places, held in ((QEvent.TabletPress, [spot], Qt.LeftButton), (QEvent.TabletMove, way, Qt.LeftButton),
                               (QEvent.TabletRelease, [spot], Qt.NoButton)):
        for place in places:
            event = QTabletEvent(
                kind, place, QPointF(pad.mapToGlobal(place.toPoint())), QTabletEvent.Stylus, QTabletEvent.Pen,
                pressure if held else 0.0, 0, 0, 0.0, 0.0, 0, Qt.NoModifier, 1, Qt.LeftButton, held)
            event.setTimestamp(int(time.monotonic() * 1000))
            QApplication.sendEvent(pad, event)
            if moves:
                time.sleep(BETWEEN)


def strengthened(seen):
    """As strong as it can be at full pressure: how much a stroke blends is up to the opacity slider."""
    wide, high = seen.width() // len(PRESSURES), seen.height()
    firm = seen.copy(seen.width() - wide, 0, wide, high)
    dots = sorted(qGray(firm.pixel(x, y)) for x in range(0, wide, 3) for y in range(0, high, 3))
    top = dots[int(len(dots) * 0.98)] / 255
    if top < FAINT:
        return None
    lighter = seen.convertToFormat(QImage.Format_Indexed8, [qRgb(i, i, i) for i in range(256)])
    lighter.setColorTable([qRgb(*[min(255, round(i / top))] * 3) for i in range(256)])
    return lighter
