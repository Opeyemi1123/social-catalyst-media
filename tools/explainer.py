#!/usr/bin/env python3
"""Social Catalyst explainer video generator (problem-solving lessons, 45 s - 2 min).

Usage: python3 tools/explainer.py spec.json [--stills]

Style: one simple illustrated "world" (flat shapes, brand colours on warm off-white) that
changes with every sentence, cut together with short clips of REAL PEOPLE (Pexels), a calm
voiceover, phrase-by-phrase captions, the Social Catalyst logo top-left and an end card.

Spec (JSON):
{
  "out": "explainer.mp4", "voice": "voice.mp3", "words": "words.json",
  "highlights": ["familiarity", "credibility"],          # words drawn in crimson in captions
  "end_card": {"title": "Follow Social Catalyst", "sub": "for more lessons like this"},
  "hook": {"tag": "BUSINESS OWNERS", "lines": ["Why people like", "your posts but", "never call you"],
           "accent_lines": 1, "until": "Not because"},   # big headline on screen from frame 0

  "beats": [                                             # each beat runs until the next one
    {"at": "A stranger", "clip": "clips/pex-13736547.mp4", "clip_start": 1.0, "zoom": 1.08},
    {"at": "Not because", "props": [ {"kind": "phone", "x": 540, "y": 640, ...}, ... ]}
  ]
}
"at" is a phrase from the voiceover (matched in order) or a number of seconds.
Each prop may have its own "at" (phrase or seconds; default = the beat start) and "move":
{"at": phrase, "to": [x, y], "dur": 0.8}. Props pop in with a small bounce unless "pop": false.

Prop kinds: stairs, person, crowd, phone, profile, banner, before_after, stars, call_weight,
chat, megaphone, xmark, check, arrow, text, door_scene (see draw_* functions below).

words.json: [{"text": "A", "start": 0.0, "end": 0.14}, ...] (ElevenLabs Scribe or Whisper).
Output: 1080x1920, 30 fps, H.264 + AAC, -14 LUFS.
"""
import json, math, os, re, subprocess, sys
import numpy as np
import cairo

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_DARK = os.path.join(ROOT, "assets/brand/logo-horizontal-color.png")
LOGO_LIGHT = os.path.join(ROOT, "assets/brand/logo-horizontal-white.png")


def hexc(h, a=1.0):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


BG = hexc("F6F2EE")
INK = hexc("202020")
CRIMSON = hexc("B51224")
OXBLOOD = hexc("650D19")
PINK = hexc("FF5C6C")
MIST = hexc("E6E1DC")
GREY = hexc("9C9FA8")
SOFT = hexc("F3D3D7")
GOLD = hexc("E9A93A")
WHITE = hexc("FFFFFF")
FONT = "Poppins"


# ---------------------------------------------------------------- easing / timing
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease_out_back(p):
    p = clamp(p)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2


def ease_io(p):
    p = clamp(p)
    return p * p * (3 - 2 * p)


def norm(s):
    return re.sub(r"[^a-z0-9']", "", s.lower().replace("’", "'"))


class Timeline:
    def __init__(self, words):
        self.words = words
        self.toks = [norm(w["text"]) for w in words]

    def find(self, phrase, after=0.0):
        if isinstance(phrase, (int, float)):
            return float(phrase)
        want = [norm(x) for x in phrase.split() if norm(x)]
        for i in range(len(self.toks) - len(want) + 1):
            if self.words[i]["start"] < after - 0.05:
                continue
            if self.toks[i:i + len(want)] == want:
                return self.words[i]["start"]
        sys.exit(f"ERROR: phrase not found in voiceover after {after:.2f}s: {phrase!r}")


# ---------------------------------------------------------------- drawing helpers
def rrect(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    c.close_path()


def fill(c, col):
    c.set_source_rgba(*col)
    c.fill()


def stroke(c, col, w):
    c.set_source_rgba(*col)
    c.set_line_width(w)
    c.stroke()


def text(c, s, x, y, size, col=INK, bold=True, align="center", italic=False):
    c.select_font_face(FONT, cairo.FONT_SLANT_ITALIC if italic else cairo.FONT_SLANT_NORMAL,
                       cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)
    ext = c.text_extents(s)
    if align == "center":
        x -= ext.x_advance / 2
    elif align == "right":
        x -= ext.x_advance
    c.move_to(x, y)
    c.set_source_rgba(*col)
    c.show_text(s)
    return ext.x_advance


def text_w(c, s, size, bold=True):
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)
    return c.text_extents(s).x_advance


