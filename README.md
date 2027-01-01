# Hue Blending

Blend any colours in Krita like paint, with any brush you like. Yellow and blue make green, red and yellow make orange, red and blue make purple, and everything in between stays smooth.

![Eight colour pairs, blended as plain RGB, in Oklab and with Hue Blending](report/hue-blending.png)

- **Paint** blends like wet paint. Dark colours overpower light ones: a little blue turns yellow green, but a little yellow hardly changes blue. Opposite colours, such as red and green, meet in brown or grey
- Go in circles or back and forth, and the paint mixes into one even colour
- **Prismatic** passes through the hues in between, like a rainbow
- It uses the shape of the brush you chose
- It all runs on your graphics card
- It works on one layer, or picks up colours from all of them
- Every stroke is one undo step

**Do you make a drawing app?** [Please build this in](#please-put-this-in-your-app). The colour math is free for everyone.

*Not affiliated with Krita.*

## Install

1. Download `hue_blending.zip` from **Releases**.
2. In Krita, choose **Tools > Scripts > Import Python Plugin from File** and pick that file.
3. Say yes when Krita asks to enable it, then restart Krita.

## Use

Show the panel with **Settings > Dockers > Hue Blending**.

| | |
|---|---|
| **Blend with my brush**, or Alt+B | Your brush blends the colours on the picture instead of painting. Press it again to paint. It is always off when Krita starts |
| **Mode** | Paint or Prismatic |
| **Blend across layers** | Also picks up the colours of the other layers, and paints them on the one you are on |

Size and opacity work as always, and a lower opacity blends more softly. You can change the keys under **Settings > Configure Krita > Keyboard Shortcuts > Scripts**.

## New in 1.1

- **Paint** mode has new colours: clean blues and teals between blue and green, cleaner purples, and purple and yellow go through red and orange
- Dark colours overpower light ones, as with real paint
- Going in circles mixes the paint into one even colour. Keep the pen down while you do
- Going over the same place again no longer turns yellow and blue grey
- A mix is never darker than the darkest colour in it
- It can look for new versions and install them, see below

## New versions

**Tools > Scripts > Hue Blending: check for updates** looks for a new version and installs it if you like. Restart Krita to use it. The button at the bottom of the panel does the same.

After you blend for the first time, it asks whether it may look by itself, once a day. That is the only thing it ever goes online for. Nothing about you or your drawings is sent, but GitHub sees your internet address, as every website you visit does. Say no, and it only goes online when you check yourself.

If you have version 1.0, please install the newer one by hand once, as 1.0 cannot look for updates yet.

## What it needs

- RGB paint layers with 8 bits. On other layers your brush paints as usual, and the panel says why
- A graphics card with OpenGL
- Krita 5.3. Version 1.1 was tested on Linux with 5.3.1 and 5.3.5, and version 1.0 also on Windows 11 with 5.3.1. Nobody has tried it on macOS yet. Please say how it goes on Windows and macOS

A few special brushes, such as the Distort ones, blend with a soft round tip instead of their own.

## If something goes wrong

Please open an issue, and say which Krita and which system you use. If Krita crashed or froze, start it again and choose **Settings > Manage Resources > Open Resource Folder**. The file `hue_blending_crash.txt` there tells what the add-on was doing at that moment. It has no names or drawings in it, and it never leaves your computer by itself.

## Please put this in your app

Do you make a drawing or painting app? **Please take the colour math and build it in.** Blending should give artists the colours they expect, whichever ones they start with. The era of useless blending brushes should be over, in every app and not only in Krita.

It is free for any app, paid and closed ones too. You don't have to ask, pay or give credit.

- [hue_blending.py](report/hue_blending.py) is the colour math in plain Python, ready to copy or translate
- [The report](report/hue-blending.md) explains the whole method: the math, the wet brush step by step, a checklist to test your version with, which number changes what, and what went wrong along the way

Both the file and the formulas, values and step by step description in the report are under the MIT No Attribution license. The code of the Krita add-on is under the GPL, so start from the two above if your app is not.

## Made by

[proxicasper](https://github.com/proxicasper). The code was made with AI assistance.

Thanks to Björn Ottosson for [Oklab](https://bottosson.github.io/posts/oklab/).

## License

| | |
|---|---|
| The add-on | [GNU General Public License, version 3](LICENSE). If you share your own version, share its code under the same license |
| The colour math, [hue_blending.py](report/hue_blending.py) and the formulas, values and step by step description in the report | MIT No Attribution: do what you like with it |
| The text and pictures of the report | [Creative Commons Attribution-ShareAlike 4.0](report/LICENSE), and you don't have to credit anyone |

Copyright (C) 2026 proxicasper
