"""The "Paint" way of hue blending in plain Python, to read, try out and compare your own version with.

    python3 hue_blending.py                     the test values from hue-blending.md
    python3 hue_blending.py "#e6d528" "#1428d2"   one blend, in nine steps

Use it in any app, free or paid, without asking or giving credit. The license is at the end of this file.

It does the same as PAINT in hue_blending/mixed_colours.py, which runs on the graphics card.
"""
import math
import sys

# Where a mix of two hues bends to, as red minus green and as blue minus the two
TO_PURPLE, TO_ORANGE, TO_SKY = (-0.119, 0.376), (0.257, -0.152), (-0.332, 0.487)
# How much a dark colour overpowers a light one. 0: not at all
STRENGTH = 2.5
# Yellow and blue: how far red, green and blue are from a straight line, for more and more yellow
TO_GREEN = (
    (-1.021, 0.990, 0.363),
    (1.877, 4.376, 1.218),
    (-28.704, -19.175, -17.278),
    (67.244, 27.539, 26.556),
    (-40.232, -12.977, -11.355),
)
# Where on that way a hue is: the hue, how much of it is yellow, and how vivid it is there
WAY = (
    (105.0, 0.989, 0.176),
    (115.0, 0.856, 0.184),
    (125.0, 0.746, 0.194),
    (135.0, 0.660, 0.203),
    (145.0, 0.566, 0.202),
    (160.0, 0.448, 0.163),
    (175.0, 0.388, 0.136),
    (190.0, 0.348, 0.123),
    (205.0, 0.316, 0.120),
    (220.0, 0.284, 0.125),
    (235.0, 0.247, 0.142),
    (245.0, 0.215, 0.163),
    (255.0, 0.167, 0.200),
    (262.0, 0.108, 0.249),
)

DARKEST = 0.1           # what is darker than this counts as black


# -- colour spaces ----------------------------------------------------------------
def linear(c):
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def to_lab(rgb):
    """Oklab, by Bjorn Ottosson."""
    c = linear(rgb)
    lms = [max(0.0, dot(c, row)) ** (1 / 3) for row in ((0.4122214708, 0.5363325363, 0.0514459929),
                                                        (0.2119034982, 0.6806995451, 0.1073969566),
                                                        (0.0883024619, 0.2817188376, 0.6299787005))]
    return [dot(lms, row) for row in ((0.2104542553, 0.7936177850, -0.0040720468),
                                      (1.9779984951, -2.4285922050, 0.4505937099),
                                      (0.0259040371, 0.7827717662, -0.8086757660))]


def light(c):
    """How light a colour is in an art app's black and white, from red, green and blue as they are."""
    return dot(c, (0.299, 0.587, 0.114))


def bright(c):
    """How bright a colour really is. A vivid blue looks brighter than light() says."""
    shines = dot(linear(c), (0.2126, 0.7152, 0.0722))
    return 12.92 * shines if shines <= 0.0031308 else 1.055 * shines ** (1 / 2.4) - 0.055


# -- the blending itself ------------------------------------------------------------
def clamp(v):
    return min(1.0, max(0.0, v))


def smoothstep(low, high, v):
    t = clamp((v - low) / (high - low))
    return t * t * (3 - 2 * t)


def near(hue, middle, reach):
    away = min(abs((hue - middle + 180) % 360 - 180) / reach, 1.0)
    return (1 - away * away) ** 2


def bend_to_green(yellow, blue):
    """What yellow and blue make of each other, on top of their straight mix."""
    both = max(yellow + blue, 0.0001)
    part = yellow / both
    return [both * (1 - part) * sum(step[i] * part ** (n + 1) for n, step in enumerate(TO_GREEN)) for i in range(3)]


def yellow_and_blue(hue, strong):
    """Green and teal count as the yellow and blue they are made of, or yellow on a teal would turn grey."""
    yellow, blue = strong * near(hue, 98, 43) / 0.17, strong * near(hue, 258, 46) / 0.30
    for (low, part, vivid), (high, next_part, next_vivid) in zip(WAY, WAY[1:]):
        if low < hue <= high:
            far = (hue - low) / (high - low)
            part, vivid = part + far * (next_part - part), vivid + far * (next_vivid - vivid)
            much = min(strong / vivid, 1.2)
            much *= smoothstep(0.2, 0.9, much)
            yellow, blue = much * part, much * (1 - part)
    fade = smoothstep(0.03, 0.09, strong)
    return yellow * fade, blue * fade


