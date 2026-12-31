# Hue blending: how to blend colours like paint

In most painting apps, blended colours don't turn out the way they do with paint. Blue and yellow are the clearest example: they go grey instead of green. Others go too dark in the middle, such as red and green. This report explains how the Krita add-on Hue Blending solves this, in enough detail to build it into your own app. It also covers what went wrong along the way, because that took most of the time.

![Eight colour pairs blended in three ways, each with its greyscale version below](hue-blending.png)

**In short**

1. Turn each colour into seven numbers that can be averaged: how light it looks, its place in Oklab, and how much red, yellow, blue and purple is in it.
2. Average those seven numbers. All smudging, spreading and layering happens on them, never on RGB.
3. Turn the average back into a colour. If it holds both yellow and blue, bend it toward green. If it holds both red and blue, bend it toward purple. If it holds both purple and yellow, bend it toward orange.
4. Set the lightness last, so that the blend looks right in black and white.

There is no pigment data, no lookup table and no colour library. The math is about 70 lines of shader code.

- [hue_blending.py](hue_blending.py): the colour math in plain Python, to read, run and compare with your own version
- [mixed_colours.py](../hue_blending/mixed_colours.py): the same for the graphics card (GLSL), plus the Prismatic mode
- [paint_mixer.py](../hue_blending/paint_mixer.py): the wet brush
- [paint_smudge.py](../hue_blending/paint_smudge.py) and [brush_tip.py](../hue_blending/brush_tip.py): the parts that are specific to Krita

The wish started with the blending in Moko, a painting app. We only looked at the colours it makes in a screenshot. We don't know how it works inside, and this method doesn't claim to be the same.

## The colour math

### Taking a colour apart

