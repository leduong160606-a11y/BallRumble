"""Vẽ logo Ball Rumble: mỗi chữ của BALL là một viên bi."""
import math, os, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from draw import Art, rgb, dark, light, sticker
ART = os.path.join(os.path.dirname(HERE), "assets", "art"); F = os.path.join(os.path.dirname(HERE), "assets", "fonts") + os.sep
W, H = 1600, 1000; INK = "#2D1652"
def c255(h): return tuple(int(v * 255) for v in rgb(h))
def grow(m, r):
    """nở mặt nạ ra r điểm ảnh, mép mịn"""
    import cv2
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return Image.fromarray(cv2.GaussianBlur(cv2.dilate(np.array(m), k), (0, 0), 1.2))
def word(txt, font, size, places, shear=0.0):
    """places: [(x, y, góc, cỡ)] tâm từng chữ -> mặt nạ"""
    m = Image.new("L", (W, H)); fo = ImageFont.truetype(F + font, size)
    for ch, (x, y, a, k) in zip(txt, places):
        t = Image.new("L", (size * 2, size * 2)); ImageDraw.Draw(t).text((size, size), ch, font=fo, fill=255, anchor="mm")
        n = int(size * 2 * k); t = t.resize((n, n), Image.LANCZOS)
        if shear: t = t.transform(t.size, Image.AFFINE, (1, shear, -shear * n / 2, 0, 1, 0), Image.BICUBIC)
        t = t.rotate(a, Image.BICUBIC)
        full = Image.new("L", (W, H)); full.paste(t, (int(x - n / 2), int(y - n / 2)))
        m = Image.fromarray(np.maximum(np.array(m), np.array(full)))
    return m
def adv(txt, font, size, gap=0):
    fo = ImageFont.truetype(F + font, size); ws = [fo.getlength(c) + gap for c in txt]; tot = sum(ws); x = -tot / 2; out = []
    for w in ws: out.append(x + w / 2); x += w
    return out, tot
def flat(col, m): im = Image.new("RGBA", (W, H), c255(col) + (0,)); im.putalpha(m); return im
def shift(m, x, y): t = Image.new("L", m.size); t.paste(m, (x, y)); return t
def text3d(im, m, top, bot, deep, edge=16, depth=26, gloss=0.5):
    for d in range(depth, -1, -2): im.alpha_composite(flat(INK, shift(grow(m, edge), 0, d))) if d in (depth, 0) or d % 6 == 0 else None
    for d in range(depth, 0, -1): im.alpha_composite(flat(deep, shift(m, 0, d)))
    im.alpha_composite(flat(INK, grow(m, 5)))
    y0, y1 = m.getbbox()[1], m.getbbox()[3]; g = np.clip((np.arange(H) - y0) / (y1 - y0), 0, 1)[:, None, None]
    col = (np.array(rgb(top)) * (1 - g) + np.array(rgb(bot)) * g) * 255
    f = Image.fromarray(np.broadcast_to(col, (H, W, 3)).astype("u1").copy()).convert("RGBA"); f.putalpha(m); im.alpha_composite(f)
    inner = np.minimum(np.array(m), 255 - np.array(shift(m, 0, 11))); im.alpha_composite(flat("#FFFFFF", Image.fromarray((inner * gloss).astype("u1"))))
def pic(im, name, x, y, w, rot=0, flip=False):
    p = Image.open(os.path.join(ART, name + ".png")).convert("RGBA"); p = p.resize((w, int(w * p.height / p.width)), Image.LANCZOS)
    if flip: p = p.transpose(Image.FLIP_LEFT_RIGHT)
    if rot: p = p.rotate(rot, Image.BICUBIC, expand=True)
    t = Image.new("RGBA", im.size); t.paste(p, (int(x - p.width / 2), int(y - p.height / 2))); im.alpha_composite(t)
def burst(a, x, y, r1, r2, n, c1, c2, seed=1, line=12):
    r = random.Random(seed); a.poly([(x + math.cos(math.pi * i / n) * (r1 * r.uniform(.88, 1.1) if i % 2 == 0 else r2), y + math.sin(math.pi * i / n) * (r1 * r.uniform(.88, 1.1) if i % 2 == 0 else r2)) for i in range(2 * n)]); a.paint(c1, c2, line=line, ink=INK)
def A(): return Art(W, H, 1, ink=INK, line=12)

