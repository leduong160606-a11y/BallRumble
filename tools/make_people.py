"""Vẽ 10 nhân vật người chibi kiểu nhãn dán, mỗi người 4 nét mặt:  python tools/make_people.py"""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from draw import Art, dark, light, sticker

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "art")
W, H = 460, 640
CX = 230
SKIN = "#FFE0C7"


def mir(pts):
    return [(2 * CX - p[0], *p[1:]) for p in pts]


# ------------------------------------------------------------------ thân
def legs(a, q, mood):
    pants, shoe = q["pants"], q["shoe"]
    bare = q.get("bare")
    for s in (-1, 1):
        x = CX + s * 36
        a.rect(x - 27, 478, 54, 104, 18)
        a.paint(SKIN if bare else pants, dark(SKIN if bare else pants, 0.14))
        if bare:                                          # tất cao
            a.rect(x - 27, 536, 54, 46, 12)
            a.paint("#FFFFFF", "#E6E4F5")
        a.smooth([(x - 32 - (6 if s < 0 else 0), 596), (x - 28, 572), (x, 566), (x + 28, 572), (x + 32 + (6 if s > 0 else 0), 596), (x + 26, 608), (x - 26, 608)])
        a.paint(shoe, dark(shoe, 0.2))
        a.stroke([(x - 30 - (6 if s < 0 else 0), 600), (x + 30 + (6 if s > 0 else 0), 600)], 9, "#FFFFFF")
        a.stroke([(x - 10, 577), (x + 10, 577)], 5, "#FFFFFF")


