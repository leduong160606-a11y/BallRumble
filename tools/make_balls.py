"""Vẽ 24 viên bi 2D: phần thân (xoay khi lăn), phần bóng và phần phụ kiện (đứng yên):  python tools/make_balls.py"""
import math
import os
import random
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from common import config as C                                       # noqa: E402
from draw import Art, dark, light, rgb, sticker                     # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "assets", "art")
S = 320                                                              # khung vẽ; bi có bán kính 100 ở chính giữa
M, R = S / 2, 100
sin, cos, pi = math.sin, math.cos, math.pi


def at(deg, r):
    return M + cos(math.radians(deg)) * r, M + sin(math.radians(deg)) * r


class Body:
    """Hoa văn trên thân bi, vẽ gọn trong vòng tròn bán kính 100."""

    def sat(a, c):
        for d in range(0, 360, 60):
            a.stroke([at(d, 34), at(d, 100)], 6, dark(c, 0.45))
            a.oval(*at(d + 30, 74), 8, 8)
            a.paint(light(c, 0.4), dark(c, 0.2), line=4)
        a.oval(M, M, 36, 36)
        a.paint(light(c, 0.35), dark(c, 0.1), line=6)

    def gai(a, c):
        r = random.Random(3)
        for _ in range(16):
            a.oval(*at(r.uniform(0, 360), r.uniform(0, 88)), r.uniform(5, 12), r.uniform(4, 9))
            a.paint(light(c, 0.35), line=0, a=0.8)

    def caosu(a, c):
        for d in range(0, 360, 60):
            a.smooth([(M, M), at(d, 50), at(d + 20, 104), at(d + 34, 112), at(d + 50, 104), at(d + 30, 50)])
            a.paint("#FFF3F9", line=4, ink=dark(c, 0.35))

    def rau(a, c):                                       # lá rau má tròn, mép lượn sóng, gân tỏa từ cuống
        pts = []
        for i in range(24):
            d = 60 + i * (420 - 120) / 23
            pts.append(at(d + 90 - 60 + 60, 86 if i % 2 else 74))
        a.smooth([at(90, 16) + (1,)] + [at(120 + i * 300 / 17, 86 if i % 2 else 73) for i in range(18)])
        a.paint(light(c, 0.35), light(c, 0.05), line=6, ink=dark(c, 0.45))
        for d in range(140, 401, 43):
            a.stroke([(M, M + 10), at(d, 40), at(d, 70)], 5, light(c, 0.75))

    def phitieu(a, c):
        a.poly([at(i * 45, 86 if i % 2 == 0 else 24) for i in range(8)])
        a.paint("#EEF3FA", "#AEBBCB", line=6)
        a.oval(M, M, 13, 13)
        a.paint("#E2454F", line=5)

    def nuocda(a, c):
        for p in ([(90, 110), (140, 80), (176, 120), (128, 158)], [(180, 90), (240, 110), (222, 166), (180, 140)], [(96, 176), (150, 170), (168, 226), (112, 226)], [(182, 170), (236, 182), (212, 232), (178, 226)]):
            a.poly(p)
            a.paint("#FFFFFF", light(c, 0.4), line=4, ink="#FFFFFF", a=0.75)

    def ot(a, c):
        a.smooth([(40, 260), (40, 190), (76, 214, 1), (84, 158), (118, 206, 1), (134, 142), (160, 200, 1), (188, 142), (204, 206, 1), (238, 158), (246, 214, 1), (280, 190), (280, 270)])
        a.paint("#FF9A2E", "#FFE14D", line=5, ink="#C2341B")

    def noc(a, c):
        for i in range(-4, 5):
            for j in range(-4, 5):
                x, y = M + i * 30 + (j % 2) * 15, M + j * 26
                a.poly([(x, y - 17), (x + 13, y), (x, y + 17), (x - 13, y)])
                a.paint(("#7C3AED", light(c, 0.35), dark(c, 0.25))[(i + j) % 3], line=3)

    def lienthanh(a, c):
        a.rect(40, M - 34, 240, 68)
        a.paint("#2B303B", line=6)
        for i in range(-1, 9):
            for y in (M - 34, M + 22):
                a.poly([(50 + i * 28, y), (64 + i * 28, y), (54 + i * 28, y + 12), (40 + i * 28, y + 12)])
                a.paint("#FACC15", line=0)

    def min(a, c):
        a.stroke([(56, M), (264, M)], 16, "#1B202B")
        a.oval(M, M, 34, 34)
        a.paint("#1B202B", line=6)
        a.oval(M, M, 21, 21)
        a.paint("#FF6A5E", "#E01E1E", line=4)

    def rua(a, c):
        def hexa(x, y, r):
            a.poly([(x + cos(pi / 3 * k + pi / 6) * r, y + sin(pi / 3 * k + pi / 6) * r) for k in range(6)])
        for d in range(0, 360, 60):
            hexa(*at(d, 72), 38)
            a.paint(light(c, 0.15), dark(c, 0.2), line=8, ink="#F3D98B")
        hexa(M, M, 38)
        a.paint(light(c, 0.3), c, line=8, ink="#F3D98B")

    def namcham(a, c):
        a.rect(40, 40, 120, 240)
        a.paint("#FF4B62", "#D6203C", line=0)
        a.rect(160, 40, 120, 240)
        a.paint("#4B8CFF", "#1F55D6", line=0)
        a.stroke([(M, 50), (M, 270)], 8)
        a.stroke([(94, M), (130, M)], 12, "#FFFFFF")
        a.stroke([(190, M), (226, M)], 12, "#FFFFFF")
        a.stroke([(208, M - 18), (208, M + 18)], 12, "#FFFFFF")

    def dia(a, c):
        for d in range(0, 360, 72):
            a.stroke([at(d, 14), at(d + 14, 44), at(d - 4, 70), at(d + 10, 98)], 7, light(c, 0.45), 0.9)
            a.stroke([at(d + 14, 44), at(d + 34, 66)], 5, light(c, 0.45), 0.9)

    def set(a, c):
        for d in (0, 120, 240):
            a.poly([at(d - 6, 18), at(d + 16, 52), at(d + 2, 54), at(d + 13, 94), at(d - 14, 48), at(d - 2, 46), at(d - 22, 22)])
            a.paint("#FFFFFF", line=4, ink="#E08700")

    def laser(a, c):
        for r in (78, 48):
            a.oval(M, M, r, r)
            a.paint(None, line=8, ink="#22D3EE")
        for d in range(0, 360, 90):
            a.stroke([at(d, 48), at(d, 100)], 8, "#22D3EE")
        a.oval(M, M, 22, 22)
        a.paint("#E8FFFF", "#22D3EE", line=0)

    def phanthan(a, c):
        for x, y, r in ((112, 118, 24), (204, 104, 17), (222, 176, 25), (140, 214, 21), (176, 150, 13), (92, 180, 12), (192, 232, 10)):
            a.oval(x, y, r, r)
            a.paint(light(c, 0.75), light(c, 0.45), line=4, ink=dark(c, 0.3))
            a.oval(x, y, r * 0.42, r * 0.42)
            a.paint(dark(c, 0.3), line=0)

    def bongdem(a, c):
        for d in range(0, 360, 90):
            a.smooth([at(d, 20), at(d + 30, 56), at(d + 66, 88), at(d + 40, 84), at(d + 12, 54)])
            a.paint("#A99BFF", line=0, a=0.65)
        a.rect(40, 112, 240, 34)
        a.paint("#E11D48", "#B3123A", line=6)

    def vetinh(a, c):
        for i, y in enumerate((92, 122, 150, 184, 214)):
            a.smooth([(40, y), (110, y - 10), (190, y + 8), (280, y - 4), (280, y + 14), (190, y + 24), (110, y + 6), (40, y + 16)])
            a.paint(("#BFE0FF", "#2F6FE0")[i % 2], line=0, a=0.85)

    def hoden(a, c):
        for d in (0, 120, 240):
            a.smooth([at(d, 22), at(d + 40, 48), at(d + 90, 86), at(d + 118, 104), at(d + 100, 70), at(d + 50, 34)])
            a.paint("#F0ABFC", "#8B5CF6", line=0, a=0.95)
        a.glow(M, M, 54, "#000000", 1.0, 0.7)
        a.oval(M, M, 26, 26)
        a.paint("#05020C", line=5, ink="#F5D0FE")

    def rong(a, c):
        for j in range(8):
            for i in range(-1, 8):
                x, y = 46 + i * 34 + (j % 2) * 17, 262 - j * 28
                a.oval(x, y, 20, 22)
                a.paint("#FFB25E", "#D9400F", line=4, ink="#8E1F0A")

    def baotuyet(a, c):
        for d in range(0, 360, 60):
            a.stroke([(M, M), at(d, 84)], 9, "#FFFFFF")
            for k in (40, 62):
                a.stroke([at(d, k), at(d + 1500 / k, k + 14)], 7, "#FFFFFF")
                a.stroke([at(d, k), at(d - 1500 / k, k + 14)], 7, "#FFFFFF")
        a.oval(M, M, 13, 13)
        a.paint("#7CC8F5", line=0)

    def dongho(a, c):
        a.oval(M, M, 74, 74)
        a.paint("#FFFDF2", "#FFEFC2", line=7, ink="#8A5A0B")
        for d in range(0, 360, 30):
            a.stroke([at(d, 56 if d % 90 else 50), at(d, 65)], 6 if d % 90 else 9, "#6B4508")

    def thienthach(a, c):
        for p in ([(66, 130), (110, 116), (134, 150), (180, 142), (206, 108), (250, 116)], [(134, 150), (126, 200), (90, 232)], [(180, 142), (204, 188), (190, 250)], [(204, 188), (252, 196)]):
            a.stroke(p, 17, "#FF5A14", t=0.1)
            a.stroke(p, 8, "#FFE27A", t=0.1)
        for x, y, r in ((104, 170, 12), (228, 156, 14), (156, 98, 11), (158, 222, 13)):
            a.oval(x, y, r, r * 0.85)
            a.paint(dark(c, 0.85), line=0)

    def phuonghoang(a, c):
        for k, (col, y) in enumerate((("#E8372C", 236), ("#FF7A1F", 196), ("#FFB82E", 150), ("#FFE36B", 104))):
            for i in range(-1, 8):
                x = 48 + i * 36 + (k % 2) * 18
                a.smooth([(x - 21, y - 34, 1), (x + 21, y - 34, 1), (x + 18, y + 12), (x, y + 40, 1), (x - 18, y + 12)])
                a.paint(col, line=3, ink="#B3261A")