T = "TitanOne.ttf"
def row(txt, font, size, cx, cy, gap=6, rot=0, shear=0.0, arc=0.0):
    xs, _ = adv(txt, font, size, gap); return word(txt, font, size, [(cx + x, cy + arc * x * x - x * math.tan(math.radians(rot)), rot - math.degrees(math.atan(2 * arc * x)), 1) for x in xs], shear)

def five():                                              # mỗi chữ BALL là một viên bi
    im = Image.new("RGBA", (W, H)); cols = ("#FF4B5E", "#FFB81E", "#2FBF6B", "#3D8BFF")
    for i, (ch, c) in enumerate(zip("BALL", cols)):
        x, y = 800 + (i - 1.5) * 325, 330 + (-34 if i % 2 else 20); a = A(); r = 172
        d = lambda: a.oval(x, y, r, r)
        d(); a.paint(light(c, .3), dark(c, .12), line=16)
        with a.clip(d):
            a.oval(x, y + 150, 130, 40); a.paint("#FFFFFF", line=0, a=.25); a.oval(x - 62, y - 100, 58, 27, -28); a.paint("#FFFFFF", line=0, a=.9)
        d(); a.paint(None, line=16); im.alpha_composite(a.image())
        text3d(im, word(ch, T, 235, [(x, y + 6, (-9, 7, -6, 10)[i], 1)]), "#FFFFFF", "#FFF3D6", dark(c, .55), 11, 12, .3)
    text3d(im, row("RUMBLE", T, 285, 800, 700, 10, 0, 0, .00007), "#7A4CE0", "#3B1A92", "#1C0B52", 15, 26, .35); return im


def creator():
    """Logo nhà sáng tạo MINGD: viên bi cười đứng giữa hai dấu ngoặc nhọn của lập trình viên."""
    a = A()
    x, y, r = 800, 270, 165
    for s in (-1, 1):
        k = [(x + s * 218, 128), (x + s * 268, 150), (x + s * 268, 226), (x + s * 318, 270), (x + s * 268, 314), (x + s * 268, 390), (x + s * 218, 412)]
        a.stroke(k, 78, INK, t=0.6)
        a.stroke(k, 44, "#FFC22E", t=0.6)
    disc = lambda: a.oval(x, y, r, r)
    disc()
    a.paint("#8CF0E0", "#17A697", line=18)
    with a.clip(disc):
        a.oval(x, y + 146, 124, 38)
        a.paint("#FFFFFF", line=0, a=0.25)
        a.oval(x - 64, y - 96, 50, 24, -28)
        a.paint("#FFFFFF", line=0, a=0.9)
    for s in (-1, 1):
        a.oval(x + s * 56, y - 4, 25, 34)
        a.paint(INK, line=0)
        a.oval(x + s * 56 - 8, y - 17, 9, 11)
        a.paint("#FFFFFF", line=0)
        a.glow(x + s * 104, y + 42, 34, "#FF5C7A", 0.8, 0.5)

    def mouth():
        a.smooth([(x - 40, y + 42, 1), (x, y + 50), (x + 40, y + 42, 1), (x + 24, y + 82), (x, y + 90), (x - 24, y + 82)])
    mouth()
    a.paint("#8E2340", line=9)
    im = a.image()
    text3d(im, row("MINGD", T, 370, 800, 690, 16, 0, 0, 0.00006), "#FFFFFF", "#FFE39A", "#D9701A", 18, 30)
    return im


def icon():
    """Biểu tượng trên thanh tác vụ: chữ B trên viên bi đỏ, cắt sát mép để nhìn rõ khi thu nhỏ."""
    a = Art(W, H, 1, ink=INK, line=22)
    disc = lambda: a.oval(800, 500, 300, 300)
    disc()
    a.paint("#FF7A86", "#E0213A")
    with a.clip(disc):
        a.oval(800, 770, 230, 70)
        a.paint("#FFFFFF", line=0, a=0.25)
        a.oval(690, 320, 104, 48, -28)
        a.paint("#FFFFFF", line=0, a=0.9)
    im = a.image()
    text3d(im, word("B", T, 430, [(800, 515, -6, 1)]), "#FFFFFF", "#FFF0C2", "#8E1030", 22, 26, 0.2)
    return im.crop((485, 185, 1115, 815))


if __name__ == "__main__":
    for make, name in ((five, "logo"), (creator, "logo_mingd")):
        s = sticker(make(), 22, 18)
        s = s.crop(s.getbbox())
        s.resize((1000, round(1000 * s.height / s.width)), Image.LANCZOS).save(os.path.join(ART, name + ".png"))
    icon().resize((256, 256), Image.LANCZOS).save(os.path.join(ART, "icon.png"))