def arm(a, q, s, mood, front=False):
    """s = -1 tay trái màn hình, 1 tay phải. Tay đổi dáng theo tâm trạng."""
    c = q.get("sleeve", q["top"])
    pose = {"normal": [(88, 372), (112, 420), (116, 464)], "happy": [(86, 376), (138, 338), (150, 282)], "hurt": [(88, 374), (142, 372), (176, 334)],
            "cry": [(86, 374), (108, 404), (66, 338)]}[mood]
    p = [(CX + s * x, y) for x, y in pose]
    n = len(p) - 1
    a.stroke(p, 60, a.ink)
    a.stroke(p, 46, SKIN if q.get("short") else c)
    if q.get("short"):
        mid = [(p[0][0], p[0][1]), ((p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2)]
        a.stroke(mid, 64, a.ink)
        a.stroke(mid, 50, c)
    hx, hy = p[n]
    a.oval(hx, hy + (6 if mood == "normal" else -4), 26, 26)
    a.paint(SKIN, dark(SKIN, 0.08))
    if mood == "happy":                                   # giơ hai ngón
        for dx, r in ((-9, -14), (9, 14)):
            a.oval(hx + dx, hy - 34, 8.5, 21, r)
            a.paint(SKIN, line=6)
        a.oval(hx, hy - 6, 23, 21)
        a.paint(SKIN, line=0)


def torso(a, q):
    t = q["top"]
    shape = [(CX - 58, 352), (CX, 344), (CX + 58, 352), (CX + 80, 400), (CX + 74, 494), (CX, 504), (CX - 74, 494), (CX - 80, 400)]
    a.rect(CX - 24, 318, 48, 52, 14)
    a.paint(dark(SKIN, 0.12))
    body = lambda: a.smooth(shape)                        # noqa: E731
    body()
    a.paint(t, dark(t, 0.16))
    with a.clip(body):
        a.smooth([(CX + 40, 340), (CX + 100, 360), (CX + 100, 520), (CX + 20, 520), (CX + 52, 440)])
        a.paint(dark(t, 0.30), line=0, a=0.35)
        getattr(Wear, q["wear"])(a, q, t)
    body()
    a.paint(None)
    getattr(Wear, q["wear"] + "_over", lambda *_: None)(a, q, t)


class Wear:
    """Chi tiết trang phục: phần trong thân áo và phần đè lên trên (_over)."""

    @staticmethod
    def hoodie(a, q, t):
        a.smooth([(CX - 42, 440), (CX + 42, 440), (CX + 56, 486), (CX - 56, 486)], t=0.2)
        a.paint(dark(t, 0.12), line=5)
        a.rect(CX - 90, 490, 180, 20)
        a.paint(dark(t, 0.25), line=5)

    @staticmethod
    def hoodie_over(a, q, t):
        a.smooth([(CX - 66, 346), (CX - 40, 330), (CX, 350), (CX + 40, 330), (CX + 66, 346), (CX + 34, 378), (CX, 388), (CX - 34, 378)])
        a.paint(light(t, 0.12), dark(t, 0.1))
        for s in (-1, 1):
            a.stroke([(CX + s * 18, 382), (CX + s * 20, 404), (CX + s * 17, 420)], 6, "#FFFFFF")
            a.oval(CX + s * 17, 423, 5, 6)
            a.paint("#FFFFFF", line=3)

    @staticmethod
    def aodai(a, q, t):
        a.stroke([(CX - 4, 362), (CX + 34, 392), (CX + 62, 420)], 5, "#D9C7E8")
        for i in range(4):
            a.oval(CX + 12 + i * 14, 376 + i * 11, 4.5, 4.5)
            a.paint(q["trim"], line=0)

    @staticmethod
    def aodai_over(a, q, t):
        a.rect(CX - 30, 332, 60, 28, 10)
        a.paint(t, light(t))
        for x, y, r in ((CX - 34, 454, 11), (CX - 12, 470, 8), (CX - 46, 478, 7)):      # hoa sen thêu trên áo
            for k in range(5):
                import math
                g = math.radians(-90 + (k - 2) * 38)
                a.oval(x + math.cos(g) * r * 0.9, y + math.sin(g) * r * 0.9, r * 0.42, r * 0.95, math.degrees(g) + 90)
                a.paint("#F9A8C9", line=2, ink="#D9628F")

    @staticmethod
    def star(a, q, t):
        import math
        a.poly([(CX + math.sin(math.pi * i / 5) * (32 if i % 2 == 0 else 13), 430 - math.cos(math.pi * i / 5) * (32 if i % 2 == 0 else 13)) for i in range(10)])
        a.paint("#FFD93B", "#FFB800", line=4)

    @staticmethod
    def star_over(a, q, t):
        a.smooth([(CX - 40, 348), (CX, 374), (CX + 40, 348), (CX + 28, 344), (CX, 358), (CX - 28, 344)])
        a.paint("#FFD93B", line=5)

    @staticmethod
    def uniform(a, q, t):
        a.stroke([(CX, 380), (CX, 500)], 4, "#C9CBE6")
        a.rect(CX + 24, 398, 34, 34, 5)
        a.paint("#FFFFFF", line=4, ink="#A9ACD0")

    @staticmethod
    def uniform_over(a, q, t):
        for s in (-1, 1):
            a.poly([(CX, 360), (CX + s * 46, 342), (CX + s * 48, 372), (CX + s * 16, 388)])
            a.paint("#FFFFFF", "#E8E9F8", line=5)
        a.poly([(CX - 12, 372), (CX + 12, 372), (CX + 8, 388), (CX + 18, 448), (CX, 468), (CX - 18, 448), (CX - 8, 388)])
        a.paint(q["trim"], dark(q["trim"], 0.2), line=5)

    @staticmethod
    def baba(a, q, t):
        a.stroke([(CX, 372), (CX, 506)], 5, dark(t, 0.45))
        for i in range(4):
            a.oval(CX + 12, 394 + i * 27, 5, 5)
            a.paint("#F3E3CF", line=3)

    @staticmethod
    def baba_over(a, q, t):                               # khăn rằn quàng cổ
        def scarf():
            a.smooth([(CX - 64, 348), (CX, 332), (CX + 64, 348), (CX + 50, 378), (CX, 388), (CX - 50, 378)])

        def tail():
            a.smooth([(CX - 40, 372), (CX - 10, 380), (CX - 14, 452), (CX - 50, 448)], t=0.25)
        for sh in (tail, scarf):
            sh()
            a.paint("#FFFFFF", "#F2EAF0")
            with a.clip(sh):
                for i in range(-8, 14):
                    a.stroke([(CX - 90 + i * 16, 320), (CX - 60 + i * 16, 470)], 5, "#D62839", 0.85)
                    a.stroke([(CX - 90, 326 + i * 14), (CX + 90, 326 + i * 14)], 5, "#D62839", 0.55)
            sh()
            a.paint(None)

    @staticmethod
    def sailor(a, q, t):
        a.rect(CX - 90, 484, 180, 10)
        a.paint(q["trim"], line=0)

    @staticmethod
    def sailor_over(a, q, t):
        a.smooth([(CX - 62, 350, 1), (CX - 30, 338), (CX, 392, 1), (CX + 30, 338), (CX + 62, 350, 1), (CX + 50, 392), (CX, 416, 1), (CX - 50, 392)])
        a.paint(q["trim"], dark(q["trim"], 0.15))
        a.stroke([(CX - 48, 382), (CX, 403), (CX + 48, 382)], 4, "#FFFFFF")
        for s in (-1, 1):
            a.smooth([(CX, 406), (CX + s * 34, 392), (CX + s * 38, 424)])
            a.paint("#FF5C7A", "#E03A5C", line=5)
        a.oval(CX, 408, 8, 8)
        a.paint("#FF7D95", line=4)

    @staticmethod
    def dress(a, q, t):
        a.rect(CX - 90, 452, 180, 16)
        a.paint("#FFFFFF", line=4)

    @staticmethod
    def dress_over(a, q, t):
        a.smooth([(CX - 44, 350), (CX, 340), (CX + 44, 350), (CX + 34, 374), (CX + 12, 380), (CX, 370), (CX - 12, 380), (CX - 34, 374)])
        a.paint("#FFFFFF", "#FFE8F1", line=5)

    @staticmethod
    def overall(a, q, t):
        for i in range(8):
            a.stroke([(CX - 90, 352 + i * 22), (CX + 90, 352 + i * 22)], 8, q["trim"], 0.9)

    @staticmethod
    def overall_over(a, q, t):
        c = q["pants"]
        for s in (-1, 1):
            a.stroke([(CX + s * 50, 354), (CX + s * 40, 416)], 24, a.ink)
            a.stroke([(CX + s * 50, 354), (CX + s * 40, 416)], 12, c)
        a.smooth([(CX - 50, 408), (CX + 50, 408), (CX + 74, 470), (CX + 74, 500), (CX - 74, 500), (CX - 74, 470)], t=0.2)
        a.paint(c, dark(c, 0.15))
        a.rect(CX - 22, 428, 44, 34, 8)
        a.paint(light(c, 0.12), line=4)
        for s in (-1, 1):
            a.oval(CX + s * 40, 418, 7, 7)
            a.paint("#FFD93B", line=4)


    @staticmethod
    def varsity(a, q, t):                                 # áo khoác bóng chày, in chữ cái đầu của tên
        a.rect(CX - 90, 482, 180, 28)
        a.paint(q["trim"], line=5)
        for y in (490,):
            a.stroke([(CX - 90, y), (CX + 90, y)], 4, "#FFFFFF")

    @staticmethod
    def varsity_over(a, q, t):
        a.smooth([(CX - 50, 350), (CX, 336), (CX + 50, 350), (CX + 34, 374), (CX, 382), (CX - 34, 374)])
        a.paint(q["trim"], dark(q["trim"], 0.15), line=6)
        a.stroke([(CX - 34, 360), (CX, 368), (CX + 34, 360)], 4, "#FFFFFF")
        x, y = CX, 432
        if q["letter"] == "Đ":
            paths = [[(x - 15, y - 28), (x - 15, y + 28)], [(x - 15, y - 28), (x + 8, y - 26), (x + 24, y), (x + 8, y + 26), (x - 15, y + 28)], [(x - 30, y), (x + 2, y)]]
        else:
            paths = [[(x - 15, y - 28), (x - 15, y + 30)], [(x - 15, y - 28), (x + 10, y - 27), (x + 21, y - 11), (x + 10, y + 5), (x - 15, y + 5)]]
        for w, c in ((25, a.ink), (14, "#FFFFFF")):
            for k in paths:
                a.stroke(k, w, c)


def skirt(a, q):
    """Váy xòe hoặc tà áo dài, vẽ sau chân."""
    t = q["top"]
    if q["wear"] == "aodai":
        a.smooth([(CX - 72, 480), (CX + 72, 480), (CX + 84, 560), (CX + 70, 592), (CX, 584), (CX - 70, 592), (CX - 84, 560)], t=0.35)
        a.paint(t, dark(t, 0.10))
        a.stroke([(CX, 500), (CX + 4, 580)], 4, "#D9C7E8")
        return
    c = q.get("skirt", t)
    a.smooth([(CX - 70, 480), (CX + 70, 480), (CX + 112, 548), (CX + 72, 562), (CX + 36, 552), (CX, 564), (CX - 36, 552), (CX - 72, 562), (CX - 112, 548)])
    a.paint(c, dark(c, 0.2))
    for x in (-52, -18, 18, 52):
        a.stroke([(CX + x * 0.8, 496), (CX + x * 1.35, 550)], 4, dark(c, 0.35), 0.7)


# ------------------------------------------------------------------ tóc
def shine(a, pts, c):
    a.stroke(pts, 13, light(c, 0.55), 0.75)


class Hair:
    @staticmethod
    def messy_back(a, c):
        a.smooth([(80, 200), (92, 92), (170, 34), (262, 26), (344, 62), (384, 148), (380, 236), (346, 282), (230, 296), (112, 282)])
        a.paint(dark(c, 0.3))

    @staticmethod
    def messy_front(a, c):
        a.smooth([(74, 214), (76, 128), (112, 66), (140, 54), (132, 28), (186, 38), (208, 10, 1), (236, 30), (282, 12, 1), (290, 40), (340, 38, 1), (338, 70), (376, 112), (388, 216),
                  (366, 232, 1), (350, 176), (330, 200, 1), (306, 146), (276, 190, 1), (244, 138), (204, 194, 1), (184, 144), (150, 204, 1), (134, 160), (100, 236, 1)])
        a.paint(light(c, 0.12), dark(c, 0.12))
        shine(a, [(134, 104), (176, 80), (220, 74)], c)

    @staticmethod
    def spiky_back(a, c):
        Hair.messy_back(a, c)

    @staticmethod
    def spiky_front(a, c):
        a.poly([(72, 214), (58, 150), (88, 140), (78, 78), (124, 84), (134, 18), (184, 48), (226, -6), (262, 40), (322, 6), (326, 62), (384, 62), (368, 118), (404, 150), (384, 160), (388, 216),
                (362, 222), (346, 164), (314, 190), (296, 142), (258, 182), (232, 136), (200, 186), (172, 144), (146, 192), (120, 168), (98, 226)])
        a.paint(light(c, 0.12), dark(c, 0.12))
        shine(a, [(140, 100), (190, 84), (236, 82)], c)

    @staticmethod
    def side_back(a, c):
        Hair.messy_back(a, c)

    @staticmethod
    def side_front(a, c):
        a.smooth([(74, 224), (72, 130), (116, 52), (200, 18), (296, 26), (366, 82), (390, 160), (386, 230), (364, 232, 1), (350, 168), (318, 134), (262, 118), (214, 100, 1), (190, 142), (140, 176),
                  (104, 192), (98, 236, 1)])
        a.paint(light(c, 0.12), dark(c, 0.12))
        a.stroke([(212, 100), (196, 64), (204, 30)], 5, dark(c, 0.4))
        shine(a, [(252, 56), (300, 70), (334, 104)], c)

    @staticmethod
    def short_back(a, c):
        Hair.messy_back(a, c)

    @staticmethod
    def short_front(a, c):
        a.smooth([(76, 216), (74, 126), (122, 52), (206, 22), (290, 30), (356, 80), (388, 150), (386, 220), (364, 222, 1), (352, 158), (322, 142), (296, 152, 1), (270, 134), (240, 150, 1), (212, 132),
                  (182, 152, 1), (156, 138), (116, 160), (98, 224, 1)])
        a.paint(light(c, 0.12), dark(c, 0.12))
        shine(a, [(140, 92), (184, 68), (232, 64)], c)

    @staticmethod
    def long_back(a, c):
        a.smooth([(76, 190), (96, 84), (180, 26), (280, 26), (364, 84), (386, 190), (396, 330), (404, 450), (372, 474), (330, 458), (300, 470), (160, 470), (130, 458), (88, 474), (56, 450), (66, 330)])
        a.paint(dark(c, 0.12), dark(c, 0.35))
        for x in (92, 118, 344, 370):
            a.stroke([(x, 300), (x - 4, 440)], 4, dark(c, 0.5), 0.6)

    @staticmethod
    def long_front(a, c):
        a.smooth([(74, 250), (72, 130), (120, 50), (206, 18), (296, 26), (364, 84), (390, 160), (388, 252), (362, 258, 1), (352, 190), (318, 150), (276, 124), (236, 84, 1), (206, 132), (152, 172), (112, 200),
                  (100, 256, 1)])
        a.paint(light(c, 0.10), dark(c, 0.10))
        shine(a, [(126, 116), (160, 84), (204, 66)], c)
        shine(a, [(282, 74), (322, 96), (348, 132)], c)

    @staticmethod
    def twin_back(a, c):
        Hair.messy_back(a, c)
        for f in (lambda p: p, mir):
            a.smooth(f([(92, 176), (44, 170), (6, 232), (8, 330), (34, 400), (62, 418, 1), (72, 366), (92, 400, 1), (104, 300), (108, 220)]))
            a.paint(light(c, 0.05), dark(c, 0.2))
            a.stroke(f([(48, 214), (36, 290), (46, 360)]), 10, light(c, 0.5), 0.6)

    @staticmethod
    def twin_front(a, c):
        Hair.bangs(a, c)
        for s in (-1, 1):
            x = CX + s * 146
            for t in (-1, 1):
                a.smooth([(x, 172), (x + t * 34, 150), (x + t * 36, 194)])
                a.paint("#FF6B9D", "#E8457F", line=5)
            a.oval(x, 172, 9, 9)
            a.paint("#FFA3C2", line=4)

    @staticmethod
    def bangs(a, c):
        a.smooth([(76, 244), (72, 130), (118, 52), (206, 18), (294, 24), (360, 78), (390, 156), (386, 246), (362, 250, 1), (356, 184), (336, 196, 1), (318, 152), (290, 194, 1), (264, 146), (232, 196, 1),
                  (204, 146), (174, 194, 1), (148, 152), (126, 196, 1), (108, 184), (100, 250, 1)])
        a.paint(light(c, 0.12), dark(c, 0.12))
        shine(a, [(116, 122), (152, 84), (212, 64)], c)

    @staticmethod
    def bob_back(a, c):
        a.smooth([(72, 190), (94, 84), (180, 26), (280, 26), (366, 84), (388, 190), (402, 290), (386, 340), (340, 346), (120, 346), (74, 340), (58, 290)])
        a.paint(dark(c, 0.12), dark(c, 0.32))

    @staticmethod
    def bob_front(a, c):
        Hair.bangs(a, c)
        for f in (lambda p: p, mir):
            a.smooth(f([(76, 200), (98, 214), (104, 280), (96, 332), (68, 336), (58, 280)]))
            a.paint(light(c, 0.08), dark(c, 0.15))

    @staticmethod
    def bun_back(a, c):
        for s in (-1, 1):
            a.oval(CX + s * 104, 44, 52, 50)
            a.paint(light(c, 0.10), dark(c, 0.15))
            a.stroke([(CX + s * 104 - 26, 36), (CX + s * 104, 24), (CX + s * 104 + 20, 32)], 9, light(c, 0.55), 0.7)
        Hair.messy_back(a, c)

    @staticmethod
    def bun_front(a, c):
        Hair.long_front(a, c)
        for s in (-1, 1):
            a.stroke([(CX + s * 74, 72), (CX + s * 128, 84)], 18, a.ink)
            a.stroke([(CX + s * 74, 72), (CX + s * 128, 84)], 8, "#FFD93B")


# ------------------------------------------------------------------ mặt
def eye(a, s, q, mood):
    x, y = CX + s * 66, 222
    c = q["eye"]
    if mood == "happy":
        a.stroke([(x - 32, y + 10), (x, y - 20), (x + 32, y + 10)], 11, a.ink, t=0.9)
        for k in (0, 1):
            if q.get("girl"):
                a.stroke([(x + s * (26 - k * 8), y + 2 - k * 8), (x + s * (40 - k * 6), y - 8 - k * 9)], 6, a.ink)
        return
    if mood == "hurt":
        a.stroke([(x - s * 26, y - 20), (x + s * 14, y + 2)], 11, a.ink)
        a.stroke([(x + s * 14, y + 2), (x - s * 26, y + 22)], 11, a.ink)
        return
    ry = 42 if mood == "normal" else 40

    def ball():
        a.oval(x, y, 33, ry)
    ball()
    a.paint("#FFFFFF", line=6)
    with a.clip(ball):
        a.oval(x - s * 3, y + 4, 27, ry - 4)
        a.paint(dark(c, 0.45), c, line=0)
        a.oval(x - s * 3, y + 24, 20, 17)
        a.paint(light(c, 0.55), line=0, a=0.75)
        a.oval(x - s * 3, y + 2, 13, 18)
        a.paint("#1E1026", line=0)
        a.oval(x - 11, y - 15, 11, 13)
        a.paint("#FFFFFF", line=0)
        a.oval(x + 10, y + 17, 6, 7)
        a.paint("#FFFFFF", line=0)
        a.rect(x - 40, y - ry - 6, 80, 15)
        a.paint("#4A2F63", line=0, a=0.35)
        if mood == "cry":
            a.oval(x, y + 36, 34, 14)
            a.paint("#8FD9FF", line=0, a=0.85)
    a.stroke([(x - 35, y - 12), (x - 18, y - ry + 1), (x + 4, y - ry - 3), (x + 24, y - ry + 6), (x + 36, y - 12)], 11, a.ink)
    if q.get("girl"):
        a.stroke([(x + s * 30, y - 24), (x + s * 44, y - 36)], 7, a.ink)
        a.stroke([(x + s * 34, y - 12), (x + s * 50, y - 18)], 6, a.ink)


def face(a, q, mood):
    head = lambda: a.smooth([(84, 176), (106, 90), (230, 52), (354, 90), (376, 176), (366, 250), (318, 308), (230, 334), (142, 308), (94, 250)])      # noqa: E731
    for s in (-1, 1):
        a.oval(CX + s * 148, 226, 24, 30)
        a.paint(SKIN, dark(SKIN, 0.1))
        a.oval(CX + s * 150, 228, 11, 16)
        a.paint("#F5B499", line=0)
    head()
    a.paint(light(SKIN, 0.25), SKIN)
    with a.clip(head):
        a.smooth([(70, 60), (390, 60), (390, 176), (330, 172), (230, 192), (130, 172), (70, 176)])
        a.paint("#EFA98A", line=0, a=0.38)
        for s in (-1, 1):
            a.glow(CX + s * 104, 272, 38, "#FF7C8E", 0.75, 0.5)
            for k in range(3):
                a.stroke([(CX + s * 104 - 12 + k * 11, 266), (CX + s * 104 - 17 + k * 11, 278)], 3.5, "#F0607A", 0.7)
    for s in (-1, 1):
        eye(a, s, q, mood)
        b = {"normal": (0, -2), "happy": (-12, -10), "hurt": (4, 14), "cry": (0, -20)}[mood]
        a.stroke([(CX + s * 40, 160 + b[0] + (b[1] if mood in ("hurt",) else 0) - (0 if mood != "cry" else 12)), (CX + s * 66, 150 + b[0] + b[1] * 0.3),
                  (CX + s * 94, 160 + b[0] - (b[1] * 0.6 if mood == "cry" else 0) * -1)], 8, dark(q["hair"], 0.35))
    a.stroke([(CX - 3, 252), (CX + 4, 256)], 5, "#D9826A")
    m = CX
    if mood == "normal":
        a.stroke([(m - 22, 276), (m, 290), (m + 22, 276)], 8, a.ink, t=0.9)
    elif mood == "happy":
        def mouth():
            a.smooth([(m - 38, 268, 1), (m, 276), (m + 38, 268, 1), (m + 24, 304), (m, 314), (m - 24, 304)])
        mouth()
        a.paint("#8E2340", line=7)
        with a.clip(mouth):
            a.oval(m, 312, 24, 16)
            a.paint("#FF7D8E", line=0)
            a.rect(m - 30, 264, 60, 14, 4)
            a.paint("#FFFFFF", line=0)
        mouth()
        a.paint(None, line=7)
    elif mood == "hurt":
        a.smooth([(m - 26, 296), (m - 10, 276), (m + 10, 276), (m + 26, 296), (m + 10, 306), (m - 10, 306)])
        a.paint("#8E2340", line=7)
        a.c.save()
        a.c.translate(330, 118)
        a.c.rotate(0.35)
        a.rect(-32, -12, 64, 24, 11)
        a.paint("#FFD9A8", line=5)
        a.rect(-11, -12, 22, 24, 2)
        a.paint("#F6B97C", line=0)
        a.c.restore()
    else:
        a.stroke([(m - 26, 298), (m - 13, 284), (m, 294), (m + 13, 284), (m + 26, 298)], 8, a.ink)
        for s in (-1, 1):
            a.smooth([(CX + s * 56, 256), (CX + s * 84, 256), (CX + s * 92, 312), (CX + s * 84, 356), (CX + s * 60, 352), (CX + s * 54, 306)])
            a.paint("#BDEBFF", "#6CC8FA", line=5, ink="#3B8FD0")
            a.stroke([(CX + s * 66, 274), (CX + s * 70, 320)], 6, "#FFFFFF", 0.8)


def glasses(a, mood):
    for s in (-1, 1):
        a.oval(CX + s * 66, 224, 48, 48)
        a.paint("#DDF3FF", line=8, a=0.22, ink="#2B2B45")
        a.stroke([(CX + s * 114, 216), (CX + s * 142, 210)], 7, "#2B2B45")
    a.stroke([(CX - 18, 220), (CX, 214), (CX + 18, 220)], 7, "#2B2B45")
    for s in (-1, 1):
        a.stroke([(CX + s * 66 - 28, 206), (CX + s * 66 - 14, 192)], 7, "#FFFFFF", 0.9)


def headphones(a, c):
    a.stroke([(76, 206), (92, 86), (230, 6), (368, 86), (384, 206)], 34)
    a.stroke([(76, 206), (92, 86), (230, 6), (368, 86), (384, 206)], 20, c)
    a.stroke([(110, 74), (160, 36), (214, 20)], 6, "#FFFFFF", 0.7)
    for s in (-1, 1):
        a.rect(CX + s * 160 - 27, 178, 54, 92, 24)
        a.paint(light(c, 0.2), dark(c, 0.2))
        a.rect(CX + s * 160 - 12, 196, 24, 56, 12)
        a.paint("#FFFFFF", light(c, 0.6), line=5)


PEOPLE = [
    dict(name="Tí", hairdo="messy", hair="#3A3050", eye="#4A7BD9", wear="hoodie", top="#3F8CFF", pants="#34406B", shoe="#FF5C5C"),
    dict(name="Mai", hairdo="long", hair="#2E2740", eye="#8A5A3C", wear="aodai", top="#FFFFFF", trim="#F48FB1", pants="#F3EEFB", shoe="#F48FB1", girl=True),
    dict(name="Đạt", hairdo="spiky", hair="#7A4A2E", eye="#3FA66B", wear="star", top="#E5313F", pants="#FFFFFF", shoe="#2F3654", short=True),
    dict(name="Bông", hairdo="twin", hair="#E8894A", eye="#D9588F", wear="dress", top="#FF9CC4", pants="#FFFFFF", shoe="#E8457F", girl=True, bare=True, short=True),
    dict(name="Khoa", hairdo="side", hair="#2F3A55", eye="#5A6BC9", wear="uniform", top="#FFFFFF", trim="#3B6FE0", pants="#2F3A66", shoe="#3A2F45", glasses=True),
    dict(name="Ngân", hairdo="bob", hair="#6A4AA8", eye="#8B5CF6", wear="sailor", top="#FFFFFF", trim="#3E5BC4", skirt="#3E5BC4", pants="#FFFFFF", shoe="#6B3F2A", girl=True, bare=True),
    dict(name="Tám", hairdo="short", hair="#35281F", eye="#7A4A2E", wear="baba", top="#8A5A38", pants="#2B2226", shoe="#5A3A28"),
    dict(name="Vy", hairdo="bun", hair="#4A2F2A", eye="#2FA39A", wear="overall", top="#FFF3D6", trim="#FF9F5A", pants="#2FB3A3", shoe="#FFD24A", girl=True),
    dict(name="Đương", hairdo="side", hair="#2A2433", eye="#7A4A2E", wear="varsity", letter="Đ", top="#2F6BE0", sleeve="#F4F6FF", trim="#FFC22E", pants="#2B3252", shoe="#2F6BE0"),
    dict(name="Phúc", hairdo="messy", hair="#4A3024", eye="#5B4632", wear="varsity", letter="P", top="#F0532D", sleeve="#FFF3E0", trim="#2E3A66", pants="#54607E", shoe="#F0532D", phones="#22B8A6"),
]
MOODS = ("normal", "happy", "hurt", "cry")


def person(q, mood):
    a = Art(W, H, 2, line=8)
    a.c.translate(0, 14)
    getattr(Hair, q["hairdo"] + "_back")(a, q["hair"])
    up = mood in ("happy", "hurt")
    if not up:
        for s in (-1, 1):
            arm(a, q, s, "normal")
    legs(a, q, mood)
    if q.get("bare") or q["wear"] == "aodai":
        skirt(a, q)
    if up:
        for s in (-1, 1):
            arm(a, q, s, mood)
    torso(a, q)
    face(a, q, mood)
    if q.get("glasses"):
        glasses(a, mood)
    getattr(Hair, q["hairdo"] + "_front")(a, q["hair"])
    if q.get("phones"):
        headphones(a, q["phones"])
    return sticker(a.image(), 24, 18)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    pick = [int(x) for x in sys.argv[1:]] or range(len(PEOPLE))
    for i in pick:
        for mood in MOODS:
            im = person(PEOPLE[i], mood)
            im.resize((im.width * 2 // 5, im.height * 2 // 5), Image.LANCZOS).save(os.path.join(OUT, f"p{i}_{mood}.png"))
    print(len(pick) * 4, "hình nhân vật")
