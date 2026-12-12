#!/usr/bin/env python3
"""Social Catalyst TikTok video generator.

Usage: python3 tools/tiktok.py spec.json [--stills]

Spec (JSON):
{
  "out": "tiktok/2026-12-11-a.mp4",
  "voice": "path/to/voiceover.mp3",
  "scenes": [
    {"type": "hook",  "label": "BUSINESS OWNERS", "lines": ["Your page gets", "visitors..."], "accent": ["but nobody", "buys?"]},
    {"type": "point", "num": "01", "title": ["They can't tell", "what you do"], "body": "Your bio should say who you help and how."},
    {"type": "cta",   "lines": ["Fix these 3", "this week."], "button": "Follow for daily growth tips"}
  ]
}
Every scene also needs "say": the exact paragraph of voiceover spoken over it.
Add "words": "words.json" (ElevenLabs Scribe word timings of the voiceover) for exact
scene cuts; without it, cuts are estimated from the script and snapped to pauses.
Output: 1080x1920, 30 fps, H.264 +
AAC, which meets TikTok's upload spec. Text stays inside TikTok's safe zone (clear of
the top bar, the right-hand buttons and the caption area at the bottom).
"""
import json, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = "/usr/share/fonts/truetype/google-fonts"
CRIMSON = (181, 18, 36)
ACCENT = (255, 77, 99)       # lighter crimson for text on dark (readable)
WHITE = (255, 255, 255)
MIST = (214, 214, 220)
LEFT = 84                     # left margin
TEXT_W = W - LEFT - 170       # keep clear of TikTok's right-hand buttons


def font(weight, size):
    name = {"xb": "Poppins-ExtraBold.ttf", "b": "Poppins-Bold.ttf", "sb": "Poppins-SemiBold.ttf",
            "m": "Poppins-Medium.ttf", "r": "Poppins-Regular.ttf"}[weight]
    p = os.path.join(FONT_DIR, name)
    if not os.path.exists(p):
        p = os.path.join(FONT_DIR, "Poppins-Bold.ttf")
    return ImageFont.truetype(p, size)