Convert sRGB to linear light and then to [Oklab](https://bottosson.github.io/posts/oklab/), which gives a hue angle and a chroma (how vivid it is). Then keep:

| Number | What it is |
|---|---|
| 1 | How light the colour looks in black and white |
| 2, 3 | Oklab `a` and `b` |
| 4, 5, 6, 7 | How much red, yellow, blue and purple is in it |

"How light it looks" is the cube root of luminance:

```
grey = cbrt(0.2126 R + 0.7152 G + 0.0722 B)      with linear R, G, B
```

Red, yellow, blue and purple are smooth bumps around a hue, multiplied by the chroma:

```
near(hue, middle, reach) = (1 - d²)²      with d = min(distance in degrees / reach, 1)

red    = chroma * near(hue,  20, 42) / 0.22
yellow = chroma * near(hue, 100, 62) / 0.17
blue   = chroma * near(hue, 250, 55) / 0.30
purple = chroma * near(hue, 318, 50) / 0.25
```

**The yellow and blue bumps must not overlap, and neither may red and blue, or yellow and purple.** This matters most of all. A single colour then never holds both halves of a pair that bends, so it comes back exactly as it went in. If they overlap, colours drift just because the brush touched them.

### Averaging

Take a weighted average of all seven numbers. With transparency, multiply them by alpha first and divide by the average alpha at the end.

### Putting it back together

```
bend(x, y, p) = (x + y) * e^p      with e = 4xy / (x + y)²

a += bend(yellow, blue, 1)   * -0.100       toward green
b += bend(yellow, blue, 1.3) *  0.135
ab += bend(red, blue, 1)      * (0.110, -0.070)       toward purple
ab += bend(yellow, purple, 1) * (0.060,  0.050)       through red and orange
light -= bend(yellow, blue, 1) * 0.06                 green is a little deeper
```

`e` is 1 when there is as much of both and 0 when there is only one. With a power of 1 the hue turns from the first bit of the other colour on. Our first version began more gently and even pushed the last part of the way back toward blue. That hid one line and made another: next to a vivid blue the mix only got lighter, as if with white, and turned green late and suddenly.

The numbers come from videos of real paint being mixed. Blue with a little yellow stays as deep as the blue while its hue turns, and gets lighter only after that. Purple and yellow don't go grey. They pass through berry, caramel and ochre.

Everything else is a straight line in Oklab. Red and yellow already make orange that way. Opposites such as red and green, or orange and blue, pass close to the middle and turn brown or greyish by themselves. We didn't need a rule for them.

Two steps remain:

**Lightness.** Oklab's own lightness is not what you see in a greyscale version, above all for vivid colours. So take the average of the greys, make it a little deeper for green, and look for the Oklab lightness that gives exactly that grey. We start with the grey itself as the lightness and correct it by the difference, six times.

**Vividness.** Some mixes are more vivid than a screen can show. Find the limit for that hue and lightness by halving an interval ten times. Cutting off right at the limit leaves a line in the blend, so for bent mixes we approach it gently:

```
chroma = wanted / (1 + (wanted / limit)⁴)^¼
```

Use that only in proportion to how much the colour was bent. Otherwise it dulls colours that were not mixed at all.

Two more things keep lines away. Next to the bluest blue a screen has, the limit drops from one hue to the next, so we let red, green and blue go down to -0.06 when looking for it. And where one of them starts again from nothing, a hard stop at 0 shows, so we round it off, also in proportion to the bend (`soft` is 0.03 at most):

```
v = (v + sqrt(v² + soft²)) / 2
```

### Test values

Your version should give these. The columns are 0, 25, 50, 75 and 100% of the second colour.

| Pair | 0 | 25 | 50 | 75 | 100 |
|---|---|---|---|---|---|
| Yellow + blue | `#e6d528` | `#8aaf38` | `#3b8a4a` | `#116476` | `#1428d2` |
| Red + blue | `#dc1e1e` | `#ba2775` | `#9529a1` | `#6a27bf` | `#1428d2` |
| Red + yellow | `#dc1e1e` | `#e45d21` | `#e88824` | `#e9af26` | `#e6d528` |
| Red + green | `#dc1e1e` | `#c35a26` | `#a57a2d` | `#7c9435` | `#28aa3c` |
| Red + teal | `#dc1e1e` | `#c15449` | `#a16f69` | `#798386` | `#24959e` |
| Orange + blue | `#fa8214` | `#b7754f` | `#7a687d` | `#4252a8` | `#1428d2` |
| Purple + yellow | `#7828a0` | `#a75281` | `#cb7869` | `#e0a552` | `#e6d528` |
| Blue + white | `#1428d2` | `#4069df` | `#7b9ced` | `#bbcef8` | `#ffffff` |

For comparison, 50% of yellow and blue is `#7d7e7d` in plain RGB and `#7092a6` on a straight line in Oklab.

What we checked:

- A colour mixed with itself comes back the same to within one step out of 255, for 1,500 random colours.
- No mix is lighter in greyscale than the two colours it came from, for 1,500 random pairs at 25, 50 and 75%. Only mixes with yellow and blue in them can be darker: 41 of those 4,500, by 0.03 at most on a scale from 0 to 1.
- The Python and the shader version give the same 8-bit result to within one step out of 255, for 2,048 random pairs at 25, 50 and 75%. More than 90% are exactly the same.

## The wet brush

Good colours are not enough. A smudge that only averages neighbouring pixels pushes colour around, and doesn't feel like paint. This brush carries paint.

It uses pictures with floating point numbers. Eight bits are too few here, because the same paint is averaged hundreds of times in one stroke. Seven numbers don't fit in one picture, so there are two:

```
paint = (light, a, b, 1) * alpha
more  = (red, yellow, blue, purple) * alpha
```

The canvas has a third one, for how much was laid down where.

The brush has two such pictures of its own, 256 by 256, for the paint in its bristles. For every touch along the stroke:

1. **Load.** The paint in the brush spreads a little between the bristles, and paint from the canvas comes in, weighted by its alpha. Without that weight, empty canvas counts as paint and thins the colour.
2. **Lay.** Paint goes from the brush onto the canvas through the shape of the brush tip.

When you show or save the result, turn the numbers back into colours, but **only where the brush has touched**. Everything else keeps its original pixels.

Our values, per radius that the brush moves:

| | |
|---|---|
| Distance between touches | 0.12 radius, with a minimum of 3 pixels for small brushes |
| Paint picked up | `1 - exp(-3 * distance)` |
| Paint laid down | `1 - exp(-8 * distance * strength)` |
| Spread between bristles | `1.6 * sqrt(distance)` radii |

With `exp`, a stroke looks the same however many touches it is cut into. Keep the same tip for about 1.5 radii before changing it, or the streaks of the bristles disappear. Shift each touch a little along the stroke at random (we use up to 0.1 radius), or evenly spaced touches leave a saw-tooth pattern along the edges.

## What went wrong

**Mixing on a painter's colour wheel.** This was our first big idea and the hardest to let go of. Put red, yellow and blue at equal distances on a wheel, average the positions, and yellow and blue meet at green. It works for a handful of pairs. But opposite colours are on opposite sides, and between them the hue is undefined, so tiny differences decide which way around it goes.
- Red and green turned purple.
- Red and teal went through a stray blue just before the grey.
- Orange and green got a grey sliver in the middle.
- There were hard lines where one hue jumped to the next.

We added a rule for each of these, and each rule caused the next problem. When you notice that you are adding exceptions, question the base. A straight line with a gentle bend fixed all four at once, with less code.

**Colours that change when nothing is mixed.** An early version turned purple and yellow greenish. A colour must only bend for the primaries it really holds.

**Dark edges.** Averaging in RGB makes some blends darker than both of their colours (175 of 1,500 random pairs), which shows as a dark rim around a stroke. Oklab doesn't have that problem, but we brought it back ourselves: real opposites get darker when they mix, so we added a rule for it, and every such blend got a dark band. Now only green gets a little deeper, evenly and by a fixed small amount. Otherwise the lightness aims for the average grey of its colours, as described above, also after the bend has changed the hue.

**Judging by eye, in colour only.** Blends that looked fine in colour had dark bands in greyscale. Always look at both. Print the largest step between neighbouring pixels too, because it finds hard lines that you no longer see after an hour of tuning.

**Copying the look instead of the colours.** At one point we imitated the paper grain in the screenshot. That was never the point. The grain belongs to the brush, and the colour math should work with any brush.

**Tuning on too few pairs.** Every version looked right on yellow and blue. Use pairs that are opposite, pairs that are close, white, black, and a few hundred random ones.

## A happy accident: Prismatic

The colour wheel was wrong for paint, but it makes beautiful rainbows, because a blend passes through every hue in between. So it stayed, as a second mode. It is `PRISMATIC` in [mixed_colours.py](../hue_blending/mixed_colours.py). Keep your failed versions until you have shown them to an artist.

## Fitting it into Krita

Skip this if you can change the code of your app. Krita gives plugins no way into its brush engine, so we needed a detour.

**One stroke, one undo.** Pixels written by a plugin don't become a proper undo step. So Krita paints a stroke of its own along with ours, at zero opacity. While that stroke is open, we write our pixels into the layer, and Krita counts them as part of it. The conditions:

- The invisible brush must paint directly into the layer ("build up"). Brushes that use "wash" only begin their undo step when the pen lifts.
- It can't be a smudge brush. Those put back the paint they picked up earlier, on top of ours.
- Wait about 50 ms after the pen lands, because Krita opens its stroke on another thread. `tryBarrierLock()` tells whether one is open: if it succeeds, nothing is going on and nothing may be written.
- Start the graphics card before the first stroke. Doing it when the pen lands is too slow, and that stroke can't be undone.

**Refreshing the screen.** Krita only redraws under its own brush, so the invisible one is bigger than ours. That alone is not enough, because it also matters when it touches. Krita redraws at a touch, and our paint arrives just after that, so it stays unseen until the next touch. With a large brush more than 100,000 finished pixels could be waiting, and they kept waiting when the pen stood still. Now the invisible brush also touches on a timer (Krita's airbrush setting), 50 times a second, or 30 for brushes larger than 400 pixels.

**Lag.** We suspected the graphics card. It takes 0.2 to 0.4 ms per touch, whatever the size of the brush. The delay came from the stroke that nobody sees, in two ways:

- Krita was working out a detailed, textured brush for nothing. Give it a plain square with no texture and no pressure settings, and only as many touches as the screen needs.
- The paint was ready but not on the screen, as described above. Mixing faster would not have helped. If a brush feels slow, measure when the paint is ready and when it can be seen, as two separate things.

**The shape of the chosen brush.** Plugins can't ask for that either. We let the real brush touch Krita's scratch pad out of sight, at five pressures and four times each, and use the picture of that as the tip.

## What it can't do

- **It is not a simulation of pigments.** It bends colours to where people expect paint to go. For real pigments, look into Kubelka-Munk and spectral mixing.
- **It forgets when the stroke ends.** The layer only stores RGB, so a green made of yellow and blue is just green for the next stroke. An app that keeps the seven numbers in its layers would not have this problem.
- **The constants are choices.** The bumps and the bends were tuned by eye and against photos of real paint. Change them if your greens should be brighter.
- **In Krita it works on 8-bit RGB layers only.** Other layers use Krita's own smudge.

## If you build this

We want this in as many painting apps as possible, so:

- **The colour math is yours to use, in any app, free or paid.** That goes for [hue_blending.py](hue_blending.py) and for the formulas and values in this report. You don't have to ask, give credit or share your code. (The license is MIT No Attribution, at the end of that file.)
- **The code of the add-on**, with the wet brush and the shaders, is under the [GNU General Public License, version 3](../LICENSE). If you share an app that contains it, share the code of that app under the same license.
- **The text and picture of this report** are under [Creative Commons Attribution-ShareAlike 4.0](LICENSE). Share and change them under the same license. You don't have to name anyone: we waive the attribution that this license asks for.

Start with [hue_blending.py](hue_blending.py) and match the test values. Then put it in a shader, and only then make the brush. If you find something better, please share it too.

Thanks to Björn Ottosson, who gave Oklab to everyone. Hue Blending is not affiliated with Krita, Procreate or Moko.
