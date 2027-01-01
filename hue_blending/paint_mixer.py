"""A wet brush: it picks up paint, mixes it in its bristles and lays it down again. Blue and yellow make green.

mixed_colours has how colours mix. The numbers it makes of a colour are kept in three pictures, multiplied by how much
that colour counts, which is how much paint there is times its strength:
    paint   the first three, and how much paint there is
    more    the next four
    extra   the eighth one, in what is painted on how much this place was worked, the ninth one, and how much
            they all count

It all runs on the graphics card.
"""
import ctypes
import math
import random

from PyQt5.QtCore import QRect, QSize, Qt
from PyQt5.QtGui import QImage, QOpenGLTexture, qGray

from .graphics_card import BYTES, RGBA, Card
from .mixed_colours import STYLES

SEEN = 60           # how light a point of a tip is, of 255, to count for its size
BRISTLES = 256      # pixels across, of the paint in the brush
STREAK = 1.5        # how many radii the brush goes on with the same tip, so that its bristles leave streaks
UNEVEN = 0.1        # how far a touch lands before or after its place, in radii, so that touches leave no pattern
# What the programs call the pictures of a painting and of a brush
PICTURE, BRUSH = (tuple(name + part for part in ("", "_more", "_extra")) for name in ("picture", "in_brush"))
WORKS = 0.02        # how far the paint at a place is worked by a touch. A stroke across it comes to about a quarter
HELD = {"Paint": 0.06}      # how much of its usual paint the brush still picks up where it is well worked, if that is less
CARRIED = 60.0      # how many radii the brush can go on over empty paper before its paint is used up

# Krita keeps a pixel as blue, green, red, alpha, so .bgra turns it around.

RESULTS = """layout(location = 0) out vec4 paint; layout(location = 1) out vec4 more;
layout(location = 2) out vec4 extra;
"""

SPLIT = RESULTS + """
uniform sampler2D picture, own; uniform vec3 paper; uniform float has_paper; in vec2 at;
void main() {
    vec4 c = texture(picture, at).bgra;
    if (has_paper > 0.5 && texture(own, at).a < 0.002 && all(lessThan(abs(c.rgb - paper), vec3(0.003)))) c.a = 0.0;
    vec3 parts; vec4 others; float eighth, ninth;
    take_apart(c.rgb, parts, others, eighth, ninth);
    float counts = c.a * strength(c.rgb);
    paint = vec4(parts * counts, c.a);
    more = others * counts;
    extra = vec4(eighth, 0.0, ninth, 1.0) * counts;
}
"""

# Bristles: the paint in the brush, a square around its middle. Paint spreads between them, and new paint comes in.
# Where a stroke has been before, the brush holds on to what it has. So going in circles stirs everything into one colour,
# as with real paint. Its middle tells, because its sides may be over paint that was not touched yet.
LOAD = RESULTS + """
uniform sampler2D in_brush, in_brush_more, in_brush_extra, picture, picture_more, picture_extra;
uniform vec2 size, centre; uniform float reach, picks, held, spread, loss; in vec2 at;
vec4 had(sampler2D brush) {
    vec4 around = vec4(0.0);
    for (int i = 0; i < 8; i++) {
        float a = 0.7853982 * float(i);
        around += texture(brush, at + spread * (i % 2 == 0 ? 1.0 : 0.6) * vec2(cos(a), sin(a)));
    }
    return mix(texture(brush, at), around / 8.0, 0.8);
}
void main() {
    vec2 here = (centre + (at * 2.0 - 1.0) * reach) / size;
    vec4 below = texture(picture, here);
    float stirred = smoothstep(0.12, 0.38, texture(picture_extra, centre / size).y);
    float rate = picks * mix(1.0, held, stirred);
    float stays = (1.0 - rate * below.a) * (1.0 - loss * (1.0 - below.a));
    paint = had(in_brush) * stays + below * rate;
    more = had(in_brush_more) * stays + texture(picture_more, here) * rate;
    extra = had(in_brush_extra) * stays + texture(picture_extra, here) * rate;
}
"""