def take_apart(rgb):
    """A colour as nine numbers that can simply be averaged."""
    _light, a, b = to_lab(rgb)
    strong = math.hypot(a, b)
    hue = math.degrees(math.atan2(b, a)) % 360 if strong > 0.0001 else 0.0
    red, purple = strong * near(hue, 20, 42) / 0.22, strong * near(hue, 318, 50) / 0.25
    yellow, blue = yellow_and_blue(hue, strong)
    white = max(1 - strong / 0.03, 0.0) ** 2 * light(rgb)
    straight = [v - off for v, off in zip(rgb, bend_to_green(yellow, blue))]        # put_together adds it again
    dark = (0.3 / max(bright(rgb), DARKEST)) ** 4
    return [*straight, red, yellow, blue, purple, white, dark]


def strength(rgb):
    """How much a colour counts in a mix. Painters call it tinting strength: blue counts four times as much as yellow."""
    _light, a, b = to_lab(rgb)
    vivid = smoothstep(0.0, 0.18, math.hypot(a, b))
    return math.exp(STRENGTH * (0.4 + 0.6 * vivid) * (1 - light(rgb)))


def bend(one, other):
    """How far a mix of two hues bends: not for one alone, and most for as much of each."""
    return 4 * max(one * other, 0.0) / max(one + other, 0.0001)


def put_together(parts):
    red, yellow, blue, violet, white, dark = parts[3:]
    # Only yellow and blue that are not in a green bend with others
    yellow_alone, blue_alone = max(yellow - 2 * blue, 0.0), max(blue - 2 * yellow, 0.0)
    purple, orange, sky = bend(red, blue_alone), bend(yellow_alone, violet), bend(blue_alone, white)
    across, up = (purple * p + orange * o + sky * s for p, o, s in zip(TO_PURPLE, TO_ORANGE, TO_SKY))
    made = [v + off for v, off in zip(parts[:3], bend_to_green(yellow, blue))]
    seen = clamp(light(made))
    away = [made[0] + across / 2, made[1] - across / 2, made[2] + up]
    grey = light(away)              # the other bends change only the colour, and leave it as light as it was
    away = [v - grey for v in away]
    # A mix nears the most a screen can show gently: stopping there at once would leave a line in the blend
    limit = min((1 - seen) / v if v > 0.00001 else seen / -v if v < -0.00001 else 100000.0 for v in away)
    gentle, gently = (1 + max(limit, 0.001) ** -6) ** (-1 / 6), smoothstep(0.0, 0.5, purple + orange + sky)
    vivid = min(1.0, limit) * (1 - gently) + gentle * gently
    mixed = [clamp(seen + vivid * v) for v in away]
    # Never darker than the darkest colour in it: the average of a high power is always above that, and close to it
    least = 0.3 * max(dark, 0.0001) ** -0.25
    lift = max(least / max(bright(mixed), 0.001), 1.0)
    lift = 1 + (lift - 1) * smoothstep(DARKEST, 1.5 * DARKEST, least)
    return [min(v * lift, 1.0) for v in mixed]


def mix(one, other, share):
    """share: how much of the other colour, 0 to 1"""
    first, second = (1 - share) * strength(one), share * strength(other)
    share = second / (first + second)
    return put_together([x * (1 - share) + y * share for x, y in zip(take_apart(one), take_apart(other))])


# -- trying it out --------------------------------------------------------------------
def read(text):
    text = text.lstrip("#")
    return [int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def write(rgb):
    return "#%02x%02x%02x" % tuple(round(255 * min(1.0, max(0.0, v))) for v in rgb)


PAIRS = (("yellow + blue", "#e6d528", "#1428d2"), ("red + blue", "#dc1e1e", "#1428d2"),
         ("red + yellow", "#dc1e1e", "#e6d528"), ("red + green", "#dc1e1e", "#28aa3c"),
         ("red + teal", "#dc1e1e", "#24959e"), ("orange + blue", "#fa8214", "#1428d2"),
         ("purple + yellow", "#7828a0", "#e6d528"), ("blue + white", "#1428d2", "#ffffff"))

if __name__ == "__main__":
    if len(sys.argv) == 3:
        one, other = read(sys.argv[1]), read(sys.argv[2])
        print(" ".join(write(mix(one, other, i / 8)) for i in range(9)))
    else:
        for name, one, other in PAIRS:
            print("%-16s" % name, " ".join(write(mix(read(one), read(other), i / 4)) for i in range(5)))


# MIT No Attribution
#
# Copyright (C) 2026 proxicasper
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
# documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
# rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
# persons to whom the Software is furnished to do so.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
# WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
# COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
# OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
