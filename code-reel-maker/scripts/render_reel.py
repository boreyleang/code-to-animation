#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "numpy>=2.2.6",
#     "opencv-python-headless>=5.1.0.95",
#     "pillow>=12.3.0",
#     "pygments>=2.21.1",
# ]
# ///
"""Render a vertical 'code becomes animation' reel.

usage: uv run render_reel.py <reel folder> [--out DIR] [--stills]

The folder holds code.py (shown on screen AND really executed) and reel.json.
See references/guide.md for every option.
"""
import argparse, json, math, random, subprocess, sys, traceback, types, wave
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

W, H, FPS, SR = 1080, 1920, 30, 44100
FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
MONO = str(FONTS / "JetBrainsMono-Bold.ttf")
MAX_LINES, MAX_COLS = 24, 42
CARD = (40, 380, 1040, 1530)            # editor card; space below stays free
CODE_X, CODE_Y = 122, 492
RUN_BTN = (846, 402, 1012, 466)
COL = dict(text="#e6edf3", kw="#ff7b9c", str="#a5e075", num="#ffb86c", com="#7d8799",
           fn="#7cc7ff", cls="#ffd866", op="#c9b6ff")


def rgb(c):
    if isinstance(c, str):
        return ImageColor.getrgb(c)[:3]              # "#ff4d5e" or a name such as "gold"
    return tuple(int(v) for v in c)


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def smooth(v):
    v = clamp(v)
    return v * v * (3 - 2 * v)


# ---------------------------------------------------------------- the `reel` module
class Stage:
    """Collects what code.py draws. x: -0.5..0.5, y: 0 (floor)..1 (top), z: depth."""

    def __init__(self):
        self.ops, self.stars, self.words = [], [], []
        self.sky_cols, self.snow_n, self.spin_v, self.frame = ("#0d1b3d", "#03050d"), 0, 0.0, None

    def module(self):
        m = types.ModuleType("reel")
        s = self

        def dot(x, y, z=0, color="#ffffff", size=1.0, twinkle=False):
            s.ops.append((x, y, z, rgb(color), size, 2 if twinkle else 1))

        def light(x, y, z=0, color="gold", size=1.0):
            dot(x, y, z, color, size, True)

        def char(x, y, z=0, color="#4ade80", size=1.0):
            s.ops.append((x, y, z, rgb(color), size, 0))

        def line(x1, y1, x2, y2, color="#ffffff", n=60, size=0.7):
            for i in range(n):
                k = i / max(1, n - 1)
                dot(x1 + (x2 - x1) * k, y1 + (y2 - y1) * k, 0, color, size)

        def star(x=0, y=1.0, z=0, size=1.0, color="#ffe27a"):
            s.stars.append((x, y, z, size, rgb(color)))

        def snow(n=200): s.snow_n = n
        def spin(speed=0.6): s.spin_v = speed
        def sky(top, bottom="#03050d"): s.sky_cols = (top, bottom)
        def say(*lines): s.words = [str(l) for l in lines]
        for f in (dot, light, char, line, star, snow, spin, sky, say):
            setattr(m, f.__name__, f)
        m.__all__ = ["dot", "light", "char", "line", "star", "snow", "spin", "sky", "say"]
        return m


def run_code(src, fname):
    """Really execute the code. Returns (stage, error text or None)."""
    st = Stage()
    sys.modules["reel"] = st.module()
    random.seed(7)
    ns = {"__name__": "__main__"}
    try:
        exec(compile(src, fname, "exec"), ns)
    except Exception as e:
        no = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == fname]
        return st, (no[-1] if no else getattr(e, "lineno", 0), type(e).__name__, str(e))
    st.frame = ns.get("frame") if callable(ns.get("frame")) else None
    return st, None


def ops_at(st, t):
    if not st.frame:
        return st.ops
    keep = st.ops
    st.ops = list(keep)
    random.seed(7)                       # same random numbers each frame, so nothing flickers
    st.frame(t)
    out, st.ops = st.ops, keep
    return out


