# Hue blending: how to blend colours like paint

In most painting apps, blended colours don't turn out the way they do with paint. Blue and yellow are the clearest example: they go grey instead of green. Purple and yellow turn a dull beige instead of orange. This report explains how the Krita add-on Hue Blending solves this, in enough detail to build it into your own app. It also covers what went wrong along the way, because that took most of the time.

![Eight colour pairs blended in three ways, each with its greyscale version below](hue-blending.png)

**In short**

1. Turn each colour into nine numbers that can be averaged: its red, green and blue, how much red, yellow, blue and purple paint is in it, and two small helpers.
2. Average those nine numbers, and let dark colours count for more than light ones. All smudging, spreading and layering happens on these numbers, never on finished colours.
3. Turn the average back into a colour. If it holds both yellow and blue, bend it toward green. If it holds both red and blue, bend it toward purple. If it holds both purple and yellow, bend it toward orange.
4. Never let a mix get darker than the darkest colour in it, and check every blend in black and white.

There is no pigment data and no colour library. The math is about 100 lines of shader code, with two short tables of numbers for green.

Building it yourself? Go to [one stroke, step by step](#one-stroke-step-by-step), [check your version](#check-your-version) and [which number changes what](#which-number-changes-what).

- [hue_blending.py](hue_blending.py): the colour math in plain Python, to read, run and compare with your own version
- [mixed_colours.py](../hue_blending/mixed_colours.py): the same for the graphics card (GLSL), plus the Prismatic mode
- [paint_mixer.py](../hue_blending/paint_mixer.py): the wet brush
- [paint_smudge.py](../hue_blending/paint_smudge.py) and [brush_tip.py](../hue_blending/brush_tip.py): the parts that are specific to Krita

The wish started with the blending in Moko, a painting app. Our first green followed the colours it makes of blue and yellow in a screenshot. Since then we have gone by real paint instead: paint charts, videos of paint being mixed, and the eye of a painter. We don't know how Moko works inside, and this method doesn't claim to be the same.

## The colour math

### Taking a colour apart

Keep red, green and blue as they are, as numbers from 0 to 1. Also convert the colour to [Oklab](https://bottosson.github.io/posts/oklab/), which gives a hue angle and a chroma (how vivid it is). That tells which paints are in it:

| Number | What it is |
|---|---|
| 1, 2, 3 | Red, green and blue as the screen gets them (sRGB, not linear light) |
| 4, 5, 6, 7 | How much red, yellow, blue and purple paint is in it |
| 8 | How much white is in it. Only greys and near greys have any |
| 9 | How dark it is, in a form that an average can't hide |

Red and purple are smooth bumps around a hue, multiplied by the chroma. So are yellow and blue, as long as the colour is not a green or a teal:

```
near(hue, middle, reach) = (1 - d²)²      with d = min(distance in degrees / reach, 1)

red    = chroma * near(hue,  20, 42) / 0.22
yellow = chroma * near(hue,  98, 43) / 0.17
blue   = chroma * near(hue, 258, 46) / 0.30
purple = chroma * near(hue, 318, 50) / 0.25
white  = max(1 - chroma / 0.03, 0)² * light
dark   = (0.3 / max(bright, 0.1))⁴
```

Yellow and blue are also multiplied by `smoothstep(0.03, 0.09, chroma)`, so that greys have none.

Two kinds of lightness are used here:

- `light` is how light the colour is in an art app's black and white: `0.299 R + 0.587 G + 0.114 B`, with red, green and blue as they are
- `bright` is how bright it really is: `0.2126 R + 0.7152 G + 0.0722 B` in linear light, turned back into sRGB. A vivid blue is much brighter than `light` says

**Green and teal are yellow and blue.** A painting only stores finished colours, so the green you just mixed is an ordinary green for the next stroke. If green were a paint of its own, yellow and blue would turn into a cloudy grey when you go over them again. So a hue between yellow and blue counts as the yellow and the blue it is made of. A table of 14 hues says how much of it is yellow and how vivid it should be. It is the `WAY` table in [hue_blending.py](hue_blending.py), and it is simply the green bend below, read backwards.

**The bumps of two colours that bend together must not overlap.** So red and blue may not, and neither may yellow and purple. This matters most of all. A single colour then never holds both halves of a pair, so it comes back exactly as it went in. If they overlap, colours drift just because the brush touched them. Yellow and blue are the exception, because what the green bend adds is taken off first: store red, green and blue *minus* the bend, and add it again at the end.

### Averaging

Take a weighted average of all nine numbers. With transparency, multiply them by alpha first and divide by the average at the end.

**Dark colours overpower light ones.** Painters call it tinting strength. A little blue turns a lot of yellow green, but a little yellow hardly changes blue. So every colour gets a weight, on top of its alpha:

```
strength = exp(2.5 * (0.4 + 0.6 * smoothstep(0, 0.18, chroma)) * (1 - light))
```

Our blue counts about four times as much as our yellow. Greys get less of it, or black would take over every mix. This one line did more for the feeling of real paint than any change to the colours.

### Putting it back together

The average of red, green and blue is the straight mix. Most pairs need nothing else: red and yellow make orange that way, and opposites such as red and green turn brown or greyish by themselves. We didn't need a rule for them.

**Purple, orange and sky blue.** These three bends are a single direction each, and as strong as there is of both colours:

```
bend(x, y) = 4xy / (x + y)

                     red minus green    blue
bend(red, blue)           -0.119        0.376      toward a clean purple
bend(yellow, purple)       0.257       -0.152      through berry and orange
bend(blue, white)         -0.332        0.487      a fresh sky blue, not a greyish one
```

Add half of "red minus green" to red, take the other half from green, and add the last number to blue. Then take away how light that made it, so the mix is as light as it was. Only blue that is not taken up by yellow counts for purple and sky blue (`blue - 2 * yellow`, if that is more than 0), and only yellow that is not taken up by blue counts for orange.

**Green.** Blue and yellow need more than one direction: blue, teal, green and then yellow. So the way is a short table of how far red, green and blue are from the straight mix, for more and more yellow. `part` is yellow / (yellow + blue).

```
off = T0 + T1 part + T2 part² + T3 part³ + T4 part⁴      for red, green and blue
off = off * (yellow + blue) * (1 - part) * part
```

The numbers are `TO_GREEN` in [hue_blending.py](hue_blending.py). They were made by choosing eight colours along the way, for a soft and for a pure yellow and blue, and fitting the table to both. Two things decide whether that way looks clean:

- **Blue stays blue** while there is only a little yellow in it.
- **Where the hue changes, the lightness changes with it.** A blue that turns toward teal but stays as dark as before looks cloudy, even when it is as vivid as a screen can show.

**Vividness.** Some mixes are more vivid than a screen can show. Take the grey that is as light as the colour, and find how far you can go from it until red, green or blue reaches 0 or 1: that is `limit`, where 1 is the colour itself. Cutting off right there leaves a line in the blend, so for bent mixes we approach it gently:

```
vivid = 1 / (1 + (1 / limit)⁶)^⅙
```

Use that only in proportion to how much the colour was bent. Otherwise it dulls colours that were not mixed at all.

**Never darker than the darkest colour.** An average of `bright` can't tell how dark the darkest colour was, but an average of a high power can, because the darkest one outweighs all others. That is what the ninth number is for:

```
least = 0.3 * dark^(-1/4)
```

If the mix is less bright than `least`, multiply it up to that. Leave near blacks alone (fade this in from 0.1 to 0.15), as there is nothing to save there.

### Test values

Your version should give these. The columns are 0, 25, 50, 75 and 100% of the second colour.

| Pair | 0 | 25 | 50 | 75 | 100 |
|---|---|---|---|---|---|
| Yellow + blue | `#e6d528` | `#1da964` | `#0879b1` | `#124acb` | `#1428d2` |
| Red + blue | `#dc1e1e` | `#92249c` | `#5226d2` | `#2b27d7` | `#1428d2` |
| Red + yellow | `#dc1e1e` | `#dd301f` | `#df4c21` | `#e17a23` | `#e6d528` |
| Red + green | `#dc1e1e` | `#d24129` | `#ac6b33` | `#6c8d39` | `#28aa3c` |
| Red + teal | `#dc1e1e` | `#d63538` | `#bd555d` | `#7e7a87` | `#24959e` |
| Orange + blue | `#fa8214` | `#88587c` | `#5041a6` | `#2c32c1` | `#1428d2` |
| Purple + yellow | `#7828a0` | `#91328d` | `#b04474` | `#d36b52` | `#e6d528` |
| Blue + white | `#1428d2` | `#1434e2` | `#1a49ee` | `#3873fb` | `#ffffff` |

As much yellow as blue gives a blue that leans to teal, because blue is the stronger one. Green needs more yellow than blue, as on a palette. For comparison, 50% of yellow and blue is `#7d7e7d` in plain RGB and `#7092a6` on a straight line in Oklab.

What we checked:

- A colour mixed with itself comes back exactly the same, for 1,500 random colours.
- No mix is darker than the darkest colour in it. For 1,500 random pairs at 25, 50 and 75%, the largest difference in `bright` was 0.003, on a scale from 0 to 1. In the black and white of an art app, 13 of those 4,500 were more than 0.005 darker, by 0.027 at most.
- Green can be lighter than both colours: 233 of the 4,500 were, by 0.12 at most.
- Blending the same place again keeps it clean: after 14 strokes over the same edge, yellow and blue still go through green and teal, without grey.
- The Python and the shader version give the same 8-bit result for more than 99.9% of 6,144 random mixes, and the others are one step out of 255 apart.

## The wet brush

Good colours are not enough. A smudge that only averages neighbouring pixels pushes colour around, and doesn't feel like paint. This brush carries paint.

It uses pictures with floating point numbers. Eight bits are too few here, because the same paint is averaged hundreds of times in one stroke. Nine numbers don't fit in one picture, so there are three:

```
paint = (red, green, blue) * alpha * strength, alpha
more  = (red paint, yellow paint, blue paint, purple paint) * alpha * strength
extra = (white, -, dark, 1) * alpha * strength
```

The last place in `extra` is what you divide by at the end. On the canvas, the second place says how much this stroke has worked the paint there.

The brush has three such pictures of its own, 256 by 256, for the paint in its bristles. For every touch along the stroke:

1. **Load.** The paint in the brush spreads a little between the bristles, and paint from the canvas comes in, weighted by its alpha. Without that weight, empty canvas counts as paint and thins the colour.
2. **Lay.** Paint goes from the brush onto the canvas through the shape of the brush tip.

**Stirring.** In the second step the brush also marks how far the paint at a place has been worked. Once its middle is over paint that was worked well, it picks up only a small part of what it would otherwise (6%), and goes on with what it holds. So going in circles or back and forth stirs everything into one even colour in about three turns, as it does with real paint. Without this, the brush gave its paint away and took new paint as fast as it moved, and the two halves of a circle still had different colours after twelve turns. Ask the middle of the brush and not every bristle, or the outer ones keep fetching fresh paint from beside the circle.

**All of it stays in the memory of the graphics card (VRAM).** The pictures are textures with 16-bit floating point numbers, and every step is a small shader that draws from one into another. Only the finished pixels go back to the app. Stirring needs no extra memory, as it uses a place in `extra` that was free. The three pictures take 24 bytes per pixel, so we don't keep the whole painting in them, only a square around the brush: 768 pixels across (14 MB) for small brushes, and up to 4096 (about 400 MB) for the largest ones. The paint in the bristles takes 3 MB.

When you show or save the result, turn the numbers back into colours, but **only where the brush has touched**. Everything else keeps its original pixels.

Our values, per radius that the brush moves:

| | |
|---|---|
| Distance between touches | 0.12 radius, with a minimum of 3 pixels for small brushes |
| Paint picked up | `1 - exp(-3 * distance)` |
| Paint laid down | `1 - exp(-8 * distance * force)`, where the force comes from the opacity and the pen pressure |
| Spread between bristles | `1.6 * sqrt(distance)` radii |
| Worked by one touch | `0.16 * distance * force` |
| Stirring begins and is complete | when 12% and 38% are worked |

With `exp`, a stroke looks nearly the same however many touches it is cut into. Keep the same tip for about 1.5 radii before changing it, or the streaks of the bristles disappear. Shift each touch a little along the stroke at random (we use up to 0.1 radius), or evenly spaced touches leave a saw-tooth pattern along the edges.

### One stroke, step by step

Everything above, in the order it happens. `canvas` and `brush` hold the nine numbers of each pixel, how much they count, and the alpha: eleven numbers in all. The brush is a square of 256 by 256 points, from -1 to 1 in both directions. We built this again as a separate small program to be sure that nothing is missing, and it stirs circles in the same way.

```
pen down:
    canvas = for each pixel: [take_apart(rgb), 1] * alpha * strength(rgb), alpha
    worked = 0 everywhere
    brush  = empty

every 0.12 radius along the stroke, at centre:
    d     = distance since the last touch, in radii
    pick  = 1 - exp(-3 * d)                     1 for the first touch of a stroke
    lay   = 1 - exp(-8 * d * force)             force: opacity and pen pressure, 0 to 1
    reach = 1.6 * sqrt(d)                       in radii

    # Load: for every point b of the brush
    stirred = smoothstep(0.12, 0.38, worked at centre)
    rate    = pick * mix(1, 0.06, stirred)
    under   = canvas at centre + b * radius
    around  = average of brush at 8 points around b, in turn at reach and at 0.6 * reach
    held    = 0.2 * brush at b + 0.8 * around
    held    = held * (1 - rate * under.alpha)                    makes room for what comes in
    held    = held * (1 - lay / 60 * (1 - under.alpha))          over empty canvas it slowly runs out
    new brush at b = held + under * rate

    # Lay: for every canvas pixel under the tip
    cover  = tip shape there, 0 to 1, * lay * selection
    wet    = brush at that place
    laid   = cover * wet.alpha
    canvas = canvas * (1 - laid) + wet * cover
    worked = worked + 0.16 * d * force * (laid / lay) * (1 - worked)

to show or save, only where worked > 0:
    rgb = put_together(nine numbers / how much they count), with the canvas alpha
```

Write the new brush and the new canvas into a second texture, and not into the one you are reading. `under` and `wet` are already multiplied by their alpha, so don't do it again.

### What it should look like

![One stroke, back and forth, and one, two, three and six circles over the edge between two colours, each with its greyscale version below](hue-blending-strokes.png)

These are real strokes with a soft round tip, each without lifting the pen. One stroke drags a little colour along. After one circle the colours are still uneven, after three they are nearly one, and after six they are.

## What went wrong

**Mixing on a painter's colour wheel.** This was our first big idea and the hardest to let go of. Put red, yellow and blue at equal distances on a wheel, average the positions, and yellow and blue meet at green. It works for a handful of pairs. But opposite colours are on opposite sides, and between them the hue is undefined, so tiny differences decide which way around it goes.
- Red and green turned purple.
- Red and teal went through a stray blue just before the grey.
- Orange and green got a grey sliver in the middle.
- There were hard lines where one hue jumped to the next.

We added a rule for each of these, and each rule caused the next problem. When you notice that you are adding exceptions, question the base. A straight line with a gentle bend fixed all four at once.

**Colours that change when nothing is mixed.** An early version turned purple and yellow greenish. A colour must only bend for the primaries it really holds.

**Dark edges.** Real opposites get darker when they mix, so we added a rule for it, and every such blend got a dark band. Later we made green deeper, as in real paint, and the deep blue just before it showed as a navy rim. Now a mix is never darker than the darkest colour it comes from. Check that with real brightness as well, because for a pure blue the usual black and white of art apps hides it.

**A line beside blue.** Our second version averaged in Oklab and bent from there. It looked even on paper, but a vivid blue stayed blue for a long stretch, got lighter as if with white, and then turned green late and suddenly. Turning it faster made a light rim, and making it deeper made a dark one. What helped was to stop guessing at single numbers: choose the colours along the way, and fit the formula to them.

**Cloudy blue.** This one took the longest. Yellow in blue kept giving a greyish haze, and we made three wrong guesses. First, mixed greens forgot what they were made of, so each new stroke mixed them into grey. Then the blue was too light, so we made it deeper, and that was worse. The last part was seen by a painter and not by our measurements: the hue changed a lot while the lightness hardly changed at all. Real colours don't do that, so the eye takes it for dirt. Now blue resists a little yellow, and when it does turn, it gets lighter too.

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

## Check your version

Most of these are mistakes that we made ourselves. Each can be tested without looking at a picture, so they can be part of your automatic tests.

| Check | What should come out |
|---|---|
| Mix a colour with itself | Exactly the same colour, for any colour |
| The test values above | The same, to within one step out of 255 |
| 10% `#e6d528` in `#1428d2` | `#1334d0`. You can hardly see it |
| 10% `#1428d2` in `#e6d528` | `#9bcc37`. Clearly on its way to green |
| The brightness of any mix | Never below the darkest colour in it. Test real brightness, and the black and white your app uses |
| 1,000 steps from one colour to another | No sudden jump. Ours are 3 steps out of 255 or less |
| 14 strokes over the same edge, each starting from the saved picture | Green and teal are still there, without a grey band |
| Three circles over an edge, without lifting the pen | Nearly one colour all the way around |
| The same stroke cut into twice as many touches | Looks nearly the same. Ours differ by 1 or 2 steps out of 255 on average |
| A stroke over half transparent paint | The edges don't get darker or lighter |
| A stroke inside a selection | Not one pixel changes outside it |
| Another tool chosen in the middle of a stroke | Each tool keeps its own brush |

Use pure colours, such as `#0000ff` and `#ffff00`, as well as softer ones. Most lines and rims only show up beside pure ones.

## Which number changes what

| To get | Change | Ours |
|---|---|---|
| Dark colours that take over less, or more | The 2.5 in `strength`. At 0, all colours count the same | 2.5 |
| Black and greys that take over less, or more | The 0.4 in `strength` | 0.4 |
| Circles that mix sooner, and paint that is carried further | Less paint picked up: the 3 in `pick`. With 1.5, three circles were twice as even | 3 |
| A softer stroke that leaves more of what was there | The 8 in `lay`, or the opacity | 8 |
| Circles that keep their colours apart | The 0.06 in `rate`. At 1, nothing is stirred | 0.06 |
| Stirring that begins sooner, or later | 0.12 and 0.38 in `stirred`. Too low, and a single stroke changes as well | 0.12, 0.38 |
| Streaks from the bristles, or a smoother stroke | The 1.6 in `reach`. Less leaves more streaks | 1.6 |
| A longer stroke over empty canvas | The 60 | 60 |
| Other greens and teals | Choose new colours along the way, and fit `TO_GREEN` to them. Then make `WAY` from the result, as the two have to match | |

Change one at a time, and go through the checks above each time.

## Other situations

We haven't tried these, so take them as advice and not as results.

- **Layers that remember.** If your app can keep the nine numbers with the layer, a mix stays what it is made of from one stroke to the next. That costs more memory, so perhaps only for layers that are still wet.
- **Wide colour screens**, such as Display P3. The formulas expect sRGB. The simplest way is to convert to sRGB and back, which loses the most vivid colours. To keep those, use the brightness weights of your colour space, and fit the green table again.
- **More than 8 bits per colour** should need no change, as all the math is done in floating point.
- **Little memory on the graphics card.** Work on a smaller square around the brush and move it along, or keep the picture at half size while a very large brush is moving.

## What it can't do

- **It is not a simulation of pigments.** It bends colours to where people expect paint to go, and mixes stay lighter than they do with real paint. For real pigments, look into Kubelka-Munk and spectral mixing.
- **It forgets when the stroke ends.** The layer only stores RGB. Greens and teals are taken apart into yellow and blue again, but an orange made of red and yellow is just orange for the next stroke. An app that keeps the nine numbers in its layers would not have this problem.
- **The constants are choices.** The bumps and the bends were tuned by eye, against paint charts and videos of real paint. Change `STRENGTH` if dark colours take over too much for you.
- **In Krita it works on 8-bit RGB layers only.** Other layers use Krita's own smudge.

## If you build this

We want this in as many painting apps as possible, so:

- **The colour math is yours to use, in any app, free or paid.** That goes for [hue_blending.py](hue_blending.py) and for the formulas, values and step by step description in this report. You don't have to ask, give credit or share your code. (The license is MIT No Attribution, at the end of that file.)
- **The code of the add-on**, with the wet brush and the shaders, is under the [GNU General Public License, version 3](../LICENSE). If you share an app that contains it, share the code of that app under the same license.
- **The text and pictures of this report** are under [Creative Commons Attribution-ShareAlike 4.0](LICENSE). Share and change them under the same license. You don't have to name anyone: we waive the attribution that this license asks for.

Start with [hue_blending.py](hue_blending.py) and match the test values. Then put it in a shader, and only then make the brush, with the step by step description and the checks beside it. If you find something better, please share it too.

Thanks to Björn Ottosson, who gave Oklab to everyone. Hue Blending is not affiliated with Krita, Procreate or Moko.