def person(c, x, y, s=1.0, col=INK, t=0.0, walking=False, face=False, alpha=1.0):
    """Feet at (x, y). Simple pill person like the reference's crowd figures."""
    bob = abs(math.sin(t * 9)) * 6 * s if walking else 0
    col = (col[0], col[1], col[2], col[3] * alpha)
    c.save()
    c.translate(x, y - bob)
    # legs
    if walking:
        sw = math.sin(t * 9) * 10 * s
        for dx in (-sw, sw):
            c.move_to(0, -42 * s)
            c.line_to(dx, 0)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            stroke(c, col, 13 * s)
    else:
        for dx in (-9 * s, 9 * s):
            c.move_to(dx, -42 * s)
            c.line_to(dx, 0)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            stroke(c, col, 13 * s)
    rrect(c, -22 * s, -112 * s, 44 * s, 76 * s, 20 * s)
    fill(c, col)
    c.arc(0, -136 * s, 22 * s, 0, 2 * math.pi)
    fill(c, col)
    if face:
        c.arc(-7 * s, -139 * s, 2.6 * s, 0, 2 * math.pi)
        c.arc(7 * s, -139 * s, 2.6 * s, 0, 2 * math.pi)
        fill(c, WHITE)
        c.arc(0, -133 * s, 8 * s, 0.2, math.pi - 0.2)
        stroke(c, WHITE, 2.6 * s)
    c.restore()


def bubble(c, x, y, s, label, col=CRIMSON, size=46):
    """Small thought bubble with a symbol (e.g. '?') above a point."""
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.arc(0, 0, 38, 0, 2 * math.pi)
    fill(c, WHITE)
    c.arc(0, 0, 38, 0, 2 * math.pi)
    stroke(c, col, 5)
    text(c, label, 0, size * 0.36, size, col)
    c.restore()


def star(c, cx, cy, r, col):
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        (c.line_to if i else c.move_to)(cx + rr * math.cos(a), cy + rr * math.sin(a))
    c.close_path()
    fill(c, col)


def camera_icon(c, x, y, s, col):
    rrect(c, x - 30 * s, y - 20 * s, 60 * s, 42 * s, 8 * s)
    fill(c, col)
    rrect(c, x - 12 * s, y - 28 * s, 24 * s, 10 * s, 3 * s)
    fill(c, col)
    c.arc(x, y + 1 * s, 12 * s, 0, 2 * math.pi)
    fill(c, WHITE)
    c.arc(x, y + 1 * s, 7 * s, 0, 2 * math.pi)
    fill(c, col)


def house_icon(c, x, y, s, col):
    c.move_to(x - 60 * s, y)
    c.line_to(x, y - 50 * s)
    c.line_to(x + 60 * s, y)
    c.close_path()
    fill(c, col)
    c.rectangle(x - 44 * s, y, 88 * s, 60 * s)
    fill(c, col)
    c.rectangle(x - 12 * s, y + 24 * s, 24 * s, 36 * s)
    fill(c, WHITE)


# ---------------------------------------------------------------- props
STEP_W, RISE, GROUND, X0 = 230, 170, 1180, 120


def stair_pos(k, frac=0.5):
    """Top surface point of step k (0..2); k=3 is the landing by the door."""
    if k >= 3:
        return (X0 + 3 * STEP_W + 40 * frac, GROUND - 3 * RISE)
    return (X0 + k * STEP_W + STEP_W * frac, GROUND - (k + 1) * RISE)