def wrap(text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if f.getlength(t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w_
    if cur:
        lines.append(cur)
    return lines


def text_img(text, f, color, pad=8):
    l, t, r, b = f.getbbox(text)
    im = Image.new("RGBA", (int(r - l) + pad * 2, int(b - t) + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=color)
    return im


def fit_lines(lines, weight, size, maxw, minsize=60):
    while size > minsize and any(font(weight, size).getlength(x) > maxw for x in lines):
        size -= 4
    return font(weight, size)


def pill(text, f, bg, fg, padx=30, pady=16, r=None):
    l, t, rr, b = f.getbbox(text)
    tw, th = rr - l, b - t
    w_, h_ = int(tw + padx * 2), int(th + pady * 2)
    im = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w_ - 1, h_ - 1], radius=r if r is not None else h_ // 2, fill=bg)
    d.text((padx - l, pady - t), text, font=f, fill=fg)
    return im


# ---------- background ----------
PAN = 90


def make_background():
    """Background a little larger than the frame, so it can drift slowly."""
    BW, BH = W + PAN, H + PAN
    y, x = np.mgrid[0:BH, 0:BW].astype(np.float32)
    base = np.zeros((BH, BW, 3), np.float32)
    base[:] = (14, 12, 13)
    def glow(cx, cy, rad, col, strength):
        d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / rad
        a = np.clip(1 - d, 0, 1) ** 2 * strength
        return a[..., None] * np.array(col, np.float32)
    base += glow(-100, 200, 1300, (101, 13, 25), 1.0)
    base += glow(W + 150, H - 250, 1200, (181, 18, 36), 0.45)
    base += glow(W * 0.5, H * 0.45, 900, (40, 20, 24), 0.5)
    # fine diagonal speed lines (brand motif), very subtle
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    ov = Image.new("RGBA", (BW, BH), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i, (yy, ln, a) in enumerate([(1500, 520, 26), (1540, 380, 20), (1580, 240, 14)]):
        d.rounded_rectangle([W - 60 - ln, yy, W - 60, yy + 10], radius=5, fill=(181, 18, 36, a))
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    return np.asarray(im).copy()


# ---------- elements ----------
class El:
    """A pre-rendered RGBA image placed at (x, y) that fades/slides in at t0."""
    def __init__(self, img, x, y, t0, dy=46, dur=0.38):
        a = np.asarray(img.convert("RGBA")).astype(np.float32)
        self.rgb, self.a = a[..., :3], a[..., 3:] / 255.0
        self.x, self.y, self.t0, self.dy, self.dur = int(x), int(y), t0, dy, dur
        self.h, self.w = self.a.shape[:2]

    def draw(self, frame, t, fade_out=1.0):
        if t < self.t0:
            return
        p = min(1.0, (t - self.t0) / self.dur)
        e = 1 - (1 - p) ** 3
        alpha = e * fade_out
        if alpha <= 0.01:
            return
        y = self.y + int(round(self.dy * (1 - e)))
        x = self.x
        y0, y1 = max(0, y), min(H, y + self.h)
        x0, x1 = max(0, x), min(W, x + self.w)
        if y0 >= y1 or x0 >= x1:
            return
        sa = self.a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
        src = self.rgb[y0 - y:y1 - y, x0 - x:x1 - x]
        dst = frame[y0:y1, x0:x1].astype(np.float32)
        frame[y0:y1, x0:x1] = (src * sa + dst * (1 - sa)).astype(np.uint8)


def build_scene(sc, start, idx, n):
    """Return list of El for one scene; times are absolute seconds."""
    els, t = [], start + 0.05
    y = 560
    if sc["type"] == "hook":
        if sc.get("label"):
            p = pill(sc["label"].upper(), font("b", 40), CRIMSON + (255,), WHITE, padx=32, pady=16)
            els.append(El(p, LEFT, y, t)); y += p.height + 48; t += 0.1
        f = fit_lines(sc["lines"] + sc.get("accent", []), "xb", 124, TEXT_W)
        for ln in sc["lines"]:
            im = text_img(ln, f, WHITE); els.append(El(im, LEFT - 8, y, t)); y += int(f.size * 1.18); t += 0.12
        y += 10
        for ln in sc.get("accent", []):
            im = text_img(ln, f, ACCENT); els.append(El(im, LEFT - 8, y, t)); y += int(f.size * 1.18); t += 0.12
    elif sc["type"] == "point":
        nf = font("xb", 250)
        im = text_img(sc["num"], nf, CRIMSON); els.append(El(im, LEFT - 14, y - 40, t, dy=70)); y += 270; t += 0.12
        f = fit_lines(sc["title"], "xb", 108, TEXT_W)
        for ln in sc["title"]:
            im = text_img(ln, f, WHITE); els.append(El(im, LEFT - 8, y, t)); y += int(f.size * 1.2); t += 0.12
        y += 24
        bar = Image.new("RGBA", (110, 10), CRIMSON + (255,))
        els.append(El(bar, LEFT, y, t, dy=0)); y += 56; t += 0.1
        bf = font("m", 60)
        for ln in wrap(sc.get("body", ""), bf, TEXT_W):
            im = text_img(ln, bf, MIST); els.append(El(im, LEFT - 8, y, t, dy=30)); y += int(bf.size * 1.42); t += 0.1
    elif sc["type"] == "cta":
        f = fit_lines(sc["lines"], "xb", 120, TEXT_W)
        for i, ln in enumerate(sc["lines"]):
            col = ACCENT if i == len(sc["lines"]) - 1 and sc.get("accent_last", True) else WHITE
            im = text_img(ln, f, col); els.append(El(im, LEFT - 8, y, t)); y += int(f.size * 1.2); t += 0.12
        y += 50
        if sc.get("button"):
            bf = fit_lines([sc["button"]], "b", 52, TEXT_W - 72, minsize=30)
            p = pill(sc["button"], bf, CRIMSON + (255,), WHITE, padx=34, pady=24)
            els.append(El(p, LEFT, y, t + 0.15)); y += p.height + 40
        wf = font("sb", 46)
        im = text_img("socialcatalystagency.com", wf, MIST)
        els.append(El(im, LEFT - 8, y, t + 0.35, dy=20))
    # centre the whole block vertically inside TikTok's safe area (y 470..1430)
    top = min(e.y for e in els); bot = max(e.y + e.h for e in els)
    shift = int((470 + 1430) / 2 - (top + bot) / 2)
    shift = max(470 - top, min(shift, 1430 - bot))
    for e in els:
        e.y += shift
    return els


def progress_img(i, n, p):
    seg, gap = 64, 14
    im = Image.new("RGBA", (n * seg + (n - 1) * gap, 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(n):
        x = k * (seg + gap)
        d.rounded_rectangle([x, 0, x + seg, 9], radius=5, fill=(255, 255, 255, 60))
        fill = 1.0 if k < i else (p if k == i else 0)
        if fill > 0:
            d.rounded_rectangle([x, 0, x + max(10, int(seg * fill)), 9], radius=5, fill=CRIMSON + (255,))
    return im


def voice_cuts(voice, scenes):
    """Scene cut times. Each scene's "say" is the paragraph of script spoken over it: the
    expected cut is placed by the share of script characters before it, then snapped to
    the nearest pause in the audio."""
    n = len(scenes)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                         "-of", "csv=p=0", voice]).decode().strip())
    log = subprocess.run(["ffmpeg", "-i", voice, "-af", "silencedetect=noise=-35dB:d=0.2", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    ss = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    se = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    sil = [(s + e) / 2 for s, e in zip(ss, se) if 0.5 < s and e < dur - 0.3]
    # speech span = from first sound to last sound
    t_a = se[0] if ss and ss[0] < 0.05 and se else 0.0
    t_b = ss[-1] if len(ss) > len(se) else dur
    chars = [max(1, len(sc.get("say", " ".join(sum([v if isinstance(v, list) else [str(v)]
             for k, v in sc.items() if k != "type"], []))))) for sc in scenes]
    tot, acc, cuts, last = sum(chars), 0, [], 0.0
    for k in range(n - 1):
        acc += chars[k]
        exp = t_a + (t_b - t_a) * acc / tot
        cands = [c for c in sil if c > last + 1.0]
        c = min(cands, key=lambda c: abs(c - exp)) if cands else exp
        if abs(c - exp) > 2.5:
            c = exp
        cuts.append(c); last = c
    return [0.0] + cuts, dur


def render(spec_path, stills=False):
    spec = json.load(open(spec_path))
    base = os.path.dirname(os.path.abspath(spec_path))
    voice = os.path.join(base, spec["voice"]) if not os.path.isabs(spec["voice"]) else spec["voice"]
    out = spec["out"] if os.path.isabs(spec["out"]) else os.path.join(base, spec["out"])
    scenes = spec["scenes"]; n = len(scenes)
    starts, vdur = voice_cuts(voice, scenes)
    if spec.get("words"):
        # exact cuts from a word-timed transcript (e.g. ElevenLabs Scribe words.json):
        # each scene starts just before the first word of its "say" paragraph
        wp = spec["words"] if os.path.isabs(spec["words"]) else os.path.join(base, spec["words"])
        wd = json.load(open(wp))
        words = [w for w in (wd["words"] if isinstance(wd, dict) else wd) if w.get("type", "word") == "word"]
        counts = [len(sc["say"].split()) for sc in scenes]
        if sum(counts) == len(words):
            idx, cuts = 0, [0.0]
            for c in counts[:-1]:
                idx += c
                cuts.append(max(0.0, words[idx]["start"] - 0.12))
            starts = cuts
        else:
            print(f"word count mismatch ({sum(counts)} vs {len(words)}); using pause-based cuts")
    lead = 0.25                       # small silence before the voice starts
    starts = [0.0] + [s + lead for s in starts[1:]]
    total = vdur + lead + 1.0
    ends = starts[1:] + [total]
    print("scene starts:", [round(s, 2) for s in starts], "total", round(total, 2))

    bg = make_background()
    logo = Image.open(os.path.join(ROOT, "assets/brand/logo-horizontal-white.png")).convert("RGBA")
    lw = 400; logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    la = np.asarray(logo).astype(np.float32)
    static = bg[:H, :W].copy().astype(np.float32)
    ly, lx = 150, LEFT
    a = la[..., 3:] / 255.0
    static[ly:ly + logo.height, lx:lx + lw] = la[..., :3] * a + static[ly:ly + logo.height, lx:lx + lw] * (1 - a)
    static = static.astype(np.uint8)
    prog_y = ly + logo.height + 40

    # later scenes start their entrance just after the previous one has faded out
    scene_els = [build_scene(sc, s + (0.15 if i else 0), i, n) for i, (sc, s) in enumerate(zip(scenes, starts))]

    logo_rgb, logo_a = la[..., :3], la[..., 3:] / 255.0

    def frame_at(t):
        k = t / max(total, 1)
        ox, oy = int(PAN * k), int(PAN * (1 - k))
        fr = bg[oy:oy + H, ox:ox + W].copy()
        reg = fr[ly:ly + logo.height, lx:lx + lw].astype(np.float32)
        fr[ly:ly + logo.height, lx:lx + lw] = (logo_rgb * logo_a + reg * (1 - logo_a)).astype(np.uint8)
        i = max(k for k in range(n) if starts[k] <= t)
        p = (t - starts[i]) / max(0.01, ends[i] - starts[i])
        pim = np.asarray(progress_img(i, n, min(1, p))).astype(np.float32)
        pa = pim[..., 3:] / 255.0; ph, pw = pim.shape[:2]
        reg = fr[prog_y:prog_y + ph, LEFT:LEFT + pw].astype(np.float32)
        fr[prog_y:prog_y + ph, LEFT:LEFT + pw] = (pim[..., :3] * pa + reg * (1 - pa)).astype(np.uint8)
        # current scene, plus previous scene fading out over 0.2 s
        fo = 0.2
        if i > 0 and t - starts[i] < fo:
            for e in scene_els[i - 1]:
                e.draw(fr, t, fade_out=1 - (t - starts[i]) / fo)
        for e in scene_els[i]:
            e.draw(fr, t)
        return fr

    if stills:
        os.makedirs(os.path.join(base, "stills"), exist_ok=True)
        tag = os.path.splitext(os.path.basename(out))[0]
        for i in range(n):
            t = min(ends[i] - 0.05, starts[i] + 2.6)
            Image.fromarray(frame_at(t)).save(os.path.join(base, "stills", f"{tag}-s{i}.jpg"), quality=88)
        return

    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out[:-4] + ".part.mp4"
    nframes = int(round(total * FPS))
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-itsoffset", str(lead), "-i", voice,
           "-filter_complex", "[1:a]aresample=44100,apad,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-r", str(FPS), "-g", "60", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
           "-movflags", "+faststart", tmp]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(nframes):
        pr.stdin.write(frame_at(k / FPS).tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        sys.exit("ffmpeg failed")
    os.replace(tmp, out)
    print("wrote", out)


if __name__ == "__main__":
    render(sys.argv[1], stills="--stills" in sys.argv)
