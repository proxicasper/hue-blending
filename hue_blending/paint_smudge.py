"""Smudging with hue blending (see mixed_colours for how colours mix).

Krita draws a stroke of its own along with ours, at no opacity, so it changes nothing. While that
stroke is open we write the mixed paint into the layer. Krita then counts it as part of its stroke:
it refreshes the screen under the brush, and one undo takes back one stroke.

Krita's own smudge brushes cannot be that stroke: they put back the paint they picked up earlier.
Nor can most others, whose undo step only begins when the pen lifts. CARRIERS are brushes that
come with Krita and paint straight into the layer.

The tip of the chosen brush is learned beforehand, see brush_tip.
"""
import math
import time

from krita import Krita, Preset
from PyQt5 import sip
from PyQt5.QtCore import QByteArray, QEvent, QPointF, QRect, Qt, QTimer
from PyQt5.QtGui import QColor

from . import brush_tip, diary, krita_app, tip_shape, tool_brush
from .brush_settings import BrushSettings
from .mixed_colours import STYLES
from .outline import Outline, against, around
from .paint_mixer import PaintCard, WetBrush, WetPaint
from .resources import resources
from .settings import keep, setting

CARRIERS = ("d) Ink-1 Precision", "f) Bristles-5 Flat")
START = 0.05        # seconds Krita may need to open its stroke; anything written before cannot be undone
STEP = 0.12         # how far the brush moves between two touches, as a part of its radius,
FINEST, WIDEST = 3.0, 0.35      # but for a small one at least so many pixels, up to that part of the radius
PICK, LAY = 3.0, 8.0        # how fast paint goes into the brush and out of it, for each radius it moves
SPREAD = 1.6        # how far paint runs between the bristles, in radii, for each radius it moves
SOFTEST = 0.35      # how much of that is left at the lightest touch; the tip itself changes with pressure too
SHARE = 2.0         # after writing into the layer, wait this many times as long as that took
TIPS = 24           # brushes remembered
WIDER, ROOM = 1.7, 200      # Krita only refreshes the screen under its own brush, so that one is made so much bigger, and so many pixels
APART = 0.4         # how far that one moves between two touches, as a part of its size,
TICKS = ((400, 50), (math.inf, 30))     # and how often it touches in a second anyway, for a brush up to that size. Paint that
                    # came after its last touch would only show with the next one
HEAVY = ("Size", "Softness", "Rotation", "Ratio", "Scatter", "Spacing", "Texture/Strength/", "Darken", "Mix", "Rate")
REST = 300          # milliseconds without a stroke before the whole picture is refreshed, to be sure
SMALLEST, LARGEST = 768, 4096       # pixels across, of the piece that is worked on at a time
LAND = (QEvent.TabletPress, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick)
MOVE = (QEvent.TabletMove, QEvent.MouseMove)
LIFT = (QEvent.TabletRelease, QEvent.MouseButtonRelease)
OUTLINE = "ShowOutlineWhilePainting"      # settings of Krita's: this one,
STYLES_OF_OUTLINE = {"newOutlineStyle": "1", "eraserOutlineStyle": "1"}      # and its kinds, with what they are at first
LINE, MAGENTA = "cursorMaincColor", "255,0,255"      # the colour of its own, and what that is at first
MIRRORS = ("hmirror_action", "vmirror_action")


def light(xml, size):
    """The carrier for a brush of that size, as a plain square. Nobody sees its stroke, and this is the quickest for Krita to work out."""
    brush = BrushSettings(xml)
    if brush.mask is None:
        return xml
    for option in HEAVY:
        brush.put("Pressure" + option, False)
    for extra in ("Texture/Pattern/Enabled", "MaskingBrush/Enabled"):
        brush.put(extra, False)
    for name, value in (("type", "rect"), ("hfade", "1"), ("vfade", "1"), ("antialiasEdges", "0"),
                        ("spikes", "2"), ("ratio", "1")):
        brush.mask.set(name, value)
    brush.tip.set("spacing", str(APART))
    brush.tip.set("useAutoSpacing", "0")
    for name, value in (("isAirbrushing", True), ("ignoreSpacing", False),
                        ("rate", next(ticks for largest, ticks in TICKS if size <= largest))):
        brush.put("PaintOpSettings/" + name, value)
    return brush.xml()


