"""The picture of a brush's tip, from its settings. Knows nothing about windows."""
import os

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QRadialGradient

from .krita_files import picture_of_file
from .resources import resources

STOPS = 16          # steps in which a soft tip gets fainter


def height(curve, at):
    """The value of a curve of Krita's, such as "0,0;0.5,0.2;1,1;", in between its points on a straight line."""
    points = [tuple(float(number) for number in point.split(",")[:2]) for point in curve.split(";") if point.strip()]
    for (x, low), (then, high) in zip(points, points[1:]):
        if at <= then:
            return low + (high - low) * max(0.0, at - x) / max(0.0001, then - x)
    return points[-1][1] if points else 1.0


def picture_of(brush):
    """The picture that is its tip, dark where it paints, or None if there is none."""
    name = os.path.basename(brush.tip.get("filename", ""))
    found = picture_of_file("brushes", name)
    if found is None:           # a smaller copy is better than nothing
        found = next((tip.image() for tip in resources("brush").values() if os.path.basename(tip.filename()) == name), None)
    return None if found is None or found.isNull() else found


def shape_of(brush, across=200):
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
    found = picture_of(brush)
    if found is None:
        return QImage(1, 1, QImage.Format_ARGB32)
    if brush.tip.get("ColorAsMask") == "0" and brush.tip.get("type") == "png_brush" and found.hasAlphaChannel():      # it paints the picture itself
        cover = found.convertToFormat(QImage.Format_Alpha8)
    else:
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