def draw_stairs(c, p, t, a):
    labels = p.get("labels", ["", "", ""])
    lit = p.get("lit", [])          # list of [step_index, at_time]
    # ground line
    c.move_to(40, GROUND)
    c.line_to(W - 40, GROUND)
    stroke(c, INK, 6)
    for k in range(3):
        x = X0 + k * STEP_W
        top = GROUND - (k + 1) * RISE
        on = 0.0
        for idx, at in lit:
            if idx == k:
                on = max(on, ease_io((t - at) / 0.35))
        col = tuple(MIST[i] * (1 - on) + SOFT[i] * on for i in range(3)) + (1,)
        c.rectangle(x, top, (X0 + 3 * STEP_W + 160) - x, GROUND - top)
        fill(c, col)
    # outline
    c.move_to(X0, GROUND)
    for k in range(3):
        c.line_to(X0 + k * STEP_W, GROUND - (k + 1) * RISE)
        c.line_to(X0 + (k + 1) * STEP_W, GROUND - (k + 1) * RISE)
    c.line_to(X0 + 3 * STEP_W + 160, GROUND - 3 * RISE)
    c.line_to(X0 + 3 * STEP_W + 160, GROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    stroke(c, INK, 6)
    for k in range(3):
        if labels[k]:
            on = any(idx == k and t >= at for idx, at in lit)
            x = X0 + k * STEP_W + STEP_W / 2
            y = GROUND - (k + 1) * RISE + 62
            for j, line in enumerate(labels[k].split("\n")):
                text(c, line, x, y + j * 36, 31, OXBLOOD if on else GREY)
    if p.get("door", True):
        dx, dy = X0 + 3 * STEP_W + 40, GROUND - 3 * RISE
        open_p = ease_io((t - p["door_open"]) / 0.6) if "door_open" in p else 0.0
        rrect(c, dx, dy - 210, 110, 210, 10)
        fill(c, OXBLOOD)
        if open_p > 0:
            c.rectangle(dx + 8, dy - 200, 94, 200)
            fill(c, hexc("FFE9B8"))
            c.move_to(dx + 8, dy - 200)
            c.line_to(dx + 8 + 94 * (1 - open_p), dy - 186)
            c.line_to(dx + 8 + 94 * (1 - open_p), dy - 10)
            c.line_to(dx + 8, dy)
            c.close_path()
            fill(c, CRIMSON)
        else:
            c.rectangle(dx + 8, dy - 200, 94, 200)
            fill(c, CRIMSON)
            c.arc(dx + 86, dy - 100, 6, 0, 2 * math.pi)
            fill(c, GOLD)


def draw_person(c, p, t, a):
    person(c, p["x"], p["y"], p.get("s", 1.0), hexc(p.get("col", "202020")), t,
           p.get("_walking", False), p.get("face", False))
    if p.get("think") and t >= p.get("_think_at", 0):
        k = ease_out_back((t - p.get("_think_at", 0)) / 0.4)
        bubble(c, p["x"] + 40 * p.get("s", 1), p["y"] - 205 * p.get("s", 1), k, p["think"])


def draw_crowd(c, p, t, a):
    n, cols = p.get("n", 12), p.get("cols", 6)
    for i in range(n):
        r, q = divmod(i, cols)
        person(c, p["x"] + q * 58 - (cols - 1) * 29, p["y"] + r * 40, 0.42, GREY, t)


def draw_phone(c, p, t, a):
    x, y, s = p["x"], p["y"], p.get("s", 1.0)
    w, h = 400 * s, 760 * s
    c.save()
    rrect(c, x - w / 2, y - h / 2, w, h, 56 * s)
    fill(c, INK)
    rrect(c, x - w / 2 + 16 * s, y - h / 2 + 16 * s, w - 32 * s, h - 32 * s, 42 * s)
    fill(c, WHITE)
    screen = p.get("screen", "post")
    top = y - h / 2 + 70 * s
    if screen == "post":
        # header: avatar + name
        av = p.get("avatar", "logo")
        flip = ease_io((t - p["flip_at"]) / 0.4) if "flip_at" in p else 0
        c.arc(x - w / 2 + 70 * s, top + 20 * s, 30 * s, 0, 2 * math.pi)
        fill(c, MIST if flip < 0.5 else SOFT)
        if flip < 0.5:
            text(c, "LOGO", x - w / 2 + 70 * s, top + 27 * s, 15 * s, GREY)
        else:
            person(c, x - w / 2 + 70 * s, top + 58 * s, 0.32 * s, CRIMSON, face=True)
        rrect(c, x - w / 2 + 116 * s, top + 8 * s, 170 * s, 22 * s, 11 * s)
        fill(c, MIST)
        # picture
        rrect(c, x - w / 2 + 36 * s, top + 70 * s, w - 72 * s, 330 * s, 18 * s)
        fill(c, SOFT)
        house_icon(c, x, top + 230 * s, 1.2 * s, CRIMSON)
        # like row
        liked = "like_at" in p and t >= p["like_at"]
        hk = ease_out_back((t - p.get("like_at", 0)) / 0.35) if liked else 1.0
        hx, hy = x - w / 2 + 70 * s, top + 450 * s
        c.save()
        c.translate(hx, hy)
        c.scale(hk, hk)
        c.move_to(0, 14 * s)
        c.curve_to(-40 * s, -14 * s, -16 * s, -40 * s, 0, -18 * s)
        c.curve_to(16 * s, -40 * s, 40 * s, -14 * s, 0, 14 * s)
        if liked:
            fill(c, CRIMSON)
        else:
            stroke(c, INK, 4 * s)
        c.restore()
        for j in range(3):
            rrect(c, x - w / 2 + 36 * s, top + (500 + j * 40) * s, (w - 72 * s) * (1 - 0.25 * j), 20 * s, 10 * s)
            fill(c, MIST)
    elif screen == "call":
        text(c, p.get("name", "Your business"), x, top + 90 * s, 34 * s, INK)
        c.arc(x, top + 250 * s, 80 * s, 0, 2 * math.pi)
        fill(c, SOFT)
        house_icon(c, x, top + 250 * s, 0.9 * s, CRIMSON)
        rrect(c, x - 130 * s, top + 470 * s, 260 * s, 90 * s, 45 * s)
        fill(c, hexc("2BB673"))
        text(c, "CALL", x, top + 530 * s, 38 * s, WHITE)
    c.restore()


def draw_profile(c, p, t, a):
    """Business card: logo avatar that turns into a real face."""
    x, y = p["x"], p["y"]
    flip = ease_io((t - p["flip_at"]) / 0.45) if "flip_at" in p else 0
    rrect(c, x - 330, y - 300, 660, 600, 40)
    fill(c, WHITE)
    rrect(c, x - 330, y - 300, 660, 600, 40)
    stroke(c, MIST, 4)
    sx = abs(math.cos(flip * math.pi))
    c.save()
    c.translate(x, y - 90)
    c.scale(max(sx, 0.02), 1)
    c.arc(0, 0, 130, 0, 2 * math.pi)
    fill(c, MIST if flip < 0.5 else SOFT)
    if flip < 0.5:
        text(c, "LOGO", 0, 18, 54, GREY)
    else:
        person(c, 0, 128, 1.1, CRIMSON, face=True)
    c.restore()
    label = p.get("label_before", "A logo") if flip < 0.5 else p.get("label_after", "A person")
    text(c, label, x, y + 140, 52, INK)
    for j in range(2):
        rrect(c, x - 200 + j * 40, y + 185 + j * 44, 400 - j * 80, 22, 11)
        fill(c, MIST)


def draw_banner(c, p, t, a):
    s = p["text"]
    size = p.get("size", 66)
    w = text_w(c, s, size) + 90
    x, y = p["x"], p["y"]
    rrect(c, x - w / 2, y - size * 0.95, w, size * 1.55, size * 0.4)
    fill(c, hexc(p.get("bg", "B51224")))
    text(c, s, x, y + size * 0.18, size, hexc(p.get("fg", "FFFFFF")))
    if p.get("kicker"):
        text(c, p["kicker"], x, y - size * 1.25, 34, OXBLOOD, bold=False)


def draw_text(c, p, t, a):
    for j, line in enumerate(p["text"].split("\n")):
        text(c, line, p["x"], p["y"] + j * p.get("size", 60) * 1.2, p.get("size", 60),
             hexc(p.get("col", "202020")), bold=p.get("bold", True))


def draw_before_after(c, p, t, a):
    x, y = p["x"], p["y"]
    for j, (lab, col) in enumerate((("BEFORE", GREY), ("AFTER", CRIMSON))):
        bx = x - 330 + j * 340
        rrect(c, bx, y - 200, 320, 400, 28)
        fill(c, WHITE)
        rrect(c, bx + 24, y - 176, 272, 260, 18)
        fill(c, MIST if j == 0 else SOFT)
        if j == 0:   # messy
            for k in range(5):
                c.move_to(bx + 60 + k * 40, y - 140 + (k % 2) * 60)
                c.line_to(bx + 90 + k * 30, y + 40 - (k % 3) * 40)
                stroke(c, GREY, 7)
        else:
            house_icon(c, bx + 160, y - 50, 1.3, CRIMSON)
        text(c, lab, bx + 160, y + 160, 40, col)


def draw_stars(c, p, t, a):
    x, y = p["x"], p["y"]
    rrect(c, x - 330, y - 130, 660, 260, 36)
    fill(c, WHITE)
    for i in range(5):
        k = ease_out_back((t - p.get("_t0", 0) - 0.08 * i) / 0.35)
        if k > 0:
            star(c, x - 220 + i * 110, y - 25, 44 * k, GOLD)
    for j in range(2):
        rrect(c, x - 240, y + 40 + j * 38, 480 - j * 140, 20, 10)
        fill(c, MIST)


def draw_call_weight(c, p, t, a):
    x, y = p["x"], p["y"]
    drop = p.get("drop_at", 1e9)
    k = clamp((t - drop) / 0.45)
    yy = -400 + (y - 330 + 400) * (k * k) if t >= drop else None
    if yy is not None:
        if k >= 1:
            sq = 1 + 0.12 * math.exp(-(t - drop - 0.45) * 8) * math.sin((t - drop - 0.45) * 30)
        else:
            sq = 1
        c.save()
        c.translate(x, yy)
        c.scale(sq, 1 / sq)
        c.move_to(-170, 0)
        c.line_to(170, 0)
        c.line_to(130, -200)
        c.line_to(-130, -200)
        c.close_path()
        fill(c, INK)
        c.arc(0, -220, 34, math.pi, 0)
        stroke(c, INK, 14)
        text(c, p.get("label", "COMMITMENT"), 0, -82, 40, WHITE)
        c.restore()


def draw_chat(c, p, t, a):
    x, y = p["x"], p["y"]
    msgs = p["msgs"]   # [{"from": "biz"|"you", "text": "...", "_t0": time, "photo": bool}]
    rrect(c, x - 360, y - 420, 720, 840, 50)
    fill(c, WHITE)
    rrect(c, x - 360, y - 420, 720, 110, 50)
    fill(c, MIST)
    text(c, p.get("title", "Messages"), x, y - 350, 36, INK)
    yy = y - 260
    for m in msgs:
        if t < m["_t0"]:
            continue
        k = ease_out_back((t - m["_t0"]) / 0.4)
        lines = m.get("text", "").split("\n") if m.get("text") else []
        bh = 40 + 52 * len(lines) + (200 if m.get("photo") else 0)
        bw = 560
        bx = x - 320 if m["from"] == "biz" else x + 320 - bw
        c.save()
        c.translate(bx + bw / 2, yy + bh / 2)
        c.scale(k, k)
        rrect(c, -bw / 2, -bh / 2, bw, bh, 34)
        fill(c, CRIMSON if m["from"] == "biz" else MIST)
        ty = -bh / 2 + 62
        if m.get("photo"):
            rrect(c, -bw / 2 + 24, -bh / 2 + 22, bw - 48, 180, 18)
            fill(c, SOFT)
            camera_icon(c, 0, -bh / 2 + 112, 1.4, CRIMSON)
            ty += 200
        for ln in lines:
            text(c, ln, -bw / 2 + 34, ty, 36, WHITE if m["from"] == "biz" else INK, align="left")
            ty += 52
        c.restore()
        yy += bh + 30


def draw_megaphone(c, p, t, a):
    x, y, s = p["x"], p["y"], p.get("s", 1.0)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.move_to(-60, -30)
    c.line_to(60, -80)
    c.line_to(60, 80)
    c.line_to(-60, 30)
    c.close_path()
    fill(c, CRIMSON)
    rrect(c, -100, -34, 46, 68, 12)
    fill(c, OXBLOOD)
    text(c, "AD", 6, 14, 40, WHITE)
    for j in range(3):
        c.arc(80, 0, 40 + j * 30, -0.6, 0.6)
        stroke(c, CRIMSON, 7)
    c.restore()


def draw_xmark(c, p, t, a):
    x, y, r = p["x"], p["y"], p.get("r", 90)
    c.arc(x, y, r, 0, 2 * math.pi)
    fill(c, CRIMSON)
    for sgn in (1, -1):
        c.move_to(x - r * 0.42, y - sgn * r * 0.42)
        c.line_to(x + r * 0.42, y + sgn * r * 0.42)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        stroke(c, WHITE, r * 0.2)


def draw_check(c, p, t, a):
    x, y, r = p["x"], p["y"], p.get("r", 90)
    c.arc(x, y, r, 0, 2 * math.pi)
    fill(c, hexc("2BB673"))
    c.move_to(x - r * 0.45, y)
    c.line_to(x - r * 0.1, y + r * 0.35)
    c.line_to(x + r * 0.5, y - r * 0.35)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    stroke(c, WHITE, r * 0.2)


def draw_arrow(c, p, t, a):
    (x1, y1), (x2, y2) = p["from"], p["to"]
    k = ease_io((t - p.get("_t0", 0)) / 0.5)
    xe, ye = x1 + (x2 - x1) * k, y1 + (y2 - y1) * k
    c.move_to(x1, y1)
    c.line_to(xe, ye)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    stroke(c, hexc(p.get("col", "B51224")), 10)
    ang = math.atan2(ye - y1, xe - x1)
    for d in (2.5, -2.5):
        c.move_to(xe, ye)
        c.line_to(xe + 34 * math.cos(ang + d), ye + 34 * math.sin(ang + d))
        stroke(c, hexc(p.get("col", "B51224")), 10)


DRAW = {"stairs": draw_stairs, "person": draw_person, "crowd": draw_crowd, "phone": draw_phone,
        "profile": draw_profile, "banner": draw_banner, "text": draw_text,
        "before_after": draw_before_after, "stars": draw_stars, "call_weight": draw_call_weight,
        "chat": draw_chat, "megaphone": draw_megaphone, "xmark": draw_xmark, "check": draw_check,
        "arrow": draw_arrow}


# ---------------------------------------------------------------- captions / logo
def caption_chunks(words, maxw=7):
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        end = w["text"].rstrip()[-1:] in ".?!,:;"
        if end or len(cur) >= maxw:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def draw_hook(c, hook, t, on_photo):
    """Opening headline, fully visible on frame 0 (TikTok's first frame decides the swipe)."""
    lines = hook["lines"]
    acc = hook.get("accent_lines", 1)
    size = hook.get("size", 96)
    lh = size * 1.12
    y0 = hook.get("y", 520) - (len(lines) - 1) * lh / 2
    if hook.get("tag"):
        tw = text_w(c, hook["tag"], 34) + 56
        rrect(c, W / 2 - tw / 2, y0 - size - 70, tw, 58, 29)
        fill(c, CRIMSON)
        text(c, hook["tag"], W / 2, y0 - size - 30, 34, WHITE)
    for i, ln in enumerate(lines):
        col = (PINK if on_photo else CRIMSON) if i >= len(lines) - acc else (WHITE if on_photo else INK)
        y = y0 + i * lh
        x = W / 2 - text_w(c, ln, size) / 2
        if on_photo:
            c.save()
            c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            c.set_font_size(size)
            c.move_to(x, y)
            c.text_path(ln)
            c.set_source_rgba(0, 0, 0, 0.7)
            c.set_line_width(16)
            c.set_line_join(cairo.LINE_JOIN_ROUND)
            c.stroke()
            c.restore()
        text(c, ln, x, y, size, col, align="left")


def draw_caption(c, chunk, highlights, on_photo):
    words = [w["text"] for w in chunk]
    hl = set()
    toks = [norm(x) for x in words]
    for h in highlights:
        ht = [norm(x) for x in h.split()]
        for i in range(len(toks) - len(ht) + 1):
            if toks[i:i + len(ht)] == ht:
                hl.update(range(i, i + len(ht)))
    size, maxw = 62, 880
    lines, cur, curw = [], [], 0
    space = text_w(c, " ", size)
    for i, wd in enumerate(words):
        ww = text_w(c, wd, size)
        if cur and curw + space + ww > maxw:
            lines.append(cur)
            cur, curw = [], 0
        cur.append(i)
        curw += (space if len(cur) > 1 else 0) + ww
    lines.append(cur)
    y0 = 1390 - (len(lines) - 1) * 40
    for li, line in enumerate(lines):
        lw = sum(text_w(c, words[i], size) for i in line) + space * (len(line) - 1)
        x = (W - lw) / 2
        y = y0 + li * 80
        for i in line:
            col = (PINK if on_photo else CRIMSON) if i in hl else (WHITE if on_photo else INK)
            if on_photo:
                c.save()
                c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                c.set_font_size(size)
                c.move_to(x + 2, y + 4)
                c.text_path(words[i])
                c.set_source_rgba(0, 0, 0, 0.55)
                c.set_line_width(10)
                c.set_line_join(cairo.LINE_JOIN_ROUND)
                c.stroke()
                c.restore()
            x += text(c, words[i], x, y, size, col, align="left") + space


_logo_cache = {}


def logo(c, light):
    path = LOGO_LIGHT if light else LOGO_DARK
    if path not in _logo_cache:
        if not os.path.exists(path):
            sys.exit("ERROR: logo missing at " + path)
        img = cairo.ImageSurface.create_from_png(path)
        _logo_cache[path] = img
    img = _logo_cache[path]
    s = 330 / img.get_width()
    c.save()
    c.translate(60, 80)
    c.scale(s, s)
    c.set_source_surface(img, 0, 0)
    c.paint()
    c.restore()


# ---------------------------------------------------------------- clips
class ClipReader:
    def __init__(self, path, start, dur, zoom):
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
              f"format=rgb24")
        self.proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-ss", str(start), "-i", path, "-t", str(dur + 0.5), "-an",
             "-vf", vf, "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        self.last = None
        self.zoom = zoom
        self.n = 0
        self.total = max(1, int(dur * FPS))

    def next(self):
        buf = self.proc.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            self.last = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        self.n += 1
        return self.last

    def close(self):
        self.proc.kill()