def mixing_style():
    """How colours mix: one of STYLES."""
    chosen = setting("mixing_style", "")
    return chosen if chosen in STYLES else next(iter(STYLES))


def next_style():
    styles = list(STYLES)
    keep("mixing_style", styles[(styles.index(mixing_style()) + 1) % len(styles)])


class PaintSmudge:
    def __init__(self, in_use):
        """in_use: tells whether the brush blends right now, as far as the tool goes"""
        self.in_use = in_use
        self.card = None            # see prepare; False if this PC cannot do it
        self.stroke = None
        self.before = None          # the brush, its size, its opacity and Instant Preview before the stroke
        self.tips, self.wanted = {}, None       # {(brush, about its size): (its tip, its outline)}, and which was wanted last time
        self.learning = False
        self.outline, self.shape = None, tip_shape.ROUND      # ours, while Krita has another brush in hand
        self.line = None            # the colour that Krita mixes its outline with
        self.styles = {}            # Krita's kinds of outline, while it may not show any
        self.carrier, self.settled = None, ""      # Krita's brush, and its settings when it is not ours
        self.rest = QTimer()
        self.rest.setSingleShot(True)
        self.rest.setInterval(REST)
        self.rest.timeout.connect(self.refresh)

    def prepare(self):
        """Get the graphics card and Krita's brush ready. Slow, so not when the pen is already down."""
        if self.card is None and setting("paint_mixing", False):
            presets = resources("preset")
            self.carrier = next((presets[name] for name in CARRIERS if name in presets), None)
            try:
                self.card = PaintCard()
                self.card.warm_up()
                diary.note("card:", self.card.name())
            except RuntimeError as problem:
                self.card = False
                print("No hue blending on this computer:", problem)
                diary.note("no card:", problem)

    def learn(self):
        """Called a few times a second while nothing is drawn: get to know the brush in use."""
        view = krita_app.view()
        if not (setting("paint_mixing", False) and self.card and self.in_use()) or view is None:
            return
        wanted = self.key(view.brushSize())
        if wanted not in self.tips and wanted == self.wanted:       # the slider has come to rest
            if len(self.tips) >= TIPS:
                self.tips.pop(next(iter(self.tips)))
            self.learning = True
            diary.note("learn a brush")
            try:
                self.tips[wanted] = brush_tip.learn(wanted[0], 2.0 ** wanted[1]), tip_shape.of_brush()
            finally:
                self.learning = False
                diary.note("learned")
        self.wanted = wanted

    @staticmethod
    def key(size):
        return tool_brush.name(), round(math.log2(max(1.0, size)))

    def tip(self, size):
        """The tip, and the outline of it."""
        name, about = self.key(size)
        near = [(abs(other - about), tip) for (brush, other), tip in self.tips.items() if brush == name]
        return min(near, key=lambda pair: pair[0])[1] if near else (brush_tip.round_tip(), tip_shape.ROUND)

    def forget(self):
        """The brush may have been changed."""
        self.tips.clear()

    def switch(self):
        keep("paint_mixing", not setting("paint_mixing", False))
        self.prepare()

    def see(self, canvas, ev, kind):
        """Every pen and mouse event on the picture, before Krita gets it. It always gets it."""
        if kind in LAND:
            if self.stroke is None and ev.button() == Qt.LeftButton and self.suits(ev):
                self.begin(canvas, ev)
        elif self.stroke is None:
            return
        elif kind in MOVE:
            self.go_on(canvas, ev)
        elif kind in LIFT:
            self.end()

    def suits(self, ev):
        """Whether this stroke is ours. Krita's own brush does the ones we cannot."""
        return (setting("paint_mixing", False) and bool(self.card and self.carrier) and self.in_use()
                and ev.modifiers() == Qt.NoModifier and not self.obstacle())

    @staticmethod
    def obstacle():
        """What keeps us from blending on the layer in use, in words. Empty if nothing does."""
        view = krita_app.view()
        node = krita_app.active_node()
        if node is None:
            return "Open a drawing first."
        if not hasattr(view, "flakeToImageTransform"):
            return "This needs a newer Krita."
        if node.type() != "paintlayer":
            return "Only paint layers can be blended."
        if (node.colorModel(), node.colorDepth()) != ("RGBA", "U8"):
            return "Only RGB layers with 8 bits can be blended."
        if node.animated():
            return "Animated layers cannot be blended."
        if node.locked() or not node.visible():
            return "This layer is locked or hidden."
        if view.canvas().wrapAroundMode():
            return "Blending does not work in wrap around mode."
        if any(krita_app.action(name).isChecked() for name in MIRRORS):
            return "Blending does not work with Krita's mirror."
        return ""

    def begin(self, canvas, ev):
        self.rest.stop()
        diary.watch()
        view = krita_app.view()
        diary.note("stroke:", mixing_style(), "| size", round(view.brushSize()), "| zoom", round(view.canvas().zoomLevel(), 2))
        if self.before is None:
            instant = view.canvas().levelOfDetailMode()
            self.before = view.currentBrushPreset(), view.brushSize(), view.paintingOpacity(), instant
            if instant:         # it draws strokes a second time later
                view.canvas().setLevelOfDetailMode(False)
            borrowed = Preset(self.carrier)
            self.settled = borrowed.toXML()
            borrowed.fromXML(light(self.settled, view.brushSize()))
        _brush, size, opacity, _instant = self.before
        tip, self.shape = self.tip(size)
        self.stroke = Stroke(self.card, view, tip, size / 2, opacity)
        self.show_outline(canvas)
        self.hush()
        view.setCurrentBrushPreset(self.carrier)
        view.setPaintingOpacity(0.0)
        view.setBrushSize(size * WIDER + ROOM)
        QTimer.singleShot(0, self.speak)        # once Krita has seen the pen land
        self.go_on(canvas, ev)

    def go_on(self, canvas, ev):
        diary.watch()
        spot, pressure = spot_of(ev), pressure_of(ev)
        self.stroke.to(spot, pressure)
        if self.outlined():
            tip, view = self.stroke.brush.tip, krita_app.view()
            across = 2 * self.stroke.radius * view.canvas().zoomLevel() / canvas.devicePixelRatioF()
            across *= tip.reach(pressure) / tip.reach(1.0)
            below = self.stroke.colours_at(around(spot, across))
            self.outline.put(self.shape, spot.toPoint(), across, math.degrees(self.stroke.way) if tip.follows else 0.0,
                             below and [against(colour, self.line) for colour in below])

    def outlined(self):
        return self.outline is not None and not sip.isdeleted(self.outline)

    def show_outline(self, canvas):
        """Ours on that canvas instead of Krita's, if that shows one."""
        krita = Krita.instance()
        if self.outline is None and krita_app.brush_shown() and krita.readSetting("", OUTLINE, "true") == "true":
            self.outline, self.line = Outline(canvas), QColor(*map(int, krita.readSetting("", LINE, MAGENTA).split(",")[:3]))
            krita.writeSetting("", OUTLINE, "false")

    def hush(self):
        """When the pen lands and when it lifts, Krita draws the outline of its brush as if nothing was painted, and it stays
        until the pen moves. So it may show none then. Only that long: should Krita crash, the user's choice has to be there."""
        krita = Krita.instance()
        if not self.styles:
            self.styles = {name: krita.readSetting("", name, first) for name, first in STYLES_OF_OUTLINE.items()}
            for name in self.styles:
                krita.writeSetting("", name, "0")

    def speak(self):
        for name, style in self.styles.items():
            Krita.instance().writeSetting("", name, style)
        self.styles = {}

    def hide_outline(self):
        """Krita's again."""
        if self.outlined():
            self.outline.hide()
            self.outline.deleteLater()
        if self.outline is not None:
            self.outline = None
            Krita.instance().writeSetting("", OUTLINE, "true")

    def end(self):
        stroke, self.stroke = self.stroke, None
        diary.note("pen lifts")
        stroke.finish()
        diary.note("stroke done")
        self.hush()
        QTimer.singleShot(0, self.give_back)        # once Krita has seen the pen lift

    def give_back(self):
        view = krita_app.view()
        self.speak()
        if self.stroke is None:
            self.hide_outline()
        if self.stroke is None and self.before is not None and view is not None:
            brush, size, opacity, instant = self.before
            Preset(self.carrier).fromXML(self.settled)      # first, as it may be the chosen brush itself
            view.setCurrentBrushPreset(brush)
            view.setBrushSize(size)
            view.setPaintingOpacity(opacity)
            if instant:
                view.canvas().setLevelOfDetailMode(True)
            self.before = None
            self.rest.start()
            diary.note("brush is back")
            diary.watch_no_more()

    def refresh(self):
        view = krita_app.view()
        if self.stroke is None and view is not None:
            diary.note("refresh")
            view.document().refreshProjection()

    def busy(self):
        return self.before is not None or self.learning