# The tip: pictures of the brush, side by side for how hard it is pressed and below each other for variety
LAY = RESULTS + """
uniform sampler2D in_brush, in_brush_more, in_brush_extra, picture, picture_more, picture_extra, tip, allowed;
uniform vec2 size, corner_there, spare, centre, tiles, tile, turned, grown;
uniform float reach, amount, works, between; in vec2 at;
float seen(vec2 spot, float column) {
    if (any(greaterThan(abs(spot), vec2(1.0)))) return 0.0;
    spot = spot * 0.5 + 0.5;
    vec2 half_dot = 0.5 * tiles / vec2(textureSize(tip, 0));
    return texture(tip, (vec2(column, tile.y) + clamp(spot, half_dot, 1.0 - half_dot)) / tiles).r;
}
void main() {
    vec2 here = at * spare + corner_there, away = (here - centre) / reach;
    paint = texture(picture, here / size); more = texture(picture_more, here / size);
    extra = texture(picture_extra, here / size);
    if (any(greaterThan(abs(away), vec2(1.0)))) return;
    vec2 spot = vec2(dot(away, turned), dot(away, vec2(-turned.y, turned.x)));
    float shape = mix(seen(spot * grown.x, tile.x), seen(spot * grown.y, min(tile.x + 1.0, tiles.x - 1.0)), between);
    float covers = shape * amount * texture(allowed, here / size).r;
    vec2 bristle = away * 0.5 + 0.5;
    vec4 wet = texture(in_brush, bristle);
    float laid = covers * wet.a, worked = extra.y;
    paint = paint * (1.0 - laid) + wet * covers;
    more = more * (1.0 - laid) + texture(in_brush_more, bristle) * covers;
    extra = extra * (1.0 - laid) + texture(in_brush_extra, bristle) * covers;
    extra.y = worked + works * laid * (1.0 - worked);
}
"""

JOIN = """
uniform sampler2D picture, picture_more, picture_extra, own, dry;
uniform float keep, across; in vec2 at; out vec4 result;
const float SAME = 1.5 / 255.0;
void main() {
    vec4 mixed = texture(picture, at), more = texture(picture_more, at), extra = texture(picture_extra, at);
    vec4 mine = texture(own, at);
    result = mine;
    if (extra.y < 0.00006 || mixed.a < 0.002) return;
    float alpha = keep > 0.5 ? mine.a : min(mixed.a, 1.0);
    float counts = extra.w;
    vec4 made = vec4(put_together(mixed.rgb / counts, more / counts, extra.x / counts, extra.z / counts), alpha).bgra;
    // Paint picked up from other layers only goes onto this one where the brush has changed something
    vec4 change = abs(made - texture(dry, at));
    if (across > 0.5 && max(max(change.r, change.g), max(change.b, change.a)) < SAME) return;
    result = made;
}
"""

# All results, point by point. OpenGL's own way of copying takes only the first one on Windows.
COPY = RESULTS + """
uniform sampler2D picture, picture_more, picture_extra; uniform vec2 away; in vec2 at;
void main() {
    ivec2 there = ivec2(gl_FragCoord.xy) + ivec2(away);
    paint = texelFetch(picture, there, 0); more = texelFetch(picture_more, there, 0);
    extra = texelFetch(picture_extra, there, 0);
}
"""


class PaintCard(Card):
    """The graphics card with our small programs on it."""

    def __init__(self):
        super().__init__()
        with self.in_use():
            self.load, self.lay, self.double = (self.program(code) for code in (LOAD, LAY, COPY))
            self.split, self.join = ({style: self.program(colours + code) for style, colours in STYLES.items()}
                                     for code in (SPLIT, JOIN))

    def warm_up(self):
        """One touch on a tiny picture. A graphics card gets a program ready when it is first used, and that would be in a stroke."""
        dot = QImage(1, 1, QImage.Format_RGBA8888)
        dot.fill(Qt.white)
        brush = WetBrush(self, Tip(dot, (1.0,), 1), 4)
        for style in STYLES:
            paint = WetPaint(self, style, bytes([255] * 8 * 8 * 4), 8, 8)
            paint.pixels(brush.dab(paint, [((4, 4), 0.0, (0.5, 0.5, 0.5), 1.0)]))
            paint.close()
        brush.close()

    def copy(self, onto, there, source, corner):
        """Part of a canvas onto another one. there: where it goes, corner: where it begins in the source"""
        self.draw(self.double, onto, dict(zip(PICTURE, source.textures())),
                  {"away": (corner.x() - there.x(), corner.y() - there.y())}, there)