BASE = {"set": "#FFD02E", "bongdem": "#3B2A78", "laser": "#1B2C45", "hoden": "#1E0D3D", "thienthach": "#5A4642", "rong": "#E8551C", "dongho": "#F2B532", "baotuyet": "#8FD3FA", "phanthan": "#8B6CF0",
        "namcham": "#E5314B", "min": "#5B6780", "phitieu": "#4A5B75", "rau": "#35B866", "vetinh": "#4F95F2"}


class Gear:
    """Phụ kiện: under vẽ sau lưng bi, over vẽ đè lên trước."""

    def gai_under(a):
        for d in range(0, 360, 30):
            a.poly([at(d - 10, 92), at(d, 146), at(d + 10, 92)])
            a.paint("#F6FFD8", "#C9E88F")

    def rau_over(a):
        for s in (-1, 1):
            a.smooth([(M, 62, 1), (M + s * 18, 22), (M + s * 62, 10), (M + s * 56, 46), (M + s * 26, 66)])
            a.paint("#8DF0A4", "#2FA75A")
            a.stroke([(M + s * 8, 54), (M + s * 40, 28)], 4, "#D6FFDE")

    def ot_over(a):
        a.smooth([(118, 74), (134, 56), (160, 52), (186, 56), (202, 74), (184, 78, 1), (172, 92), (160, 78, 1), (146, 92), (136, 78, 1)])
        a.paint("#5BC95B", "#2E8B3E")
        a.stroke([(160, 56), (166, 34), (182, 20)], 20)
        a.stroke([(160, 56), (166, 34), (182, 20)], 9, "#5BC95B")

    def lienthanh_under(a):
        for s in (-1, 1):
            a.rect(M + s * 118 - 22, 92, 44, 74, 8)
            a.paint("#59627A", "#2E3445")
            a.rect(M + s * 118 - 12, 52, 24, 48, 5)
            a.paint("#8F99B3", "#59627A")

    def min_under(a):
        for d in range(0, 360, 45):
            a.stroke([at(d, 90), at(d, 118)], 26)
            a.stroke([at(d, 90), at(d, 116)], 13, "#8F99B3")
            a.oval(*at(d, 124), 13, 13)
            a.paint("#FF7A6E", "#E01E1E", line=6)

    def rua_under(a):
        for d in (30, 150, 210, 330):
            a.oval(*at(d, 104), 26, 20, d)
            a.paint("#A7E28F", "#5DB558")
        a.oval(M, 52, 30, 32)
        a.paint("#B9EE9F", "#6CC464")
        for s in (-1, 1):
            a.oval(M + s * 11, 40, 5, 7)
            a.paint("#2B1B36", line=0)

    def namcham_over(a):
        for s, c in ((-1, "#FF4B62"), (1, "#4B8CFF")):
            a.rect(M + s * 54 - 17, 26, 34, 50, 6)
            a.paint(c, dark(c, 0.2))
            a.rect(M + s * 54 - 17, 14, 34, 24, 6)
            a.paint("#FFFFFF", "#C9D2E3")

    def dia_over(a):
        for s in (-1, 1):
            a.smooth([(M + s * 34, 74), (M + s * 74, 92), (M + s * 86, 30, 1), (M + s * 56, 46)])
            a.paint("#7A1030", "#3F0719")

    def set_under(a):
        for s in (-1, 1):
            a.poly([(M + s * p[0], p[1]) for p in ((28, 74), (54, 30), (50, 52), (78, 40), (66, 6), (112, 50), (84, 58), (92, 92))])
            a.paint("#FFF2A0", "#FFB800")

    def laser_over(a):
        a.rect(M - 26, 44, 52, 26, 8)
        a.paint("#8FA3C0", "#4C5C78")
        a.oval(M, 32, 20, 20)
        a.paint("#E8FFFF", "#22D3EE")

    def phanthan_under(a):
        for x, y, r in ((62, 92, 30), (256, 84, 34), (268, 212, 25)):
            a.oval(x, y, r, r)
            a.paint("#D9CCFF", "#8B6CF0")
            a.oval(x - r * 0.3, y - r * 0.35, r * 0.28, r * 0.2)
            a.paint("#FFFFFF", line=0)

    def bongdem_under(a):
        for k in (0, 1):
            a.smooth([(250, 120), (286, 96 + k * 34), (312, 112 + k * 40), (298, 126 + k * 38), (262, 142)])
            a.paint("#FF4470", "#B3123A")

    def vetinh_under(a):
        a.c.save()
        a.c.rectangle(0, 0, S, M)
        a.c.clip()
        a.oval(M, M, 148, 38, -14)
        a.paint(None, line=26)
        a.oval(M, M, 148, 38, -14)
        a.paint(None, line=13, ink="#CFE4FF")
        a.c.restore()

    def vetinh_over(a):
        a.c.save()
        a.c.translate(M, M)
        a.c.rotate(math.radians(-14))
        a.c.rectangle(-S, 0, 2 * S, S)
        a.c.restore()
        a.c.save()
        a.c.clip()
        for w, c in ((26, a.ink), (13, "#CFE4FF")):
            a.oval(M, M, 148, 38, -14)
            a.paint(None, line=w, ink=c)
        a.c.restore()

    def hoden_under(a):
        a.glow(M, M, 158, "#A855F7", 0.95, 0.72)

    def rong_under(a):
        for s in (-1, 1):
            a.smooth([(M + s * 88, 120), (M + s * 118, 66), (M + s * 156, 54, 1), (M + s * 146, 96), (M + s * 152, 122, 1), (M + s * 128, 132), (M + s * 130, 158, 1), (M + s * 92, 160)])
            a.paint("#FFB25E", "#D9400F")

    def rong_over(a):
        for s in (-1, 1):
            a.smooth([(M + s * 30, 72), (M + s * 64, 84), (M + s * 88, 14, 1), (M + s * 48, 34)])
            a.paint("#FFF3CF", "#F2B95A")

    def baotuyet_over(a):
        a.poly([(88, 90), (84, 30), (116, 58), (134, 8), (160, 48), (186, 8), (204, 58), (236, 30), (232, 90), (196, 76), (160, 70), (124, 76)])
        a.paint("#FFFFFF", "#9ADCFF")

    def dongho_under(a):
        for s in (-1, 1):
            a.oval(M + s * 60, 58, 32, 26, s * 34)
            a.paint("#FFDF7A", "#D9930F")
        a.rect(M - 10, 24, 20, 30, 4)
        a.paint("#D9930F", line=6)
        a.oval(M, 22, 14, 11)
        a.paint("#FFDF7A", line=6)

    def thienthach_under(a):
        for k, (c, r) in enumerate((("#FF5A14", 1.0), ("#FFC53D", 0.72))):
            a.smooth([(M - 88 * r, 110), (M - 66 * r, 60), (M - 70 * r, 12 + k * 26, 1), (M - 28 * r, 44), (M - 6 * r, -4 + k * 34, 1), (M + 22 * r, 40), (M + 60 * r, 8 + k * 26, 1), (M + 64 * r, 62),
                      (M + 90 * r, 110)])
            a.paint(c, line=7 if k == 0 else 0)

    def phuonghoang_under(a):
        for s in (-1, 1):
            for k, (c, ln, g) in enumerate((("#E8372C", 1.0, 26), ("#FF8A1F", 1.12, 4), ("#FFD23D", 1.2, -20))):
                x, y = M + s * 84, M - 4
                t = math.radians(g)
                ex, ey = x + s * cos(t) * 66 * ln, y + sin(t) * 66 * ln
                a.smooth([(x, y - 22), ((x + ex) / 2, (y + ey) / 2 - 24), (ex, ey, 1), ((x + ex) / 2, (y + ey) / 2 + 14), (x, y + 20)])
                a.paint(c, dark(c, 0.12))
        for d, h in ((-24, 44), (24, 44), (0, 62)):
            a.smooth([at(d - 90 - 9, 88), at(d - 90, 98 + h, ) + (1,), at(d - 90 + 9, 88)])
            a.paint("#FFE36B", "#FF8A1F")