def spot_of(ev):
    return ev.posF() if hasattr(ev, "posF") else ev.localPos()


def pressure_of(ev):
    return ev.pressure() if hasattr(ev, "pressure") else 1.0


class Stroke:
    def __init__(self, card, view, tip, radius, opacity):
        self.card, self.style, self.opacity = card, mixing_style(), opacity
        self.document = view.document()
        self.node, self.selection = krita_app.active_node(self.document), self.document.selection()
        self.plain = (self.document.colorModel(), self.document.colorDepth()) == ("RGBA", "U8")
        self.across = (setting("blend_layers", True) and self.node.opacity() == 255
                       and self.node.blendingMode() == "normal" and self.plain)
        paper = krita_app.background_colour(self.document) if self.across else None
        self.paper = (paper.redF(), paper.greenF(), paper.blueF()) if paper is not None else None
        self.keep_alpha = self.node.alphaLocked() or view.globalAlphaLock()
        self.radius = max(1.0, radius)
        to_flake, invertible = view.flakeToCanvasTransform().inverted()
        self.to_picture = to_flake * view.flakeToImageTransform()
        self.open = True            # whether Krita still has its stroke open. What is written after that breaks its undo
        self.began = None           # when Krita's stroke did, just after we saw the pen land
        self.last = None            # where the brush is on the picture
        self.paint, self.piece, self.changed = None, QRect(), QRect()
        self.brush = WetBrush(card, tip, self.radius)
        self.pressure, self.way = None, 0.0     # at the last touch, and where it went, in radians
        self.next_write = 0.0

    def colours_at(self, spots):
        """What one sees at those places of the canvas, or None if that cannot be told."""
        if not self.plain:
            return None
        found = []
        for spot in map(self.to_picture.map, spots):
            blue, green, red, _solid = bytes(self.document.pixelData(int(spot.x()), int(spot.y()), 1, 1))
            found.append(QColor(red, green, blue))
        return found

    def to(self, spot, pressure):
        spot = self.to_picture.map(QPointF(spot))
        if self.last is None:
            self.last, self.began, self.pressure = spot, time.monotonic(), pressure
            return
        way = spot - self.last
        length = math.hypot(way.x(), way.y())
        step = max(1.0, self.radius * STEP, min(FINEST, self.radius * WIDEST))
        count = int(length / step)
        if not count:
            return
        stride = way * (step / length)
        far = step / self.radius
        while count:
            part = min(count, max(1, int(self.radius / step)))     # so a long line can leave the piece
            goal = self.pressure + (pressure - self.pressure) * part / count
            self.touch(stride, part, far, goal)
            count -= part
        self.write()

    def touch(self, stride, count, far, pressure):
        """Go on in so many equal steps. far: one step in radii, pressure: at the last of them"""
        ends = self.last + stride * count
        size = int(self.brush.reach * (1 + self.brush.tip.scatter)) + 2
        needed = QRect(int(min(self.last.x(), ends.x())) - size, int(min(self.last.y(), ends.y())) - size,
                       int(abs(ends.x() - self.last.x())) + 2 * size, int(abs(ends.y() - self.last.y())) + 2 * size)
        if not self.piece.contains(needed):
            self.take(ends)
        corner, touches = QPointF(self.piece.topLeft()), []
        self.way = way = math.atan2(stride.y(), stride.x())
        for i in range(count):
            self.last = self.last + stride
            at, now = self.last - corner, self.pressure + (pressure - self.pressure) * (i + 1) / count
            strength = self.opacity * (SOFTEST + (1 - SOFTEST) * now)
            how = (1 - math.exp(-far * PICK), 1 - math.exp(-far * LAY * strength), SPREAD * math.sqrt(far))
            touches.append(((at.x(), at.y()), way, how, now))
        self.pressure = pressure
        self.changed |= self.brush.dab(self.paint, touches)

    def take(self, middle):
        """Pick up the piece of the layer around there."""
        self.write(wait=True)
        size = int(min(LARGEST, max(SMALLEST, self.brush.reach * 4)))
        before, corner = self.paint, self.piece.topLeft()
        self.piece = QRect(int(middle.x()) - size // 2, int(middle.y()) - size // 2, size, size)
        where = self.piece.x(), self.piece.y(), size, size
        diary.note("pick up", *where)
        allowed = bytes(self.selection.pixelData(*where)) if self.selection is not None else None
        own = bytes(self.node.pixelData(*where))
        if self.across:
            everything = bytes(self.document.pixelData(*where))
            self.paint = WetPaint(self.card, self.style, everything, size, size, allowed, own, self.paper)
        else:
            self.paint = WetPaint(self.card, self.style, own, size, size, allowed)
        if before is not None:
            if self.across:         # Krita may not have put the layers together yet since the last dab
                self.paint.go_on_from(before, self.piece.topLeft() - corner)
            before.close()
        diary.note("picked up")

    def write(self, wait=False):
        """Put what changed into the layer, unless Krita's stroke may not be open yet."""
        if self.changed.isEmpty():
            return
        now = time.monotonic()
        if now < self.next_write and not wait:
            return
        early = self.began + START - now
        if early > 0:
            if not wait:
                return
            time.sleep(early)       # Krita opens it on another thread
        if self.open:
            self.open = self.still_open()
        part, self.changed = self.changed, QRect()
        if not self.open:
            diary.note("Krita ended its stroke")
            return
        diary.note("mix", part.width(), part.height())
        pixels = QByteArray(self.paint.pixels(part, self.keep_alpha))
        diary.note("write")
        self.node.setPixelData(pixels, self.piece.x() + part.x(), self.piece.y() + part.y(), part.width(), part.height())
        diary.note("written")
        done = time.monotonic()
        self.next_write = done + SHARE * (done - now)

    def still_open(self):
        """Another tool, Esc or undo ends Krita's stroke while the pen is still down."""
        if not krita_app.is_tool(krita_app.BRUSH_TOOL):
            return False
        if self.document.tryBarrierLock():      # only possible while nothing is going on
            self.document.unlock()
            return False
        return True

    def finish(self):
        self.write(wait=True)
        if self.paint is not None:
            self.paint.close()
        self.brush.close()