# ---------------------------------------------------------------- code layout
def colour_map(src):
    cols, prev = [], ""
    for tok, val in lex(src, PythonLexer(stripnl=False, ensurenl=False)):
        c = "text"
        if tok in Token.Comment: c = "com"
        elif tok in Token.Keyword or tok in Token.Operator.Word: c = "kw"
        elif tok in Token.Literal.String: c = "str"
        elif tok in Token.Literal.Number: c = "num"
        elif tok in Token.Name.Class or tok in Token.Name.Exception: c = "cls"
        elif tok in Token.Name.Function or tok in Token.Name.Builtin: c = "fn"
        elif tok in Token.Operator: c = "op"
        cols += [rgb(COL[c])] * len(val)
    return cols


class Editor:
    def __init__(self, lines, fname, hook, text_font):
        n, longest = len(lines), max(map(len, lines))
        if n > MAX_LINES or longest > MAX_COLS:
            sys.exit(f"code.py is {n} lines x {longest} columns; the phone screen fits "
                     f"{MAX_LINES} x {MAX_COLS}. Shorten: "
                     + "; ".join(f"line {i + 1} ({len(l)})" for i, l in enumerate(lines) if len(l) > MAX_COLS))
        self.fs = int(min(42, 890 / (0.6 * longest), (CARD[3] - CODE_Y - 30) / n / 1.38))
        self.cw, self.lh = self.fs * 0.6, self.fs * 1.38
        self.font = ImageFont.truetype(MONO, self.fs)
        self.fname, self.hook, self.tf = fname, hook, text_font
        self.base = self._base(n)

    def _base(self, n):
        im = Image.fromarray(gradient("#1b2140", "#090b16"))
        d = ImageDraw.Draw(im)
        fit_text(d, self.hook, self.tf, 76, 270, "#ffffff")
        d.rounded_rectangle(CARD, 34, fill="#12162a", outline="#323a5e", width=3)
        for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            d.ellipse((74 + i * 38, 422, 98 + i * 38, 446), fill=c)
        d.text((210, 434), self.fname, font=ImageFont.truetype(MONO, 30), fill="#aab4d4", anchor="lm")
        d.line((42, 478, 1038, 478), fill="#262d4c", width=2)
        d.rounded_rectangle(RUN_BTN, 30, fill="#22c55e")
        x, y = RUN_BTN[0] + 32, (RUN_BTN[1] + RUN_BTN[3]) // 2
        d.polygon([(x, y - 15), (x, y + 15), (x + 24, y)], fill="#06240f")
        d.text((x + 38, y), "Run", font=ImageFont.truetype(MONO, 34), fill="#06240f", anchor="lm")
        f = ImageFont.truetype(MONO, int(self.fs * .72))
        for i in range(n):
            d.text((104, CODE_Y + self.lh * (i + .5)), str(i + 1), font=f, fill="#465078", anchor="rm")
        return im

    def pos(self, row, col):
        return CODE_X + col * self.cw, CODE_Y + row * self.lh

    def put(self, d, row, col, ch, colour):
        x, y = self.pos(row, col)
        d.text((x, y + self.lh / 2), ch, font=self.font, fill=colour, anchor="lm")


def gradient(top, bottom):
    a, b = np.array(rgb(top), float), np.array(rgb(bottom), float)
    k = np.linspace(0, 1, H)[:, None]
    row = a * (1 - k) + b * k
    img = np.repeat(row[:, None, :], W, 1)
    img += np.random.default_rng(1).uniform(-.8, .8, (H, W, 1))     # hides banding
    return np.clip(img, 0, 255).astype(np.uint8)


def fit_text(d, text, font, size, cy, fill, stroke=0):
    lines = text.split("\n") if isinstance(text, str) else text
    while size > 24:
        f = ImageFont.truetype(font, size)
        if max(d.textlength(l, font=f) for l in lines) <= 900: break
        size -= 2
    for i, l in enumerate(lines):
        y = cy + (i - (len(lines) - 1) / 2) * size * 1.25
        d.text((W / 2, y), l, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill="#000000")


# ---------------------------------------------------------------- sprites
_glyphs, _dots = {}, {}


