"""Social Catalyst photo flyer: full-bleed photo of real people, short hook, logo, CTA. 1080x1350.
Spec: {"photo","out","headline","accent_lines","hsize","sub","cta","text_pos":"top"|"bottom","focus_y"}"""
import sys, json, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1350
F = "/usr/share/fonts/truetype/google-fonts/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "assets/brand/logo-horizontal-white.png")
if not os.path.exists(LOGO):
    sys.exit("ERROR: logo missing at " + LOGO)
CRIMSON = (181, 18, 36); WHITE = (255, 255, 255); PINK = (255, 92, 108)

def font(n, s): return ImageFont.truetype(F + n, s)

def cover(img, focus_y=0.5):
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l = (img.width - W) // 2; t = int((img.height - H) * focus_y)
    return img.crop((l, t, l + W, t + H))

def mask(top_h, bottom_h, top_a=245, bottom_a=240):
    g = Image.new("L", (1, H), 0)
    for y in range(H):
        a = 0
        if y < top_h: a = int(top_a * min(1.0, 1.35 * (1 - y / top_h)))
        if y > H - bottom_h: a = max(a, int(bottom_a * min(1.0, 1.35 * (y - (H - bottom_h)) / bottom_h)))
        g.putpixel((0, y), a)
    return g.resize((W, H))

def wrap(d, text, f, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: out.append(cur); cur = w
    return out + [cur]

def shadow_text(img, xy, text, f, fill):
    sh = Image.new("L", img.size, 0); ImageDraw.Draw(sh).text((xy[0] + 2, xy[1] + 4), text, font=f, fill=170)
    img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(img).text(xy, text, font=f, fill=fill)

def make(spec):
    pos = spec.get("text_pos", "top")
    photo = cover(Image.open(spec["photo"]).convert("RGB"), spec.get("focus_y", 0.5))
    top_h = spec.get("top_h", 640 if pos == "top" else 300)
    bot_h = spec.get("bottom_h", 420 if pos == "top" else 760)
    img = Image.composite(Image.new("RGB", (W, H), (14, 10, 12)), photo, mask(top_h, bot_h))
    d = ImageDraw.Draw(img)
    lg = Image.open(LOGO).convert("RGBA"); lw = 380
    lg = lg.resize((lw, int(lg.height * lw / lg.width)), Image.LANCZOS); img.paste(lg, (64, 64), lg)
    hf = font("Poppins-Bold.ttf", spec.get("hsize", 80)); sf = font("Poppins-Medium.ttf", 40)
    lines = wrap(d, spec["headline"], hf, 950)
    subl = wrap(d, spec["sub"], sf, 900) if spec.get("sub") else []
    if any(d.textlength(l, font=hf) > 952 for l in lines):
        sys.exit("ERROR: a headline word is too wide; lower hsize: " + spec["out"])
    block = len(lines) * int(hf.size * 1.12) + (12 + len(subl) * 54 if subl else 0)
    y = 175 if pos == "top" else H - 270 - block
    for i, line in enumerate(lines):
        col = PINK if i >= len(lines) - spec.get("accent_lines", 0) else WHITE
        shadow_text(img, (64, y), line, hf, col); y += int(hf.size * 1.12)
    if subl:
        y += 12
        for line in subl: shadow_text(img, (64, y), line, sf, (240, 240, 240)); y += 54
    cf = font("Poppins-Bold.ttf", 36); t = spec["cta"]
    tw = d.textlength(t, font=cf); bb = cf.getbbox(t); th = bb[3] - bb[1]
    px, py = 38, 22; bx, by = 64, H - 230
    d.rounded_rectangle((bx, by, bx + tw + 2 * px, by + th + 2 * py), radius=(th + 2 * py) // 2, fill=CRIMSON)
    d.text((bx + px, by + py - bb[1]), t, font=cf, fill=WHITE)
    d.text((64, H - 100), "socialcatalystagency.com", font=font("Poppins-Medium.ttf", 30), fill=(225, 225, 225))
    tg = "Your Growth, Our Catalyst."; itf = font("Poppins-BoldItalic.ttf", 30)
    d.text((W - 64 - d.textlength(tg, font=itf), H - 100), tg, font=itf, fill=PINK)
    img.save(spec["out"], quality=93); print("saved", spec["out"])

if __name__ == "__main__":
    for s in json.load(open(sys.argv[1])): make(s)