# ---------------------------------------------------------------- main render
def build(spec_path, stills=False):
    spec = json.load(open(spec_path))
    base = os.path.dirname(os.path.abspath(spec_path))
    P = lambda f: f if os.path.isabs(f) else os.path.join(base, f)
    words = json.load(open(P(spec["words"])))
    tl = Timeline(words)
    voice_d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "csv=p=0", P(spec["voice"])], capture_output=True,
                                   text=True).stdout)
    end_len = 2.6 if spec.get("end_card") else 0.4
    total = voice_d + end_len
    beats, prev = [], 0.0
    for b in spec["beats"]:
        st = tl.find(b["at"], prev) if prev or b["at"] != 0 else 0.0
        if not beats:
            st = 0.0
        b = dict(b, _t0=st)
        beats.append(b)
        prev = st
    for i, b in enumerate(beats):
        b["_t1"] = beats[i + 1]["_t0"] if i + 1 < len(beats) else voice_d + 0.15
        for p in b.get("props", []):
            p["_t0"] = tl.find(p["at"], b["_t0"]) if "at" in p else b["_t0"]
            for key in ("flip_at", "like_at", "drop_at", "door_open", "_think_at"):
                if isinstance(p.get(key), str):
                    p[key] = tl.find(p[key], b["_t0"])
            if "think_at" in p:
                p["_think_at"] = tl.find(p["think_at"], b["_t0"])
            if "lit" in p:
                p["lit"] = [[k, tl.find(at, 0) if isinstance(at, str) else (b["_t0"] if at is None else at)]
                            for k, at in p["lit"]]
            for m in p.get("msgs", []):
                m["_t0"] = tl.find(m["at"], b["_t0"])
            for mv in p.get("moves", []):
                mv["_t0"] = tl.find(mv["at"], b["_t0"]) if "at" in mv else b["_t0"]
    chunks = caption_chunks(words)
    cap_times = [(ch[0]["start"] - 0.05, (chunks[i + 1][0]["start"] - 0.05) if i + 1 < len(chunks) else voice_d + 0.2, ch)
                 for i, ch in enumerate(chunks)]
    highlights = spec.get("highlights", [])
    hook = spec.get("hook")      # {"lines": [...], "accent_lines": 1, "until": phrase|seconds, "tag": "BUSINESS OWNERS"}
    hook_until = 0.0
    if hook:
        hook_until = tl.find(hook["until"], 0) if "until" in hook else 2.6

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    c = cairo.Context(surf)
    buf = np.ndarray(shape=(H, W, 4), dtype=np.uint8, buffer=surf.get_data())

    out = P(spec["out"])
    if stills:
        sd = os.path.join(base, "stills")
        os.makedirs(sd, exist_ok=True)
        times = []
        for b in beats:
            times.append((b["_t0"] + b["_t1"]) / 2)
            times.append(b["_t1"] - 0.1)
        times.append(total - 0.5)
    else:
        silent = out + ".silent.mp4"
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
                                "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                                "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", silent],
                               stdin=subprocess.PIPE)
        times = [i / FPS for i in range(int(total * FPS))]

    reader, reader_beat = None, None
    for fi, t in enumerate(times):
        b = next((x for x in beats if x["_t0"] <= t < x["_t1"]), None)
        on_photo = False
        if t >= voice_d + 0.15 and spec.get("end_card"):
            c.set_source_rgba(*OXBLOOD)
            c.paint()
            k = ease_out_back((t - voice_d - 0.15) / 0.5)
            img = cairo.ImageSurface.create_from_png(LOGO_LIGHT)
            s = 640 / img.get_width() * k
            c.save()
            c.translate(W / 2 - img.get_width() * s / 2, 700 - img.get_height() * s / 2)
            c.scale(max(s, 0.01), max(s, 0.01))
            c.set_source_surface(img, 0, 0)
            c.paint()
            c.restore()
            ec = spec["end_card"]
            text(c, ec.get("title", ""), W / 2, 960, 64, WHITE)
            text(c, ec.get("sub", ""), W / 2, 1040, 42, hexc("F3D3D7"), bold=False)
            if ec.get("button"):
                bw = text_w(c, ec["button"], 40) + 100
                rrect(c, W / 2 - bw / 2, 1120, bw, 90, 45)
                fill(c, CRIMSON)
                text(c, ec["button"], W / 2, 1180, 40, WHITE)
        elif b and "clip" in b:
            on_photo = True
            if stills:
                rd = ClipReader(P(b["clip"]), b.get("clip_start", 0) + (t - b["_t0"]), 0.1, 1)
                frame = rd.next()
                rd.close()
            else:
                if reader_beat is not b:
                    if reader:
                        reader.close()
                    reader = ClipReader(P(b["clip"]), b.get("clip_start", 0), b["_t1"] - b["_t0"], 1)
                    reader_beat = b
                frame = reader.next()
            z = 1 + (b.get("zoom", 1.06) - 1) * clamp((t - b["_t0"]) / max(0.1, b["_t1"] - b["_t0"]))
            fs = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
            fb = np.ndarray(shape=(H, W, 4), dtype=np.uint8, buffer=fs.get_data())
            fb[:, :, 0] = frame[:, :, 2]
            fb[:, :, 1] = frame[:, :, 1]
            fb[:, :, 2] = frame[:, :, 0]
            fb[:, :, 3] = 255
            fs.mark_dirty()
            c.save()
            c.translate(W / 2, H / 2)
            c.scale(z, z)
            c.translate(-W / 2, -H / 2)
            c.set_source_surface(fs, 0, 0)
            c.paint()
            c.restore()
            # darken top (logo) and caption band
            for (y0, y1, a0, a1) in ((0, 320, 0.55, 0.0), (1150, 1650, 0.0, 0.62), (1650, H, 0.62, 0.3)):
                g = cairo.LinearGradient(0, y0, 0, y1)
                g.add_color_stop_rgba(0, 0, 0, 0, a0)
                g.add_color_stop_rgba(1, 0, 0, 0, a1)
                c.rectangle(0, y0, W, y1 - y0)
                c.set_source(g)
                c.fill()
        else:
            c.set_source_rgba(*BG)
            c.paint()
            if b:
                # slow push-in on every illustration scene (bigger on a phone, feels alive)
                cam = b.get("cam", {"zoom": [1.12, 1.19], "center": [540, 720]})
                c.save()
                if cam:
                    pz = ease_io((t - b["_t0"]) / max(0.1, b["_t1"] - b["_t0"]))
                    z = cam["zoom"][0] + (cam["zoom"][1] - cam["zoom"][0]) * pz
                    cx, cy = cam.get("center", [W / 2, 800])
                    c.translate(cx, cy)
                    c.scale(z, z)
                    c.translate(-cx, -cy)
                for p in b.get("props", []):
                    if t < p["_t0"]:
                        continue
                    q = dict(p)
                    # moves
                    for mv in p.get("moves", []):
                        if t >= mv["_t0"]:
                            k = ease_io((t - mv["_t0"]) / mv.get("dur", 0.8))
                            q["x"] = q["x"] + (mv["to"][0] - q["x"]) * k
                            q["y"] = q["y"] + (mv["to"][1] - q["y"]) * k
                            if 0 < k < 1:
                                q["_walking"] = True
                            if mv.get("arc") and 0 < k < 1:
                                q["y"] -= mv["arc"] * math.sin(math.pi * k)
                    if p.get("pop", True) and p["kind"] not in ("stairs",):
                        k = ease_out_back((t - p["_t0"]) / 0.4)
                        if k < 0.999:
                            ax, ay = q.get("x", W / 2), q.get("y", 800)
                            c.save()
                            c.translate(ax, ay)
                            c.scale(max(k, 0.01), max(k, 0.01))
                            c.translate(-ax, -ay)
                            DRAW[p["kind"]](c, q, t, 1)
                            c.restore()
                            continue
                    DRAW[p["kind"]](c, q, t, 1)
                c.restore()
        # opening hook: big on-screen headline from the very first frame (stops the scroll)
        hook_on = hook is not None and t < hook_until
        if hook_on:
            draw_hook(c, hook, t, on_photo)
        # captions
        if t < voice_d + 0.15:
            for (a0, a1, ch) in ([] if hook_on else cap_times):
                if a0 <= t < a1:
                    draw_caption(c, ch, highlights, on_photo)
                    break
            logo(c, on_photo)
        surf.flush()
        if stills:
            sp = os.path.join(sd, f"still-{fi:02d}-{t:05.2f}.png")
            surf.write_to_png(sp)
        else:
            enc.stdin.write(buf.tobytes())
    if reader:
        reader.close()
    if stills:
        print("stills in", sd)
        return
    enc.stdin.close()
    enc.wait()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", P(spec["voice"]),
                    "-filter_complex", f"[1:a]apad=pad_dur={end_len},loudnorm=I=-14:TP=-1.5:LRA=11[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "44100", "-shortest", "-movflags", "+faststart", out], check=True)
    os.remove(silent)
    print("saved", out)


if __name__ == "__main__":
    build(sys.argv[1], "--stills" in sys.argv)
