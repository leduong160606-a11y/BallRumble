"""Bộ cọ vẽ vector dùng chung cho nhân vật, bi và biểu tượng (dựa trên cairo)."""
import math

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageFilter

INK = "#3B2340"


def rgb(h, k=1.0):
    return tuple(max(0, min(1, int(h[i:i + 2], 16) / 255 * k)) for i in (1, 3, 5))


def blend(a, b, t):
    x, y = rgb(a), rgb(b)
    return "#" + "".join(f"{round((p + (q - p) * t) * 255):02X}" for p, q in zip(x, y))


def dark(c, k=0.25):
    return blend(c, "#3A1D4D", k)


def light(c, k=0.3):
    return blend(c, "#FFFFFF", k)


class Art:
    """Một tờ giấy vẽ. Mọi nét đều có viền mực; clip() để tô bóng bên trong hình vừa vẽ."""

    def __init__(self, w, h, scale=2, ink=INK, line=7):
        self.w, self.h, self.k, self.ink, self.line = w, h, scale, ink, line
        self.s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * scale, h * scale)
        self.c = c = cairo.Context(self.s)
        c.scale(scale, scale)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)

    # ---- đường nét
    def smooth(self, pts, closed=True, t=0.5):
        """Đường cong mềm đi qua các điểm (Catmull–Rom). Điểm có phần tử thứ ba = 1 là góc nhọn."""
        n, c = len(pts), self.c
        P = [(p[0], p[1]) for p in pts]
        sharp = [len(p) > 2 and p[2] for p in pts]
        c.move_to(*P[0])
        for i in range(n if closed else n - 1):
            a, b = P[i], P[(i + 1) % n]
            z = P[i - 1] if closed or i else a
            d = P[(i + 2) % n] if closed or i + 2 < n else b
            k = t / 3 * 2
            c1 = a if sharp[i] else (a[0] + (b[0] - z[0]) * k / 2, a[1] + (b[1] - z[1]) * k / 2)
            c2 = b if sharp[(i + 1) % n] else (b[0] - (d[0] - a[0]) * k / 2, b[1] - (d[1] - a[1]) * k / 2)
            c.curve_to(*c1, *c2, *b)
        if closed:
            c.close_path()

    def oval(self, x, y, rx, ry, rot=0):
        c = self.c
        c.save()
        c.translate(x, y)
        c.rotate(math.radians(rot))
        c.scale(rx, ry)
        c.new_sub_path()
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()

    def rect(self, x, y, w, h, r=0):
        c = self.c
        r = min(r, w / 2, h / 2)
        c.new_sub_path()
        for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
            c.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
        c.close_path()

    def poly(self, pts):
        self.c.move_to(*pts[0])
        for p in pts[1:]:
            self.c.line_to(*p)
        self.c.close_path()

    # ---- tô
    def paint(self, fill=None, to=None, y0=None, y1=None, line=None, ink=None, a=1.0, keep=False):
        """Tô hình vừa vẽ: một màu, hoặc chuyển màu dọc từ fill sang to; sau đó đi viền."""
        c = self.c
        if fill:
            if to:
                x_, t_, _, b_ = c.path_extents()
                g = cairo.LinearGradient(0, t_ if y0 is None else y0, 0, b_ if y1 is None else y1)
                g.add_color_stop_rgba(0, *rgb(fill), a)
                g.add_color_stop_rgba(1, *rgb(to), a)
                c.set_source(g)
            else:
                c.set_source_rgba(*rgb(fill), a)
            c.fill_preserve()
        w = self.line if line is None else line
        if w:
            c.set_source_rgba(*rgb(ink or self.ink), 1)
            c.set_line_width(w)
            c.stroke_preserve()
        if not keep:
            c.new_path()

    def glow(self, x, y, r, color, a=1.0, mid=0.4):
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        for p, k in ((0, 1), (mid, 0.45), (1, 0)):
            g.add_color_stop_rgba(p, *rgb(color), a * k)
        self.c.set_source(g)
        self.c.arc(x, y, r, 0, 7)
        self.c.fill()

    def clip(self, make):
        """with-khối: chỉ vẽ bên trong hình do hàm make() tạo ra."""
        art = self

        class K:
            def __enter__(s):
                art.c.save()
                art.c.new_path()
                make()
                art.c.clip()

            def __exit__(s, *_):
                art.c.restore()
                art.c.new_path()
        return K()

    def stroke(self, pts, w, color=None, a=1.0, t=0.5):
        c = self.c
        if len(pts) == 2:
            c.move_to(*pts[0])
            c.line_to(*pts[1])
        else:
            self.smooth(pts, False, t)
        c.set_source_rgba(*rgb(color or self.ink), a)
        c.set_line_width(w)
        c.stroke()

    # ---- xuất ảnh
    def image(self) -> Image.Image:
        b = np.frombuffer(self.s.get_data(), "u1").reshape(self.h * self.k, self.w * self.k, 4).astype(float)
        al = b[..., 3:4]
        col = np.where(al > 0, b[..., :3] * 255 / np.maximum(al, 1), 0)[..., ::-1]
        return Image.fromarray(np.concatenate([np.clip(col, 0, 255), al], -1).astype("u1"), "RGBA")


def sticker(im, border=11, shadow=10, color=(255, 255, 255)):
    """Thêm viền trắng dày và bóng đổ mềm cho giống nhãn dán."""
    pad = border + shadow * 2
    big = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2))
    big.alpha_composite(im, (pad, pad))
    a = np.asarray(big.getchannel("A"), float)
    m = Image.fromarray((np.clip(a, 0, 255)).astype("u1"))
    q = 4                                                # nong viền bằng cách làm mờ nhiều lần rồi cắt ngưỡng cho tròn đều
    small = m.resize((m.width // 2, m.height // 2), Image.BOX)
    r = border / 2
    yy, xx = np.mgrid[-int(r):int(r) + 1, -int(r):int(r) + 1]
    disk = [(x, y) for x, y in zip(xx.ravel(), yy.ravel()) if x * x + y * y <= r * r + 0.5]
    s = np.asarray(small)
    out = np.zeros_like(s)
    for x, y in disk[::1]:
        out = np.maximum(out, np.roll(np.roll(s, x, 1), y, 0))
    ring = Image.fromarray(out).resize(m.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(1.0))
    base = Image.new("RGBA", big.size)
    sh = Image.new("RGBA", big.size, (30, 20, 60, 0))
    sh.putalpha(ring.filter(ImageFilter.GaussianBlur(shadow * 0.7)).point(lambda v: int(v * 0.38)))
    base.alpha_composite(sh, (0, 0))
    base = Image.fromarray(np.roll(np.asarray(base), int(shadow * 0.8), 0))
    w = Image.new("RGBA", big.size, color + (255,))
    w.putalpha(ring)
    base.alpha_composite(w)
    base.alpha_composite(big)
    return base