def glyph(ch, size, colour):
    k = (ch, size, colour)
    if k not in _glyphs:
        im = Image.new("RGB", (size + 6, int(size * 1.4) + 6))
        ImageDraw.Draw(im).text((im.width / 2, im.height / 2), ch, font=ImageFont.truetype(MONO, size),
                                fill=colour, anchor="mm")
        _glyphs[k] = np.asarray(im).copy()
    return _glyphs[k]


def glow(r, colour):
    k = (r, colour)
    if k not in _dots:
        R = r * 4
        yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
        q = np.sqrt(xx ** 2 + yy ** 2)
        halo = np.clip(1 - q / R, 0, 1) ** 2.6 * .6
        core = np.clip(r + .5 - q, 0, 1)
        v = np.array(colour) * halo[..., None] + (np.array(colour) * .45 + 140) * core[..., None]
        _dots[k] = np.clip(v, 0, 255).astype(np.uint8)
    return _dots[k]


def add(img, spr, x, y, op=cv2.add):
    h, w = spr.shape[:2]
    x, y = int(round(x - w / 2)), int(round(y - h / 2))
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x0 < x1 and y0 < y1:
        roi = img[y0:y1, x0:x1]
        op(roi, spr[y0 - y:y1 - y, x0 - x:x1 - x], dst=roi)


