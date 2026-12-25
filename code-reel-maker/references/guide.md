# Guide

## Drawing commands (`from reel import *`)

Space: `x` from -0.5 (left) to 0.5 (right), `y` from 0 (bottom) to 1 (top), `z` is depth from -0.5 to 0.5 (negative is nearer). Colours are names (`"gold"`) or hex (`"#ff4d5e"`).

| Command | Draws |
|---|---|
| `char(x, y, z, color, size)` | a character taken from the code itself; best for filling shapes |
| `dot(x, y, z, color, size)` | a glowing point |
| `light(x, y, z, color, size)` | a glowing point that twinkles |
| `line(x1, y1, x2, y2, color, n)` | a row of `n` dots |
| `star(x, y, z, size, color)` | a big star that pops in at the end |
| `snow(n)` | falling snow |
| `spin(speed)` | turns the whole shape in 3D |
| `sky(top, bottom)` | background colours |
| `say("line 1", "line 2")` | closing message, at most 2 lines |

For movement, define `frame(t)` and draw inside it; it is called for every video frame with `t` in seconds. Draw the same number of points in the same order each time, or points will jump. Random numbers repeat identically each frame, so they are safe. Things that never move go outside `frame`.

Tips: 800 to 1600 points fills a shape and still renders in seconds. The angle step `i * 2.4` spreads points evenly round a circle. Points are drawn in code order, so order them bottom to top or centre outwards for a nice build. For filled shapes, scatter `uniform()` points and keep those inside.

## reel.json

| Key | Meaning | Default |
|---|---|---|
| `name` | output file name | folder name |
| `filename` | name in the editor tab | `main.py` |
| `hook` | title while typing, `\n` for a new line | a general one |
| `reveal_text` | small line above the animation, `""` for none | "N lines of Python" |
| `bug` | `{"broken": "...", "fixed": "..."}`; `fixed` is a line in code.py, `broken` must crash | none |
| `music` | `jingle_bells`, `chill`, `none`, or an audio file in the reel folder | `chill` |
| `type_seconds` / `error_seconds` / `hold_seconds` | typing, error on screen, finished animation | 9 / 2.6 / 6 |
| `text_font` | a .ttf in the reel folder for hook and message; needed for Khmer or other non-Latin text | Poppins |

The bottom fifth of the picture stays empty because phone video apps put their own text there.
