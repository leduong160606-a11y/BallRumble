"""Vẽ phông trời, hộp đấu, máy quay bi, vật thể trong trận và biểu tượng giao diện:  python tools/make_scene.py"""
import math
import os
import random
import sys

import cairocffi as cairo
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from common import config as C                                       # noqa: E402
from draw import Art, dark, light, sticker             # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "assets", "art")
sin, cos, pi = math.sin, math.cos, math.pi


def put(im, name, w=None, h=None):
    if w:
        im = im.resize((w, h or round(w * im.height / im.width)), Image.LANCZOS)
    im.save(os.path.join(OUT, name + ".png"))


def cloud(a, x, y, w, seed, top="#FFFFFF", low="#CFE6F8"):
    r = random.Random(seed)
    n = 7
    blobs = [(x + (i - (n - 1) / 2) * w / n, y - sin(pi * (i + 0.5) / n) * w * 0.13 - r.uniform(0, w * 0.05), w * (0.09 + 0.10 * sin(pi * (i + 0.5) / n))) for i in range(n)]

    def shape():
        for bx, by, br in blobs:
            a.oval(bx, by, br, br)
        a.rect(x - w * 0.52, y - w * 0.06, w * 1.04, w * 0.12, w * 0.06)
    shape()
    a.paint(top, low, line=0)
    with a.clip(shape):
        for bx, by, br in blobs:
            a.oval(bx + br * 0.25, by + br * 0.42, br * 0.95, br * 0.80)
            a.paint(low, line=0, a=0.35)


def sky():
    a = Art(1280, 720, 2)
    a.rect(0, 0, 1280, 720)
    a.paint("#3D9DEB", "#BDE8FF", 0, 640, line=0)
    a.glow(1050, 90, 330, "#FFF6CF", 0.75, 0.3)
    for i in range(12):                                  # tia nắng
        t = math.radians(95 + i * 12)
        a.poly([(1050, 90), (1050 + cos(t) * 1500, 90 + sin(t) * 1500), (1050 + cos(t + 0.07) * 1500, 90 + sin(t + 0.07) * 1500)])
        a.paint("#FFFFFF", line=0, a=0.05)
    for x, y, w, s in ((180, 190, 300, 1), (640, 120, 220, 2), (1010, 250, 340, 3), (420, 330, 200, 4), (90, 430, 260, 5), (1200, 440, 280, 6), (760, 400, 170, 7)):
        cloud(a, x, y, w, s)
    for k, (c, y, amp) in enumerate((("#8CCBEE", 560, 22), ("#6DB5E3", 600, 16))):     # những khối nhà xa xa
        r = random.Random(k)
        x = -20
        while x < 1300:
            w, h = r.uniform(60, 130), r.uniform(30, 120) * (1 - k * 0.3)
            a.rect(x, y - h, w, 300, 6)
            a.paint(light(c, 0.1), c, line=0)
            x += w + r.uniform(0, 30)
    a.image().convert("RGB").resize((1920, 1080), Image.LANCZOS).save(os.path.join(OUT, "sky.jpg"), quality=90)


def ground():
    """Nền xanh phía dưới, dùng cho cả sảnh lẫn trận đấu."""
    a = Art(1280, 200, 2)
    a.rect(-20, 26, 1320, 200)
    a.paint("#3F86D9", "#1F4F96", line=0)
    a.rect(-20, 8, 1320, 34, 4)
    a.paint("#6CB4F7", "#4A97E6", line=6, ink="#1B3F78")
    for i in range(-2, 24):
        x = i * 64
        a.poly([(x + 30, 42), (x + 60, 42), (x - 60, 210), (x - 110, 210)])
        a.paint("#FFFFFF", line=0, a=0.045)
    put(a.image(), "ground", 1920)