def dim(c, k):
    k = round(clamp(k, 0, 1.2) * 8) / 8          # few brightness steps, so sprites are reused
    return tuple(int(min(255, v * k) // 4 * 4) for v in c)


def project(x, y, z, ang):
    c, s = math.cos(ang), math.sin(ang)
    x, z = x * c - z * s, x * s + z * c
    p = 1 / (1 + z * .45)
    return W / 2 + x * 880 * p, 1260 - y * 800 * p - z * 110, z, p


# ---------------------------------------------------------------- the reveal
class Reveal:
    FLY, STAGGER = 1.5, 2.2

    def __init__(self, st, src_chars, reveal_text, text_font):
        self.st, self.src, self.tf = st, src_chars, text_font
        self.bg = gradient(*st.sky_cols)
        r = random.Random(3)
        self.jit = [(r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(0, 6.28)) for _ in range(4096)]
        self.flakes = [(r.random() * W, r.random() * H, r.choice((2, 2, 3, 4)), r.uniform(0, 6.28))
                       for _ in range(st.snow_n)]
        self.top = self._text([reveal_text], 46, 250, "#cfd8ff") if reveal_text else None
        self.words = self._text(st.words, 88, 1425, "#ffffff") if st.words else None
        self.settled = self.FLY + self.STAGGER

    def _text(self, lines, size, cy, fill):
        im = Image.new("RGB", (W, H))
        fit_text(ImageDraw.Draw(im), lines, self.tf, size, cy, fill)
        return np.asarray(im).copy()

    def draw(self, t, editor_img):
        k = smooth(t / .7)
        img = cv2.addWeighted(self.bg, k, editor_img, 1 - k, 0) if k < 1 else self.bg.copy()
        for x, y, r, ph in self.flakes:
            yy = (y + t * (45 + r * 32)) % H
            add(img, glow(r, (120, 135, 160)), (x + math.sin(t + ph) * 22) % W, yy) if k > .5 else None
        ang, ops = self.st.spin_v * t, ops_at(self.st, t)
        n, todo = len(ops), []
        for i, (x, y, z, col, size, kind) in enumerate(ops):
            px, py, depth, p = project(x, y, z, ang)
            todo.append((-depth, i, px, py, p, col, size, kind))
        todo.sort(key=lambda q: q[0])
        for nd, i, px, py, p, col, size, kind in todo:
            ch, sx, sy, scol = self.src[i % len(self.src)]
            jx, jy, ph = self.jit[i % 4096]
            u = clamp((t - .15 - self.STAGGER * i / max(1, n)) / self.FLY)
            e = smooth(u)
            if u < 1:                                # leave the code, swirl, land on the shape
                if u == 0 and i >= len(self.src): continue
                a = math.sin(u * math.pi)
                px = sx + (px - sx) * e + a * jx * 260
                py = sy + (py - sy) * e + a * (jy * 160 - 120)
            light = .72 + nd * .9
            if kind == 0 or u < .75:
                c = tuple(int(scol[j] + (col[j] - scol[j]) * round(e * 4) / 4) for j in range(3))
                fs = max(12, int(round((26 * (1 - e) + 25 * size * p * e) / 2) * 2))
                add(img, glyph(ch, fs, dim(c, light if u == 1 else 1)), px, py, cv2.max)
            else:
                if kind == 2: light *= .75 + .55 * math.sin(t * 5 + ph)
                add(img, glow(max(2, int(round(6.5 * size * p))), dim(col, light)), px, py)
        for x, y, z, size, col in self.st.stars:
            u = clamp((t - self.settled + .5) / .45)
            if u > 0:
                px, py, *_ = project(x, y, z, ang)
                self._star(img, px, py, 62 * size * (u + .35 * math.sin(u * math.pi)), col, t)
        if self.top is not None:
            self._fade(img, self.top, (t - 1) / .6, 190, 310)
        if self.words is not None:
            self._fade(img, self.words, (t - self.settled) / .5, 1290, 1560)
        flash = clamp(1 - abs(t - self.settled - .05) / .25) * 60
        return cv2.add(img, np.full_like(img, int(flash))) if flash > 1 else img

    @staticmethod
    def _fade(img, layer, k, y0, y1):
        k = smooth(k)
        if k > 0:
            roi = img[y0:y1]
            cv2.addWeighted(roi, 1, layer[y0:y1], k, 0, dst=roi)

    @staticmethod
    def _star(img, x, y, R, col, t):
        add(img, glow(int(20 + 3 * math.sin(t * 4)), tuple(int(c * .55) for c in col)), x, y)
        pts = [(x + math.sin(a) * r, y - math.cos(a) * r) for a, r in
               ((i * math.pi / 5 , R if i % 2 == 0 else R * .45) for i in range(10))]
        cv2.fillPoly(img, [np.int32(np.array(pts) * 16)], col, cv2.LINE_AA, 4)


# ---------------------------------------------------------------- sound (all made here, no licences)
def note(freq, dur, kind="bell"):
    t = np.arange(int(SR * dur)) / SR
    if kind == "bell":
        w = sum(a * np.sin(2 * np.pi * freq * m * t) * np.exp(-t * d)
                for m, a, d in ((1, 1, 4), (2, .5, 6), (3.01, .28, 9), (5.4, .12, 14)))
    else:
        w = (np.sin(2 * np.pi * freq * t) + .3 * np.sin(4 * np.pi * freq * t)) * np.exp(-t * 5)
    w[-300:] *= np.linspace(1, 0, 300)
    return w


# (midi note, beats). Jingle Bells (1857) is public domain.
JINGLE = [(76, 1), (76, 1), (76, 2), (76, 1), (76, 1), (76, 2), (76, 1), (79, 1), (72, 1.5), (74, .5), (76, 4),
          (77, 1), (77, 1), (77, 1.5), (77, .5), (77, 1), (76, 1), (76, 1), (76, .5), (76, .5),
          (79, 1), (79, 1), (77, 1), (74, 1), (72, 4)]
JBASS = [48, 48, 48, 48, 53, 48, 55, 48]
CHILL = [(n, .5) for c in ((60, 64, 67, 71), (57, 60, 64, 67), (53, 57, 60, 64), (55, 59, 62, 65))
         for n in (c[0], c[1], c[2], c[3], c[2] + 12, c[3], c[2], c[1])]
CBASS = [36, 33, 41, 43]


def tune(name, secs, soft):
    mel, bass, bpm = (JINGLE, JBASS, 200) if name == "jingle_bells" else (CHILL, CBASS, 100)
    out, beat, pos, i = np.zeros(int(SR * (secs + 2))), 60 / bpm, 0.0, 0
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)

    def mix(w, at, g):
        a = int(at * SR)
        if a < len(out):
            w = w[:len(out) - a]
            out[a:a + len(w)] += w * g
    while pos * beat < secs:
        m, b = mel[i % len(mel)]
        mix(note(hz(m), min(1.6, b * beat + .7), "pluck" if soft else "bell"), pos * beat, .3)
        pos, i = pos + b, i + 1
    for j in range(int(secs / beat / 4) + 1):
        for q in range(0, 4, 2):
            mix(note(hz(bass[j % len(bass)]), .8, "pluck"), (j * 4 + q) * beat, .34)
        if not soft and name == "jingle_bells":            # sleigh bells on each beat
            for q in range(4):
                s = np.random.default_rng(q).normal(size=int(SR * .09))
                mix(np.diff(s, prepend=0) * np.exp(-np.arange(len(s)) / 900), (j * 4 + q) * beat, .035)
    out = out[:int(secs * SR)]
    f = min(len(out) // 2, int(.12 * SR))
    if f:
        out[-f:] *= np.linspace(1, 0, f)
    return out


def load_music(path, secs):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-i", str(path), "-t", str(secs), "-ac", "1",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(float)


def build_audio(path, total, keys, taps, err, quiet, loud, landed, music, folder):
    a, rng = np.zeros(int(total * SR) + SR), np.random.default_rng(5)

    def mix(w, at, g):
        i = int(at * SR)
        w = w[:max(0, len(a) - i)]
        a[i:i + len(w)] += w * g
    last = -1
    for k in keys:
        if k - last < .035: continue               # very fast typing still sounds like separate keys
        last = k
        n = int(SR * .035)
        w = rng.normal(size=n) * np.exp(-np.arange(n) / 160) + .6 * np.sin(np.arange(n) * rng.uniform(.10, .16)) * np.exp(-np.arange(n) / 350)
        mix(w, k, rng.uniform(.07, .12))
    for t in taps:
        mix(note(880, .15, "pluck"), t, .35)
    if err is not None:
        for d, f in ((0, 196), (.22, 147)):
            t = np.arange(int(SR * (.2 if d == 0 else .5))) / SR
            mix(np.sign(np.sin(2 * np.pi * f * t)) * np.exp(-t * 4), err + d, .2)
    n = int(SR * 3.4)                                # rising shimmer while the characters fly
    for i in range(26):
        mix(note(700 * 2 ** (i / 9), .5, "bell"), loud + .2 + i * .125, .035)
    mix(note(1568, 1.8), landed, .3); mix(note(2093, 1.8), landed + .07, .25)
    if music and music != "none":
        own = music not in ("jingle_bells", "chill")
        track = load_music(folder / music, total) if own else None
        for t0, t1, g, soft in [(*q, .3, True) for q in quiet] + [(loud, total, .85, False)]:
            seg = track[int(t0 * SR):int(t1 * SR)] if own else tune(music, t1 - t0, soft)
            mix(seg, t0, g)
    a = a[:int(total * SR)]
    a[-int(.8 * SR):] *= np.linspace(1, 0, int(.8 * SR))
    a = np.tanh(a / max(1e-6, np.abs(a).max()) * 1.4)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((a * 30000).astype("<i2").tobytes())


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder"); ap.add_argument("--out")
    ap.add_argument("--stills", action="store_true", help="only save a contact sheet to check the look")
    o = ap.parse_args()
    folder = Path(o.folder); cfg = json.loads((folder / "reel.json").read_text("utf-8"))
    out = Path(o.out or folder); out.mkdir(parents=True, exist_ok=True)
    name, fname = cfg.get("name", folder.resolve().name), cfg.get("filename", "main.py")
    tf = str(folder / cfg["text_font"]) if cfg.get("text_font") else str(FONTS / "Poppins-Bold.ttf")
    good = (folder / "code.py").read_text("utf-8").rstrip("\n").replace("\t", "    ")
    lines = good.split("\n")

    # run the finished code for real; if there is a gag error, that must really happen too
    st, e = run_code(good, fname)
    if e: sys.exit(f"code.py crashed on line {e[0]}: {e[1]}: {e[2]}")
    if not ops_at(st, 0): sys.exit("code.py drew nothing: call dot() or char().")
    first, bug, err = lines, cfg.get("bug"), None
    if bug:
        row = next((i for i, l in enumerate(lines) if l.strip() == bug["fixed"].strip()), None)
        if row is None: sys.exit(f"bug.fixed line not found in code.py: {bug['fixed']}")
        ind = lines[row][:len(lines[row]) - len(lines[row].lstrip())]
        first = lines[:row] + [ind + bug["broken"].strip()] + lines[row + 1:]
        _, err = run_code("\n".join(first), fname)
        if not err: sys.exit("The broken version runs fine, so there is no error to show.")

    ed = Editor(first if len(max(first, key=len)) > len(max(lines, key=len)) else lines, fname,
                cfg.get("hook", "I asked Python to draw this"), tf)

    # --- typing schedule
    src1 = "\n".join(first); cols1 = colour_map(src1)
    r, t, events, keys = random.Random(1), 0.0, [], []
    row_ = col_ = 0
    for i, ch in enumerate(src1):
        if ch == "\n":
            t += 2.5; events.append((t, row_, col_, None, None)); row_, col_ = row_ + 1, 0
            continue
        lead = first[row_][:col_].strip() == "" and ch == " "
        t += 0 if lead else r.uniform(.6, 1.5)
        events.append((t, row_, col_, ch, cols1[i])); col_ += 1
    T0, scale = .4, cfg.get("type_seconds", 5) / t
    events = [(T0 + a * scale, *b) for a, *b in events]
    keys = [ev[0] for ev in events if ev[3] != " "]
    t_typed = events[-1][0]
    taps, t_err, t_fix, fix_ev, quiet = [t_typed + .5], None, None, [], [(0, t_typed + .5)]
    t_go = t_typed + .75
    if err:
        t_err = t_go + .15; t_fix = t_err + cfg.get("error_seconds", 2)
        old, new = first[row], lines[row]
        same = 0
        while same < min(len(old), len(new)) and old[same] == new[same]: same += 1
        tt = t_fix + .45
        for c in range(len(old) - 1, same - 1, -1):
            tt += .07; fix_ev.append((tt, old[:c]))
        for c in range(same + 1, len(new) + 1):
            tt += .1; fix_ev.append((tt, new[:c]))
        keys += [f[0] for f in fix_ev]
        taps.append(tt + .5); t_go = tt + .75
    cols = colour_map(good); src_chars, i = [], 0
    for rr, l in enumerate(lines):
        for cc, ch in enumerate(l):
            if ch != " ":
                x, y = ed.pos(rr, cc); src_chars.append((ch, x + ed.cw / 2, y + ed.lh / 2, cols[i]))
            i += 1
        i += 1
    rv = Reveal(st, src_chars, cfg.get("reveal_text", f"{len(lines)} lines of Python"), tf)
    total = t_go + rv.settled + cfg.get("hold_seconds", 8)

    layer = ed.base.copy(); ld = ImageDraw.Draw(layer)
    done, fixed_at, cursor = 0, -1, (0, 0)
    final_layer = None

    def row_redraw(text):
        x0, y0 = ed.pos(row, 0)
        ld.rectangle((x0 - 4, y0, 1030, y0 + ed.lh), fill="#2a2140")
        for c, (ch, colr) in enumerate(zip(text, colour_map(text) if text else [])):
            ed.put(ld, row, c, ch, colr)

    def frame_at(t):
        nonlocal done, fixed_at, cursor, final_layer
        while done < len(events) and events[done][0] <= t:
            _, rr, cc, ch, colr = events[done]; done += 1
            if ch is None: cursor = (rr + 1, 0)
            else: ed.put(ld, rr, cc, ch, colr); cursor = (rr, cc + 1)
        if err and t >= t_fix + .2 and fixed_at < 0:
            fixed_at = 0; row_redraw(first[row]); cursor = (row, len(first[row]))
        while err and fixed_at >= 0 and fixed_at < len(fix_ev) and fix_ev[fixed_at][0] <= t:
            txt = fix_ev[fixed_at][1]; fixed_at += 1
            row_redraw(txt); cursor = (row, len(txt))
        if t >= t_go:
            if final_layer is None: final_layer = np.asarray(layer).copy()
            return rv.draw(t - t_go, final_layer)
        im = layer.copy(); d = ImageDraw.Draw(im)
        if t < t_typed or int(t * 2.5) % 2 == 0:
            x, y = ed.pos(*cursor)
            d.rectangle((x + 1, y + ed.lh * .14, x + 5, y + ed.lh * .86), fill="#7cc7ff")
        for tap in taps:                                   # finger tap on Run
            u = (t - tap + .25) / .5
            if 0 < u < 1:
                cx, cy = (RUN_BTN[0] + RUN_BTN[2]) / 2, (RUN_BTN[1] + RUN_BTN[3]) / 2 + 6
                R = 34 + 46 * smooth(u)
                ov = Image.new("RGBA", (200, 200)); q = ImageDraw.Draw(ov)
                q.ellipse((100 - R, 100 - R, 100 + R, 100 + R), outline=(255, 255, 255, int(255 * (1 - u))), width=7)
                q.ellipse((70, 70, 130, 130), fill=(255, 255, 255, int(190 * (1 - u))))
                im.paste(ov, (int(cx - 100), int(cy - 100)), ov)
        shake = 0
        if err and t_err <= t < t_fix + .3:
            k = smooth((t - t_err) / .2) * (1 - smooth((t - t_fix) / .3))
            y = int(CARD[3] - 440 * k)
            d.rounded_rectangle((52, y, 1028, y + 428), 26, fill="#1d0a12", outline="#ff4d6d", width=4)
            m = ImageFont.truetype(MONO, 30)
            d.text((84, y + 34), f"$ python {fname}", font=m, fill="#9aa5c9")
            d.text((84, y + 88), "Traceback (most recent call last):", font=m, fill="#c98b99")
            d.text((84, y + 134), f"  line {err[0]}, in {fname}", font=m, fill="#c98b99")
            f = 52
            while f > 26 and max(len(err[1]) + 1, len(err[2])) * f * .6 > 910: f -= 1
            fb = ImageFont.truetype(MONO, f)
            d.text((84, y + 210), err[1] + ":", font=fb, fill="#ff5c7a")
            d.text((84, y + 210 + f * 1.4), err[2], font=fb, fill="#ffffff")
            shake = int(14 * math.sin(t * 70) * clamp(1 - (t - t_err) / .45))
        a = np.asarray(im)
        return np.roll(a, shake, 1) if shake else a

    nf = int(total * FPS)
    print(f"{name}: {total:.1f}s (coding {t_go:.1f}s, animation {total - t_go:.1f}s), {len(ops_at(st, 0))} particles, error={err}")
    if o.stills:
        marks = [T0 + 1.5, t_typed + .5] + ([t_err + .9, taps[-1]] if err else []) + \
                [t_go + v for v in (.6, 1.6, 2.8)] + [total - 1]
        cells, m = [], 0
        for i in range(nf):
            tt = i / FPS
            if tt >= marks[m]:
                cells.append(cv2.resize(frame_at(tt), (450, 800), interpolation=cv2.INTER_AREA)); m += 1
                if m == len(marks): break
        while len(cells) % 4: cells.append(np.zeros((800, 450, 3), np.uint8))
        sheet = np.vstack([np.hstack(cells[i:i + 4]) for i in range(0, len(cells), 4)])
        Image.fromarray(sheet).save(out / f"{name}_check.jpg", quality=88)
        return print("saved", out / f"{name}_check.jpg")

    wav, mp4 = out / f".{name}.wav", out / f"{name}.mp4"
    build_audio(wav, nf / FPS, keys, taps, t_err, quiet, t_go, t_go + rv.settled, cfg.get("music", "chill"), folder)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                          "-ar", "48000", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "7M", "-bufsize", "14M", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(mp4)],
                         stdin=subprocess.PIPE)
    for i in range(nf):
        f = frame_at(i / FPS)
        p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close()
    if p.wait(): sys.exit("ffmpeg failed")
    wav.unlink()
    Image.fromarray(f).save(out / f"{name}_cover.jpg", quality=93)
    print("saved", mp4)


if __name__ == "__main__":
    main()