def body(k):
    a = Art(S, S, 2, line=9)
    c = BASE.get(k, C.BALLS[k]["color"])
    disc = lambda: a.oval(M, M, R, R)                                  # noqa: E731
    disc()
    a.paint(light(c, 0.22), dark(c, 0.10), line=0)
    with a.clip(disc):
        getattr(Body, k)(a, c)
    disc()
    a.paint(None, line=10)
    return a


def shade():
    """Lớp bóng chung: tối dần ở mép dưới, vệt sáng phía trên. Không xoay theo bi nên ánh sáng luôn đúng hướng."""
    a = Art(S, S, 2)
    disc = lambda: a.oval(M, M, R - 4, R - 4)                          # noqa: E731
    with a.clip(disc):
        import cairocffi as cairo
        g = cairo.RadialGradient(M - 26, M - 34, 20, M, M, R + 6)
        for p, k in ((0, 0), (0.62, 0.0), (0.86, 0.22), (1, 0.50)):
            g.add_color_stop_rgba(p, *rgb("#2A0F45"), k)
        a.c.set_source(g)
        a.c.paint()
        a.oval(M, M + 82, 62, 12)
        a.paint("#FFFFFF", line=0, a=0.20)
        a.oval(M - 36, M - 52, 30, 16, -32)
        a.paint("#FFFFFF", line=0, a=0.88)
        a.oval(M - 68, M - 20, 8, 11, 18)
        a.paint("#FFFFFF", line=0, a=0.75)
    return a.image()


def gear(k, layer):
    if not hasattr(Gear, f"{k}_{layer}"):
        return None
    a = Art(S, S, 2, line=8)
    getattr(Gear, f"{k}_{layer}")(a)
    return a.image()


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    sh = shade()
    put = lambda im, name, n=S: im.resize((n, n), Image.LANCZOS).save(os.path.join(OUT, name + ".png"))     # noqa: E731
    put(sh, "shade")
    for k in C.BALL_IDS:
        b = body(k).image()
        put(b, f"b_{k}")
        full = Image.new("RGBA", b.size)
        for layer in ("under", None, "shade", "over"):
            im = b if layer is None else sh if layer == "shade" else gear(k, layer)
            if im:
                full.alpha_composite(im)
                if layer in ("under", "over"):
                    put(im, f"b_{k}_{layer}")
        s = sticker(full, 18, 12)
        s.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, f"i_{k}.png"))
    print("24 viên bi")
