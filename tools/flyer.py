"""Social Catalyst flyer generator. 1080x1350 (4:5), brand palette."""
import sys, os, json
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1350
F = "/usr/share/fonts/truetype/google-fonts/"
def font(n, s): return ImageFont.truetype(F + n, s)
BOLD, MED, REG, IT = "Poppins-Bold.ttf", "Poppins-Medium.ttf", "Poppins-Regular.ttf", "Poppins-BoldItalic.ttf"
CRIMSON = (181, 18, 36); OXBLOOD = (101, 13, 25); WHITE = (255, 255, 255)
MIST = (232, 232, 232); INK = (32, 32, 32); PINK = (255, 92, 108)

def wrap(d, text, f, maxw):
    out = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= maxw: cur = t
            else: out.append(cur); cur = w
        out.append(cur)
    return out

def bg_dark():
    bg = Image.new("RGB", (W, H), (20, 18, 19))
    glow = Image.new("RGB", (W, H), 0); g = ImageDraw.Draw(glow)
    g.ellipse((-350, -300, 800, 700), fill=OXBLOOD); g.ellipse((500, 900, 1500, 1800), fill=(90, 12, 24))
    return Image.blend(bg, glow.filter(ImageFilter.GaussianBlur(200)), 0.6)

LOGO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "brand")

def brand(img, light=False):
    """Official Social Catalyst logo, top-left. Required on every flyer: fails loudly if missing."""
    path = os.path.join(LOGO_DIR, "logo-horizontal-color.png" if light else "logo-horizontal-white.png")
    if not os.path.exists(path):
        sys.exit("ERROR: logo missing at " + path + " - never render a flyer without the logo")
    logo = Image.open(path).convert("RGBA")
    h = 92; logo = logo.resize((round(logo.width * h / logo.height), h), Image.LANCZOS)
    img.paste(logo, (60, 64), logo)

def footer(d, light=False):
    c = (90, 90, 90) if light else (190, 190, 190)
    d.line((70, H - 120, W - 70, H - 120), fill=(220, 220, 220) if light else (70, 60, 62), width=2)
    d.text((70, H - 95), "socialcatalystagency.com", font=font(MED, 30), fill=c)
    t = "Your Growth, Our Catalyst."
    f = font(IT, 30); d.text((W - 70 - d.textlength(t, font=f), H - 95), t, font=f, fill=CRIMSON if light else PINK)

def pill(d, x, y, text, f, fg, bgc, pad=(26, 12)):
    bb = d.textbbox((0, 0), text, font=f); tw, th = d.textlength(text, font=f), bb[3] - bb[1]
    d.rounded_rectangle((x, y, x + tw + 2 * pad[0], y + th + 2 * pad[1]), radius=(th + 2 * pad[1]) // 2, fill=bgc)
    d.text((x + pad[0], y + pad[1] - bb[1]), text, font=f, fill=fg)
    return y + th + 2 * pad[1]

def tips(spec):
    """Dark flyer: label, headline, numbered points, CTA."""
    img = bg_dark(); brand(img); d = ImageDraw.Draw(img)
    y = pill(d, 70, 210, spec["label"], font(BOLD, 28), WHITE, CRIMSON) + 40
    hf = font(BOLD, spec.get("hsize", 86))
    for i, line in enumerate(wrap(d, spec["headline"], hf, 940)):
        d.text((70, y), line, font=hf, fill=PINK if spec.get("accent_last") and i == len(wrap(d, spec["headline"], hf, 940)) - 1 else WHITE); y += int(hf.size * 1.15)
    y += 40
    nf, bf = font(BOLD, 50), font(MED, 46)
    for i, p in enumerate(spec["points"], 1):
        d.rounded_rectangle((70, y, 150, y + 80), 20, fill=CRIMSON)
        n = str(i); d.text((110 - d.textlength(n, font=nf) / 2, y + 6), n, font=nf, fill=WHITE)
        ly = y + 8
        for line in wrap(d, p, bf, 800):
            d.text((185, ly), line, font=bf, fill=MIST); ly += 60
        y = max(y + 80, ly) + 44
    if spec.get("cta"):
        pill(d, 70, max(y + 10, H - 260), spec["cta"], font(BOLD, 34), WHITE, CRIMSON, pad=(34, 18))
    footer(d); return img

def quote(spec):
    """Light flyer: one bold statement with crimson block."""
    img = Image.new("RGB", (W, H), (246, 244, 244)); d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 24, H), fill=CRIMSON); brand(img, light=True)
    y = pill(d, 70, 210, spec["label"], font(BOLD, 28), WHITE, INK) + 60
    hf = font(BOLD, spec.get("hsize", 92))
    lines = wrap(d, spec["headline"], hf, 940)
    for i, line in enumerate(lines):
        d.text((70, y), line, font=hf, fill=CRIMSON if i >= len(lines) - spec.get("accent_lines", 1) else INK); y += int(hf.size * 1.12)
    y += 40
    bf = font(REG, 46)
    for line in wrap(d, spec["body"], bf, 920):
        d.text((70, y), line, font=bf, fill=(70, 70, 70)); y += 64
    if spec.get("cta"):
        pill(d, 70, max(y + 50, H - 270), spec["cta"], font(BOLD, 34), WHITE, CRIMSON, pad=(34, 18))
    footer(d, light=True); return img

if __name__ == "__main__":
    specs = json.load(open(sys.argv[1]))
    for s in specs:
        img = {"tips": tips, "quote": quote}[s["layout"]](s)
        img.save(s["out"], quality=92)
        print("saved", s["out"])
