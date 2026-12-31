"""The "Paint" way of hue blending in plain Python, to read, try out and compare your own version with.

    python3 hue_blending.py                     the test values from hue-blending.md
    python3 hue_blending.py "#e6d528" "#1428d2"   one blend, in nine steps

Use it in any app, free or paid, without asking or giving credit. The license is at the end of this file.

It does the same as PAINT in hue_blending/mixed_colours.py, which runs on the graphics card.
"""
import math
import sys

TO_GREEN, TO_PURPLE, TO_ORANGE = (-0.100, 0.135), (0.110, -0.070), (0.060, 0.050)
DEEPER = 0.06       # how much deeper green is, as with real paint. Without this blue looks paler before it turns green


# -- colour spaces ----------------------------------------------------------------
def linear(c):
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]


def screen(c):
    c = [min(1.0, max(0.0, v)) for v in c]
    return [v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in c]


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


def lab_to_linear(light, a, b):
    lms = [(light + 0.3963377774 * a + 0.2158037573 * b) ** 3, (light - 0.1055613458 * a - 0.0638541728 * b) ** 3,
           (light - 0.0894841775 * a - 1.2914855480 * b) ** 3]
    return [dot(lms, row) for row in ((4.0767416621, -3.3077115913, 0.2309699292),
                                      (-1.2684380046, 2.6097574011, -0.3413193965),
                                      (-0.0041960863, -0.7034186147, 1.7076147010))]


def grey(lin):
    """How light a colour looks in black and white."""
    return max(0.0, dot(lin, (0.2126, 0.7152, 0.0722))) ** (1 / 3)


def most(light, way):
    """The most vivid a hue can be on a screen when it is that light."""
    low, high = 0.0, 0.4
    for _ in range(10):
        middle = (low + high) / 2
        if all(-0.06 < v < 1.002 for v in lab_to_linear(light, middle * way[0], middle * way[1])):
            low = middle
        else:
            high = middle
    return low


# -- the blending itself ------------------------------------------------------------
def near(hue, middle, reach):
    away = min(abs((hue - middle + 180) % 360 - 180) / reach, 1.0)
    return (1 - away * away) ** 2


def take_apart(rgb):
    """A colour as seven numbers that can simply be averaged."""
    _light, a, b = to_lab(rgb)
    strong = math.hypot(a, b)
    hue = math.degrees(math.atan2(b, a)) if strong > 0.0001 else 0.0
    return [grey(linear(rgb)), a, b, strong * near(hue, 20, 42) / 0.22, strong * near(hue, 100, 62) / 0.17,
            strong * near(hue, 250, 55) / 0.30, strong * near(hue, 318, 50) / 0.25]


def bend(one, other, gently):
    both = max(one + other, 0.0001)
    even = 4 * max(one * other, 0.0) / (both * both)
    return both * even ** gently


def put_together(parts):
    value, a, b, red, yellow, blue, violet = parts
    green, purple, orange = bend(yellow, blue, 1), bend(red, blue, 1), bend(yellow, violet, 1)
    a += green * TO_GREEN[0] + purple * TO_PURPLE[0] + orange * TO_ORANGE[0]
    b += bend(yellow, blue, 1.3) * TO_GREEN[1] + purple * TO_PURPLE[1] + orange * TO_ORANGE[1]
    wanted, target = math.hypot(a, b), max(value - DEEPER * green, 0.0)
    way = (a / wanted, b / wanted) if wanted > 0.0001 else (1.0, 0.0)
    t = min(1.0, max(0.0, (green + purple + orange) / 0.9))
    gently, light = t * t * (3 - 2 * t), target
    soft = 0.03 * gently
    for _ in range(6):
        limit = most(light, way)
        gentle = wanted / (1 + (wanted / max(limit, 0.0001)) ** 4) ** 0.25
        strong = min(wanted, limit) * (1 - gently) + gentle * gently
        made = lab_to_linear(light, strong * way[0], strong * way[1])
        made = [min((v + math.sqrt(v * v + soft * soft)) / 2, 1.0) for v in made]
        light = min(1.0, max(0.0, light + target - grey(made)))
    return screen(made)


def mix(one, other, share):
    """share: how much of the other colour, 0 to 1"""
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