def box():
    """Hộp đấu vuông: khung kim loại xanh đen, lòng hộp sẫm có hoa sen mờ."""
    n = 640
    a = Art(n, n, 2)
    a.rect(8, 8, n - 16, n - 16, 26)
    a.paint("#4C6BA3", "#22365F", line=9, ink="#14203C")
    a.rect(20, 20, n - 40, n - 40, 18)
    a.paint("#35507F", "#1B2B4D", line=0)
    inner = lambda: a.rect(40, 40, n - 80, n - 80, 8)                 # noqa: E731
    inner()
    a.paint("#1D3258", "#14233F", line=0)
    with a.clip(inner):
        for i in range(9):
            for j in range(9):
                if (i + j) % 2:
                    a.rect(40 + i * 62.2, 40 + j * 62.2, 62.2, 62.2)
                    a.paint("#FFFFFF", line=0, a=0.022)
        for cnt, ln, wd, k in ((12, 170, 34, 0.07), (8, 112, 32, 0.09)):
            for i in range(cnt):
                t = 2 * pi * (i + 0.5 * (cnt == 8)) / cnt
                c, s = cos(t), sin(t)
                q = [(0, 0), (ln * 0.5, wd), (ln, 0), (ln * 0.5, -wd)]
                a.smooth([(320 + x * c - y * s, 320 + x * s + y * c, 1 if i % 2 == 0 else 0) for i, (x, y) in enumerate(q)])
                a.paint("#7FB3FF", line=0, a=k * 0.55)
        g = cairo.LinearGradient(0, 40, 0, 90)              # khung đổ bóng vào lòng hộp
        g.add_color_stop_rgba(0, 0.02, 0.03, 0.09, 0.75)
        g.add_color_stop_rgba(1, 0.02, 0.03, 0.09, 0)
        a.c.set_source(g)
        a.c.paint()
        g = cairo.LinearGradient(40, 0, 74, 0)
        g.add_color_stop_rgba(0, 0.02, 0.03, 0.09, 0.55)
        g.add_color_stop_rgba(1, 0.02, 0.03, 0.09, 0)
        a.c.set_source(g)
        a.c.paint()
    inner()
    a.paint(None, line=7, ink="#0E1830")
    for x in (30, n - 30):
        for y in (30, n - 30):
            a.oval(x, y, 9, 9)
            a.paint("#C6D7F5", "#7C93BF", line=4, ink="#14203C")
    a.stroke([(44, 17), (n - 44, 17)], 5, "#A9C4F5", 0.8)
    put(a.image(), "box", 960)


def machine():
    a = Art(420, 640, 2, line=9)
    a.oval(210, 606, 160, 22)
    a.paint("#1B3F78", line=0, a=0.35)
    a.smooth([(96, 330, 1), (324, 330, 1), (346, 470), (356, 590), (300, 604), (120, 604), (64, 590), (74, 470)], t=0.3)
    a.paint("#FF6377", "#C81E40")
    with a.clip(lambda: a.smooth([(96, 330, 1), (324, 330, 1), (346, 470), (356, 590), (300, 604), (120, 604), (64, 590), (74, 470)], t=0.3)):
        a.rect(280, 320, 90, 300)
        a.paint("#8E1030", line=0, a=0.28)
        a.rect(98, 340, 16, 250, 8)
        a.paint("#FFFFFF", line=0, a=0.45)
    a.rect(52, 566, 316, 40, 14)
    a.paint("#8E2148", "#5E1235")
    glass = lambda: a.oval(210, 194, 164, 160)                         # noqa: E731
    glass()
    a.paint("#EAF8FF", "#A8DBF7", a=0.75)
    img = a.image()
    r = random.Random(5)
    balls = Image.new("RGBA", img.size)
    spots = []
    for _ in range(4000):
        x, y = r.uniform(70, 350), r.uniform(150, 335)
        if math.hypot((x - 210) / 128, (y - 194) / 124) < 1 and all(math.hypot(x - u, y - v) > 47 for u, v in spots):
            spots.append((x, y))
    ids = C.BALL_IDS[:]
    r.shuffle(ids)
    for (x, y), k in zip(sorted(spots, key=lambda p: p[1]), ids * 3):
        im = Image.open(os.path.join(OUT, f"i_{k}.png")).resize((164, 164), Image.LANCZOS)
        balls.alpha_composite(im, (int(x * 2 - 82), int(y * 2 - 82)))
    img.alpha_composite(balls)
    b = Art(420, 640, 2, line=9)
    b.oval(210, 194, 164, 160)
    b.paint("#CDEFFF", line=10, a=0.10)
    b.stroke([(92, 140), (112, 98), (150, 66)], 20, "#FFFFFF", 0.85)
    b.oval(84, 172, 9, 13)
    b.paint("#FFFFFF", line=0, a=0.85)
    b.rect(76, 318, 268, 36, 16)
    b.paint("#FFE27A", "#F2A51A")
    b.smooth([(150, 44), (210, 14), (270, 44), (290, 62), (210, 74), (130, 62)])
    b.paint("#FF6377", "#C81E40")
    b.oval(210, 14, 16, 13)
    b.paint("#FFE27A", "#F2A51A", line=7)
    b.oval(210, 420, 46, 46)
    b.paint("#FFFFFF", "#C9D2E8")
    b.c.save()
    b.c.translate(210, 420)
    b.c.rotate(-0.5)
    b.rect(-40, -12, 80, 24, 10)
    b.paint("#FFE27A", "#F2A51A", line=7)
    b.c.restore()
    b.rect(146, 494, 128, 66, 20)
    b.paint("#3B1230", "#1D0A1C")
    b.rect(140, 548, 140, 20, 10)
    b.paint("#FFE27A", "#F2A51A", line=7)
    img.alpha_composite(b.image())
    put(sticker(img, 18, 14), "machine", 520)