class Tip:
    """What a brush looks like when it touches the paper.

    image: grey, white where it paints. It has a row for each variation and a column for each of the pressures
    half: from the middle of one of its tiles to the side, in radii of the brush
    follows: whether it turns with the stroke. scatter: how far it jumps to the side, in radii
    """

    def __init__(self, image, pressures, rows, half=1.0, follows=False, scatter=0.0):
        self.image, self.pressures, self.rows, self.half = image, pressures, rows, half
        self.follows, self.scatter = follows, scatter
        self.reaches = self.measure()

    def measure(self):
        """How far the brush reaches at each of the pressures, as a part of a tile."""
        tile, columns = 32, len(self.pressures)
        small = self.image.scaled(columns * tile, self.rows * tile, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        far = []
        for column in range(columns):
            found = [max(abs(x + 0.5 - tile / 2), abs(y % tile + 0.5 - tile / 2)) for x in range(tile)
                     for y in range(self.rows * tile) if qGray(small.pixel(column * tile + x, y)) > SEEN]
            far.append((max(found) + 0.5) / tile if found else 0.0)
        for column in reversed(range(columns - 1)):         # where it leaves nothing it only gets fainter
            far[column] = far[column] or far[column + 1]
        return [reach or 1.0 for reach in far]

    def reach(self, pressure):
        """How far it reaches at that pressure."""
        column, between = self.column(pressure)
        after = min(column + 1, len(self.reaches) - 1)
        return self.reaches[column] * (1 - between) + self.reaches[after] * between

    def grown(self, pressure):
        """How much smaller the pictures of the two columns have to be drawn, so that the size goes on evenly between them."""
        column, reach = self.column(pressure)[0], self.reach(pressure)
        return self.reaches[column] / reach, self.reaches[min(column + 1, len(self.reaches) - 1)] / reach

    def column(self, pressure):
        """The place between two columns that belongs to a pressure, as (column, how far to the next)."""
        for i, (low, high) in enumerate(zip(self.pressures, self.pressures[1:])):
            if pressure < high:
                return i, max(0.0, (pressure - low) / (high - low))
        return len(self.pressures) - 1, 0.0


class WetPaint:
    """One piece of a picture while it is being painted on.

    style: how its colours mix, one of STYLES
    pixels: as Krita gives them, four bytes each. allowed: one byte each, how far it may change
    own: the pixels of the layer itself, when the others are of all layers together
    paper: the colour (red, green, blue, 0 to 1) that counts as empty where the layer itself has nothing
    """

    def __init__(self, card, style, pixels, width, height, allowed=None, own=None, paper=None):
        self.style, self.card, self.area, self.across = style, card, QRect(0, 0, width, height), own is not None
        with card.in_use():
            size = QSize(width, height)
            self.picture = card.canvas(size, results=len(PICTURE))
            self.shown = card.canvas(size, exact=False)
            self.dry = self.upload(QImage(pixels, width, height, width * 4, QImage.Format_RGBA8888))
            self.own = self.dry if own is None else self.upload(
                QImage(own, width, height, width * 4, QImage.Format_RGBA8888))
            card.draw(card.split[style], self.picture, {"picture": self.dry.textureId(), "own": self.own.textureId()},
                      {"paper": paper or (0.0, 0.0, 0.0), "has_paper": paper is not None}, self.area)
            if allowed is None:
                everywhere = QImage(1, 1, QImage.Format_RGBA8888)
                everywhere.fill(0xFFFFFFFF)
                self.allowed = self.upload(everywhere)
            else:
                self.allowed = self.upload(QImage(allowed, width, height, width, QImage.Format_Grayscale8))

    def go_on_from(self, other, corner):
        """Take over what another piece has by now. corner: where this one begins in that one"""
        part = self.area.translated(corner) & other.area
        if not part.isEmpty():
            with self.card.in_use():
                self.card.copy(self.picture, part.translated(-corner), other.picture, part)

    @staticmethod
    def upload(image):
        return QOpenGLTexture(image.convertToFormat(QImage.Format_RGBA8888), QOpenGLTexture.DontGenerateMipMaps)

    def pixels(self, part, keep_alpha=False):
        """That part as Krita wants it. keep_alpha: see-through parts stay as they were"""
        found = ctypes.create_string_buffer(part.width() * part.height() * 4)
        with self.card.in_use():
            self.card.draw(self.card.join[self.style], self.shown,
                           {**dict(zip(PICTURE, self.picture.textures())), "own": self.own.textureId(),
                            "dry": self.dry.textureId()}, {"keep": keep_alpha, "across": self.across}, part)
            self.card.read(part.x(), part.y(), part.width(), part.height(), RGBA, BYTES, found)
        return found.raw

    def close(self):
        with self.card.in_use():
            self.picture = self.shown = None
            self.allowed.destroy()
            if self.own is not self.dry:
                self.own.destroy()
            self.dry.destroy()


class WetBrush:
    """A brush with paint in it, for one stroke. radius: in pixels of the picture"""

    def __init__(self, card, tip, radius):
        self.card, self.tip, self.radius, self.reach = card, tip, radius, radius * tip.half
        self.loaded = False
        self.chance = random.Random(1)
        self.row, self.left = 0, 0.0        # which variation of the tip, and how much longer
        self.place = None                   # where it touched last
        with card.in_use():
            size = QSize(BRISTLES, BRISTLES)
            self.paint, self.spare = (card.canvas(size, results=len(BRUSH)) for _ in range(2))
            across = int(self.reach * 2) + 4
            # One touch, before it goes into the picture
            self.below = card.canvas(QSize(across, across), results=len(PICTURE))
            self.shape = WetPaint.upload(tip.image)

    def dab(self, wet, dabs):
        """Touch the picture. Returns the part that changed.

        dabs: ((x, y), way, (pick, lay, spread), pressure) each. way: where the stroke goes, in radians
        pick, lay: how much paint goes in and comes out, 0 to 1. spread: how far it runs, in radii
        """
        changed = QRect()
        with self.card.in_use():
            for centre, way, how, pressure in dabs:
                changed |= self.touch(wet, centre, way, how, pressure)
        return changed

    def touch(self, wet, centre, way, how, pressure):
        pick, lay, spread = how
        if self.place is not None:
            self.left -= math.dist(centre, self.place) / self.radius
        if self.left <= 0:
            self.row, self.left = self.chance.randrange(self.tip.rows), STREAK
        self.place = centre
        off = self.radius * UNEVEN * (2 * self.chance.random() - 1)
        centre = centre[0] + math.cos(way) * off, centre[1] + math.sin(way) * off
        if self.tip.scatter:
            jump = self.radius * self.tip.scatter * (2 * self.chance.random() - 1)
            centre = centre[0] - math.sin(way) * jump, centre[1] + math.cos(way) * jump
        part = QRect(int(centre[0] - self.reach) - 1, int(centre[1] - self.reach) - 1,
                     int(self.reach * 2) + 3, int(self.reach * 2) + 3) & wet.area
        if part.isEmpty():
            return part
        card, size = self.card, (wet.area.width(), wet.area.height())
        below = dict(zip(PICTURE, wet.picture.textures()))
        where = {"size": size, "centre": centre, "reach": self.reach}
        card.draw(card.load, self.spare, {**self.in_brush(), **below},
                  {**where, "picks": pick if self.loaded else 1.0, "held": HELD.get(wet.style, 1.0),
                   "spread": spread / self.tip.half / 2, "loss": lay / CARRIED}, QRect(0, 0, BRISTLES, BRISTLES))
        self.paint, self.spare, self.loaded = self.spare, self.paint, True
        column, between = self.tip.column(pressure)
        turned = (math.cos(way), math.sin(way)) if self.tip.follows else (1.0, 0.0)
        there = QRect(0, 0, part.width(), part.height())
        card.draw(card.lay, self.below, {**self.in_brush(), **below, "tip": self.shape.textureId(),
                                        "allowed": wet.allowed.textureId()},
                  {**where, "corner_there": (part.x(), part.y()), "spare": (self.below.width(), self.below.height()),
                   "tiles": (len(self.tip.pressures), self.tip.rows), "turned": turned, "between": between,
                   "grown": self.tip.grown(pressure),
                   "tile": (column, self.row), "amount": lay,
                   "works": -math.log(1.0 - lay) / max(lay, 0.001) * WORKS}, there)
        card.copy(wet.picture, part, self.below, there)
        return part

    def in_brush(self):
        return dict(zip(BRUSH, self.paint.textures()))

    def close(self):
        with self.card.in_use():
            self.paint = self.spare = self.below = None
            self.shape.destroy()