def things():
    a = Art(120, 120, 2, line=7)
    a.poly([(60 + sin(pi * i / 4) * (54 if i % 2 == 0 else 17), 60 - cos(pi * i / 4) * (54 if i % 2 == 0 else 17)) for i in range(8)])
    a.paint("#F6F9FF", "#A9B7CC")
    a.oval(60, 60, 9, 9)
    a.paint("#3B4660", line=4)
    put(a.image(), "shuriken", 120)
    a = Art(120, 120, 2, line=7)
    for d in range(0, 360, 45):
        t = math.radians(d)
        a.stroke([(60 + cos(t) * 32, 60 + sin(t) * 32), (60 + cos(t) * 50, 60 + sin(t) * 50)], 13)
    a.oval(60, 60, 38, 38)
    a.paint("#6C7A97", "#39435A")
    a.oval(60, 60, 15, 15)
    a.paint("#FF7A6E", "#E01E1E", line=6)
    a.oval(46, 42, 9, 6, -30)
    a.paint("#FFFFFF", line=0, a=0.8)
    put(a.image(), "mine", 120)
    a = Art(160, 160, 2, line=8)
    a.smooth([(80, 14), (130, 34), (150, 84), (122, 136), (70, 148), (22, 118), (12, 66), (40, 26)])
    a.paint("#7A625C", "#40312F")
    for p in ([(40, 60), (74, 72), (90, 46), (124, 60)], [(74, 72), (66, 112), (98, 128)]):
        a.stroke(p, 14, "#FF5A14", t=0.1)
        a.stroke(p, 6, "#FFE27A", t=0.1)
    put(a.image(), "meteor", 160)
    a = Art(160, 160, 2)
    for r, c in ((78, "#FF5A14"), (60, "#FF9A2E"), (42, "#FFE14D"), (24, "#FFFFFF")):
        a.glow(80, 80, r, c, 1.0, 0.65)
    put(a.image(), "fireball", 160)
    a = Art(200, 200, 2, line=0)                          # khối băng bọc quanh bi bị đóng băng
    a.poly([(52, 26), (142, 16), (186, 72), (178, 150), (118, 188), (40, 176), (12, 112), (18, 60)])
    a.paint("#E8FAFF", "#7CCBF5", line=7, ink="#FFFFFF", a=0.62)
    for p in ([(52, 26), (76, 76), (18, 60)], [(76, 76), (142, 16)], [(76, 76), (128, 118), (186, 72)], [(128, 118), (118, 188)], [(128, 118), (40, 176)]):
        a.stroke(p, 5, "#FFFFFF", 0.8, t=0.01)
    put(a.image(), "iceblock", 200)


def icons():
    def new():
        return Art(128, 128, 3, line=7)

    def heart(a, k=1.0):
        a.smooth([(64, 112, 1), (18, 66), (16, 36), (40, 18), (64, 34, 1), (88, 18), (112, 36), (110, 66)])

    def star(a, x, y, r, k=0.48):
        a.poly([(x + sin(pi * i / 5) * (r if i % 2 == 0 else r * k), y - cos(pi * i / 5) * (r if i % 2 == 0 else r * k)) for i in range(10)])

    def done(a, name, stick=True):
        im = a.image()
        put(sticker(im, 15, 6) if stick else im, "ic_" + name, 112)
    for name, c in (("heart", "#FF3355"), ("heart_off", "#48507A")):
        a = new()
        heart(a)
        a.paint(light(c, 0.2), dark(c, 0.2))
        a.oval(38, 42, 13, 9, -35)
        a.paint("#FFFFFF", line=0, a=0.85 if name == "heart" else 0.2)
        done(a, name)
    a = new()
    a.oval(64, 64, 50, 50)
    a.paint("#FFE27A", "#F2A51A")
    a.oval(64, 64, 36, 36)
    a.paint("#FFC53D", "#FFDF7A", line=4, ink="#C77A0C")
    star(a, 64, 66, 24)
    a.paint("#FFF6CF", line=4, ink="#C77A0C")
    done(a, "coin")
    a = new()
    a.poly([(38, 20), (90, 20), (116, 52), (64, 114), (12, 52)])
    a.paint("#7CF0FF", "#2A8CF0")
    for p in ([(12, 52), (116, 52)], [(42, 52), (64, 112)], [(86, 52), (64, 112)], [(42, 52), (64, 20), (86, 52)]):
        a.stroke(p, 4, "#FFFFFF", 0.75, t=0.01)
    done(a, "gem")
    for name, c in (("star", "#FFC53D"), ("star_off", "#48507A")):
        a = new()
        star(a, 64, 68, 56)
        a.paint(light(c, 0.3), dark(c, 0.08))
        done(a, name)
    a = new()                                             # hộp quà
    a.rect(20, 56, 88, 56, 10)
    a.paint("#FF8AC0", "#E0458C")
    a.rect(12, 38, 104, 26, 8)
    a.paint("#FFB0D5", "#F06AA8")
    a.rect(54, 38, 20, 74)
    a.paint("#FFE27A", "#F2A51A", line=5)
    for s in (-1, 1):
        a.smooth([(64, 38, 1), (64 + s * 14, 12), (64 + s * 42, 14), (64 + s * 34, 36)])
        a.paint("#FFE27A", "#F2A51A", line=6)
    done(a, "box")
    a = new()                                             # túi đồ
    a.stroke([(42, 44), (44, 16), (84, 16), (86, 44)], 22)
    a.stroke([(42, 44), (44, 16), (84, 16), (86, 44)], 9, "#9CCBFF")
    a.rect(16, 38, 96, 76, 24)
    a.paint("#6CB4F7", "#2F6FE0")
    a.rect(34, 70, 60, 34, 12)
    a.paint("#9CCBFF", "#5C9CF0", line=5)
    a.rect(56, 62, 16, 20, 5)
    a.paint("#FFE27A", line=5)
    done(a, "bag")
    a = new()                                             # cúp
    for s in (-1, 1):
        a.stroke([(64 + s * 30, 28), (64 + s * 56, 28), (64 + s * 48, 60), (64 + s * 22, 66)], 20)
        a.stroke([(64 + s * 30, 28), (64 + s * 56, 28), (64 + s * 48, 60), (64 + s * 22, 66)], 7, "#FFD24A")
    a.smooth([(28, 14, 1), (100, 14, 1), (92, 58), (64, 80), (36, 58)])
    a.paint("#FFE88A", "#F2A51A")
    a.rect(54, 76, 20, 20)
    a.paint("#F2A51A")
    a.rect(34, 92, 60, 20, 7)
    a.paint("#B0702A", "#7A4718")
    star(a, 64, 42, 17)
    a.paint("#FFFFFF", line=0, a=0.9)
    done(a, "cup")
    a = new()                                             # nhiệm vụ
    a.rect(20, 18, 88, 98, 12)
    a.paint("#FFFFFF", "#E1E8F8")
    a.rect(42, 8, 44, 22, 8)
    a.paint("#FFC53D", "#F2A51A")
    for i in range(3):
        a.stroke([(34, 50 + i * 21), (40, 57 + i * 21), (51, 43 + i * 21)], 6, "#2FB35A", t=0.01)
        a.stroke([(62, 51 + i * 21), (94, 51 + i * 21)], 7, "#A9B7D6")
    done(a, "tasks")
    a = new()                                             # bánh răng
    a.poly([(64 + cos(2 * pi * (i + o) / 8) * r, 64 + sin(2 * pi * (i + o) / 8) * r) for i in range(8) for o, r in ((-0.30, 40), (-0.17, 54), (0.17, 54), (0.30, 40))])
    a.paint("#D5DDF0", "#8E9BBF")
    a.oval(64, 64, 18, 18)
    a.paint("#3F4C73")
    done(a, "gear")
    a = new()                                             # cửa hàng
    a.rect(24, 52, 80, 60, 6)
    a.paint("#FFF3DC", "#F2D9A8")
    a.rect(52, 72, 26, 40, 4)
    a.paint("#8A5A38", line=5)
    for i in range(5):
        x = 12 + i * 20.8
        a.c.move_to(x, 18)
        a.c.line_to(x + 20.8, 18)
        a.c.line_to(x + 20.8, 52)
        a.c.arc(x + 10.4, 52, 10.4, 0, pi)
        a.c.close_path()
        a.paint("#FF5C7A" if i % 2 == 0 else "#FFFFFF", line=5)
    done(a, "shop")
    a = new()                                             # bạn bè
    for x, c in ((86, "#B79CFF"), (46, "#6CB4F7")):
        a.smooth([(x - 32, 112, 1), (x - 26, 76), (x, 64), (x + 26, 76), (x + 32, 112, 1)])
        a.paint(c, dark(c, 0.2))
        a.oval(x, 42, 23, 24)
        a.paint("#FFE0C7", "#F7CBA8")
        a.smooth([(x - 24, 42, 1), (x - 20, 18), (x + 4, 12), (x + 24, 28), (x + 24, 42, 1), (x + 6, 30)])
        a.paint("#4A3550", line=5)
    done(a, "friends")
    a = new()                                             # ổ khóa
    a.stroke([(40, 60), (40, 26), (88, 26), (88, 60)], 24)
    a.stroke([(40, 60), (40, 26), (88, 26), (88, 60)], 10, "#D5DDF0")
    a.rect(22, 54, 84, 60, 14)
    a.paint("#FFD24A", "#E8960F")
    a.oval(64, 80, 9, 10)
    a.paint("#5E3A0C", line=0)
    a.rect(60, 82, 8, 18, 3)
    a.paint("#5E3A0C", line=0)
    done(a, "lock")
    a = new()
    a.stroke([(26, 66), (54, 94), (104, 32)], 34, t=0.01)
    a.stroke([(26, 66), (54, 94), (104, 32)], 20, "#4BD675", t=0.01)
    done(a, "check")
    a = new()                                             # kiếm bắt chéo
    for s in (-1, 1):
        a.c.save()
        a.c.translate(64, 62)
        a.c.rotate(s * pi / 4)
        a.poly([(-9, 26), (-9, -44), (0, -60), (9, -44), (9, 26)])
        a.paint("#FFFFFF", "#B9C6E6")
        a.rect(-22, 24, 44, 11, 5)
        a.paint("#FFC53D")
        a.rect(-6, 35, 12, 22, 4)
        a.paint("#B0702A")
        a.c.restore()
    done(a, "swords")
    a = new()                                             # đổi lượt
    for s in (0, 1):
        a.c.save()
        a.c.translate(64, 64)
        a.c.rotate(s * pi)
        for w, c in ((26, a.ink), (13, "#8DF0A4")):
            a.stroke([(-40, 6), (-28, -26), (4, -40), (30, -24)], w, c)
        a.poly([(46, -44), (46, -6), (12, -14)])
        a.paint("#8DF0A4", line=6)
        a.c.restore()
    done(a, "reroll")
    a = new()                                             # rô-bốt (đấu với máy)
    a.stroke([(64, 30), (64, 12)], 8)
    a.oval(64, 10, 8, 8)
    a.paint("#FF5C7A", line=5)
    a.rect(20, 30, 88, 74, 20)
    a.paint("#C9D8F5", "#8CA4D6")
    a.rect(32, 46, 64, 38, 12)
    a.paint("#1D3258", line=5)
    for x in (50, 78):
        a.oval(x, 64, 8, 10)
        a.paint("#5EF2FF", line=0)
    done(a, "bot")
    a = new()                                             # đầu lâu bão / cảnh báo
    a.smooth([(64, 10), (118, 106), (10, 106)], t=0.25)
    a.paint("#FFD24A", "#F29A1A")
    a.stroke([(64, 44), (64, 72)], 13)
    a.oval(64, 90, 7, 7)
    a.paint(a.ink, line=0)
    done(a, "warn")
    for name in ("mic", "mic_off"):
        a = new()
        a.stroke([(28, 58), (34, 84), (64, 96), (94, 84), (100, 58)], 22)
        a.stroke([(28, 58), (34, 84), (64, 96), (94, 84), (100, 58)], 9, "#D5DDF0")
        a.stroke([(64, 96), (64, 114)], 20)
        a.stroke([(64, 96), (64, 112)], 8, "#D5DDF0")
        a.rect(42, 10, 44, 70, 22)
        a.paint("#8DF0A4" if name == "mic" else "#D5DDF0", "#2FA75A" if name == "mic" else "#8E9BBF")
        a.rect(51, 20, 9, 34, 4)
        a.paint("#FFFFFF", line=0, a=0.8)
        if name == "mic_off":
            a.stroke([(20, 18), (108, 108)], 26, t=0.01)
            a.stroke([(20, 18), (108, 108)], 13, "#FF3355", t=0.01)
        done(a, name)
    a = new()                                             # lịch sử: đồng hồ
    a.oval(64, 64, 52, 52)
    a.paint("#74C4FF", "#3283EA")
    a.oval(64, 64, 38, 38)
    a.paint("#FFFFFF", "#E3EBFA", line=5)
    a.stroke([(64, 40), (64, 66), (82, 76)], 10, t=0.01)
    a.oval(64, 66, 6, 6)
    a.paint("#FF3355", line=0)
    done(a, "history")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (sky, ground, box, machine, things, icons):
        f()
    print(len(os.listdir(OUT)), "ảnh")
