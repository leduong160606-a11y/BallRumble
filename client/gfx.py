"""Cửa sổ, hình, chữ và nút bấm. Mọi tọa độ dùng khung 1280×720 rồi phóng theo cửa sổ, nên màn hình nào cũng nét."""

from __future__ import annotations

import io
import math
import os
import zipfile

import pygame as pg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = zipfile.ZipFile(os.path.join(ROOT, "assets.zip"))      # mọi hình, chữ, âm thanh nằm gọn trong một file
FILES = PACK.namelist()
W, H = 1280, 720
INK = "#2D1652"
STYLES = {                                               # màu trên, màu dưới, màu gờ
    "green": ("#8BEA72", "#3DBB4C", "#1F7D3A"), "blue": ("#74C4FF", "#3283EA", "#1D51A8"), "yellow": ("#FFE57A", "#FFB01E", "#B86A08"),
    "pink": ("#FF9CC8", "#F0508F", "#A3225A"), "purple": ("#B79CFF", "#7A4CE0", "#43249A"), "red": ("#FF8A8A", "#E0304A", "#8E1030"),
    "gray": ("#D3DAEC", "#A3AECB", "#69749A"), "white": ("#FFFFFF", "#E3EBFA", "#9FB0D4"), "dark": ("#4A5FA0", "#2A3A70", "#17224A"),
}


def rgb(c):
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)) if isinstance(c, str) else c


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def pop(t):
    """0 -> 1, vọt lố một chút rồi về: dùng cho mọi thứ bật ra."""
    t = max(0.0, min(1.0, t))
    return 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2


def asset(name):
    """Đọc một file trong assets.zip, ví dụ asset("art/box.png")."""
    return io.BytesIO(PACK.read(name))


class Gfx:
    def __init__(self, size=(1280, 720), full=False):
        self.raw, self.cache, self.fonts = {}, {}, {}
        self.shake_x = self.shake_y = 0.0
        self.mouse, self.held = (0, 0), False
        self.press = self.release = None                 # vị trí nhấn, thả chuột trong khung hình này
        self.press_at = None
        self.enabled = True                              # tắt khi có cửa sổ khác đè lên
        self.focus = None
        self.keys, self.typed, self.wheel = [], "", 0
        self.hand = False
        self.on_click = lambda: None
        self.set_mode(size, full)

    # ------------------------------------------------------------ cửa sổ
    def set_mode(self, size, full=False):
        self.full = full
        self.screen = pg.display.set_mode((0, 0) if full else size, pg.FULLSCREEN if full else pg.RESIZABLE)
        self.resized()

    def resized(self):
        self.screen = pg.display.get_surface()
        w, h = self.screen.get_size()
        self.k = max(0.3, min(w / W, h / H))
        self.ox, self.oy = (w - W * self.k) / 2, (h - H * self.k) / 2
        self.cache.clear()
        self.fonts.clear()

    def xy(self, x, y):
        return self.ox + (x + self.shake_x) * self.k, self.oy + (y + self.shake_y) * self.k

    def logical(self, pos):
        return (pos[0] - self.ox) / self.k, (pos[1] - self.oy) / self.k

    def begin(self, events):
        self.press = self.release = None
        self.keys, self.typed, self.wheel, self.hand = [], "", 0, False
        for e in events:
            if e.type == pg.MOUSEMOTION:
                self.mouse = self.logical(e.pos)
            elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
                self.mouse = self.press = self.press_at = self.logical(e.pos)
                self.held = True
            elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
                self.mouse = self.release = self.logical(e.pos)
                self.held = False
            elif e.type == pg.KEYDOWN:
                self.keys.append((e.key, e.mod))
            elif e.type == pg.TEXTINPUT:
                self.typed += e.text
            elif e.type == pg.MOUSEWHEEL:
                self.wheel += e.y
            elif e.type in (pg.VIDEORESIZE, pg.WINDOWSIZECHANGED):
                self.resized()

    def key(self, *codes):
        return self.enabled and any(k in codes for k, _ in self.keys)

    def _keep(self, key, make):
        s = self.cache.get(key)
        if s is None:
            if len(self.cache) > 2600:
                self.cache.clear()
            s = self.cache[key] = make()
        return s

    # ------------------------------------------------------------ hình
    def image(self, name):
        if name not in self.raw:
            path = "art/" + (name if "." in name else name + ".webp")
            im = pg.image.load(asset(path), path)
            self.raw[name] = im.convert() if name.endswith(".jpg") else im.convert_alpha()
        return self.raw[name]

    def scaled(self, name, w, flip=False):
        n = max(1, round(w * self.k))

        def make():
            im = self.image(name)
            s = pg.transform.smoothscale(im, (n, max(1, round(n * im.get_height() / im.get_width()))))
            return pg.transform.flip(s, True, False) if flip else s
        return self._keep((name, n, flip), make)

    def img(self, name, x, y, w, rot=0.0, alpha=1.0, sx=1.0, sy=1.0, flip=False):
        """Vẽ hình có tâm tại (x, y). rot tính bằng độ, ngược chiều kim đồng hồ."""
        s = self.scaled(name, w, flip)
        if abs(sx - 1) > 0.004 or abs(sy - 1) > 0.004:
            s = pg.transform.smoothscale(s, (max(1, round(s.get_width() * sx)), max(1, round(s.get_height() * sy))))
        if rot:
            s = pg.transform.rotozoom(s, rot, 1.0)
        px, py = self.xy(x, y)
        self.blit(s, px - s.get_width() / 2, py - s.get_height() / 2, alpha)

    def blit(self, s, px, py, alpha=1.0, flags=0):
        if alpha <= 0.01:
            return
        if alpha < 0.995:
            s.set_alpha(int(alpha * 255))
            self.screen.blit(s, (px, py), special_flags=flags)
            s.set_alpha(255)
        else:
            self.screen.blit(s, (px, py), special_flags=flags)

    def background(self, name="sky.jpg"):
        """Phủ kín cả cửa sổ, kể cả khi tỉ lệ màn hình khác 16:9."""
        size = self.screen.get_size()

        def make():
            im = self.image(name)
            k = max(size[0] / im.get_width(), size[1] / im.get_height())
            s = pg.transform.smoothscale(im, (math.ceil(im.get_width() * k), math.ceil(im.get_height() * k)))
            return s.subsurface(((s.get_width() - size[0]) // 2, (s.get_height() - size[1]) // 2, *size)).copy()
        self.screen.blit(self._keep(("bg", name, size), make), (0, 0))

    def ground(self, y=520):
        size = self.screen.get_size()
        w = max(size[0] / self.k, W) * 1.04
        h = w * self.image("ground").get_height() / self.image("ground").get_width()
        self.img("ground", W / 2, y + h / 2, w)
        px, py = self.xy(0, y + h - 3)
        if py < size[1]:
            pg.draw.rect(self.screen, (31, 79, 150), (0, py, size[0], size[1] - py))

    def dim(self, a=0.55, color="#120B2E"):
        size = self.screen.get_size()
        s = self._keep(("dim", size, color), lambda: pg.Surface(size))
        s.fill(rgb(color))
        s.set_alpha(int(a * 255))
        self.screen.blit(s, (0, 0))

    def glow(self, x, y, r, color, a=1.0):
        """Quầng sáng cộng màu; giữ sẵn theo cỡ và độ sáng nên vẽ hàng trăm cái vẫn nhanh."""
        n, lv = max(2, round(r * self.k / 3) * 3), max(0, min(12, round(a * 12)))
        if lv == 0:
            return

        def make():
            c, base = rgb(color), pg.Surface((64, 64))
            for i in range(32, 0, -1):
                q = (1 - i / 32) ** 1.9 * lv / 12
                pg.draw.circle(base, [int(v * q) for v in c], (32, 32), i)
            return pg.transform.smoothscale(base, (2 * n, 2 * n))
        px, py = self.xy(x, y)
        self.screen.blit(self._keep(("glow", n, color, lv), make), (px - n, py - n), special_flags=pg.BLEND_RGB_ADD)

    def disc(self, x, y, r, color, a=1.0, width=0.0):
        """Hình tròn hoặc vòng tròn mép mịn."""
        n, t, lv = max(2, round(r * self.k)), round(width * self.k * 2) / 2, round(max(0, min(1, a)) * 16)
        if lv == 0:
            return

        def make():
            q = 3 if n < 90 else 2
            s = pg.Surface((2 * n * q + 4 * q, 2 * n * q + 4 * q), pg.SRCALPHA)
            c = n * q + 2 * q
            s.fill((*rgb(color), 0))
            pg.draw.circle(s, (*rgb(color), 255), (c, c), n * q, max(1, round(t * q)) if width else 0)
            s = pg.transform.smoothscale(s, (2 * n + 4, 2 * n + 4))
            s.set_alpha(round(lv / 16 * 255))
            return s
        px, py = self.xy(x, y)
        self.screen.blit(self._keep(("disc", n, t, color, lv), make), (px - n - 2, py - n - 2))

    def line(self, x1, y1, x2, y2, w, color, a=1.0):
        """Đoạn thẳng dày, mép mịn, có thể trong suốt."""
        p, q = self.xy(x1, y1), self.xy(x2, y2)
        dx, dy = q[0] - p[0], q[1] - p[1]
        d = math.hypot(dx, dy) or 1
        nx, ny = -dy / d * w * self.k / 2, dx / d * w * self.k / 2
        pts = [(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)]
        self.shape(pts, color, a)

    def shape(self, pts, color, a=1.0):
        """Đa giác theo điểm ảnh màn hình."""
        c = rgb(color)
        if a >= 0.99:
            pg.draw.polygon(self.screen, c, pts)
            pg.draw.aalines(self.screen, c, True, pts)
            return
        x0, y0 = math.floor(min(p[0] for p in pts)) - 1, math.floor(min(p[1] for p in pts)) - 1
        x1, y1 = math.ceil(max(p[0] for p in pts)) + 1, math.ceil(max(p[1] for p in pts)) + 1
        s = pg.Surface((max(1, x1 - x0), max(1, y1 - y0)), pg.SRCALPHA)
        pg.draw.polygon(s, (*c, max(0, int(a * 255))), [(p[0] - x0, p[1] - y0) for p in pts])
        self.screen.blit(s, (x0, y0))

    # ------------------------------------------------------------ chữ
    def font(self, size, bold=True):
        n = max(6, round(size * self.k))
        key = (n, bold)
        if key not in self.fonts:
            self.fonts[key] = pg.font.Font(asset("fonts/bold.ttf" if bold else "fonts/text.ttf"), n)
        return self.fonts[key]

    def text_w(self, s, size, bold=True):
        return self.font(size, bold).size(s)[0] / self.k

    def fit(self, s, size, width, bold=True):
        """Cắt bớt chữ quá dài bằng dấu ba chấm."""
        if self.text_w(s, size, bold) <= width:
            return s
        while s and self.text_w(s + "…", size, bold) > width:
            s = s[:-1]
        return s + "…"

    def text(self, s, x, y, size=24, color="#FFFFFF", outline=None, ow=3.0, anchor="c", bold=True, alpha=1.0, zoom=1.0, rot=0.0):
        """anchor: c = giữa, l = trái, r = phải; y luôn là giữa dòng."""
        s = str(s)
        if not s:
            return

        def make():
            f = self.font(size, bold)
            top = f.render(s, True, rgb(color))
            if not outline:
                return top
            n = max(1, round(ow * self.k))
            under = f.render(s, True, rgb(outline))
            out = pg.Surface((top.get_width() + 2 * n, top.get_height() + 2 * n), pg.SRCALPHA)
            steps = 12 if n < 4 else 20
            for i in range(steps):
                t = 2 * math.pi * i / steps
                out.blit(under, (n + round(math.cos(t) * n), n + round(math.sin(t) * n)))
            out.blit(top, (n, n))
            return out
        t = self._keep(("t", s, size, color, outline, ow, bold), make)
        if zoom != 1.0 or rot:
            t = pg.transform.rotozoom(t, rot, max(0.02, zoom))
        px, py = self.xy(x, y)
        w, h = t.get_size()
        px -= {"c": w / 2, "l": 0, "r": w}[anchor]
        self.blit(t, round(px), round(py - h / 2 + size * self.k * 0.045), alpha)

    def wrap(self, s, size, width, bold=False):
        def make():
            out, cur = [], ""
            for word in s.split():
                trial = (cur + " " + word).strip()
                if self.text_w(trial, size, bold) > width and cur:
                    out.append(cur)
                    cur = word
                else:
                    cur = trial
            return out + [cur]
        return self._keep(("wrap", s, size, round(width), bold), make)

    def paragraph(self, s, x, y, size, width, color="#FFFFFF", anchor="c", gap=1.28, bold=False):
        for i, line in enumerate(self.wrap(s, size, width, bold)):
            self.text(line, x, y + i * size * gap, size, color, anchor=anchor, bold=bold)

    # ------------------------------------------------------------ khung, nút
    def panel(self, x, y, w, h, top, bottom=None, border=INK, bw=4.0, r=18.0, alpha=1.0, gloss=0.0):
        """Khung bo góc có viền và màu chuyển; (x, y) là góc trên bên trái."""
        n = (max(1, round(w * self.k)), max(1, round(h * self.k)))

        def make():
            q = 3 if max(n) < 420 else 2
            big = (n[0] * q, n[1] * q)
            rad = round(r * self.k * q)
            out = pg.Surface(big, pg.SRCALPHA)
            if border:
                out.fill((*rgb(border), 0))
                pg.draw.rect(out, rgb(border), (0, 0, *big), border_radius=rad)
            b = round(bw * self.k * q) if border else 0
            inner = pg.Rect(b, b, big[0] - 2 * b, big[1] - 2 * b)
            grad = pg.Surface((1, 2))
            grad.set_at((0, 0), rgb(top))
            grad.set_at((0, 1), rgb(bottom or top))
            grad = pg.transform.smoothscale(grad, (max(1, inner.w), max(1, inner.h))).convert_alpha()
            mask = pg.Surface(inner.size, pg.SRCALPHA)
            pg.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=max(0, rad - b))
            if gloss:
                shine = pg.Surface(inner.size, pg.SRCALPHA)
                pg.draw.rect(shine, (255, 255, 255, int(gloss * 255)), (inner.w * 0.02, inner.h * 0.05, inner.w * 0.96, inner.h * 0.40), border_radius=max(1, rad - b))
                grad.blit(shine, (0, 0))
            grad.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
            out.blit(grad, inner.topleft)
            return pg.transform.smoothscale(out, n)
        px, py = self.xy(x, y)
        self.blit(self._keep(("p", n, top, bottom, border, bw, r, gloss), make), round(px), round(py), alpha)

    def over(self, x, y, w, h):
        return self.enabled and x <= self.mouse[0] <= x + w and y <= self.mouse[1] <= y + h

    def hit(self, x, y, w, h):
        """Vừa bấm xong (nhấn và thả đều trong ô này)."""
        a = self.press_at
        ok = self.over(x, y, w, h)
        if ok:
            self.hand = True
        if ok and self.release and a and x <= a[0] <= x + w and y <= a[1] <= y + h:
            self.release = None                          # một lần bấm chỉ tính cho một nút
            self.on_click()
            return True
        return False

    def button(self, label, x, y, w, h, style="blue", size=None, icon=None, on=True, badge=False):
        """Nút nổi kiểu kẹo dẻo; rê chuột thì sáng lên, nhấn thì lún xuống."""
        a, b, lip = STYLES[style if on else "gray"]
        hover = on and self.over(x, y, w, h)
        down = hover and self.held and self.press_at and x <= self.press_at[0] <= x + w and y <= self.press_at[1] <= y + h
        d = min(7, h * 0.12)
        off = d if down else 0
        r = min(22, h * 0.34)
        self.panel(x, y + d, w, h, lip, lip, INK, 4, r)
        self.panel(x, y + off, w, h, a, b, INK, 4, r, gloss=0.34 if hover else 0.22)
        size = size or h * 0.42
        cy = y + h / 2 + off
        if icon:
            n = min(h * 0.74, 64) if w > h * 2.6 or not label else h * 0.6
            gap = 8 if w > h * 2.6 else 4
            total = n + (self.text_w(label, size) + gap if label else 0)
            self.img("ic_" + icon, x + w / 2 - total / 2 + n / 2, cy, n)
            self.text(label, x + w / 2 - total / 2 + n + gap, cy, size, "#FFFFFF", INK, 2.6, "l")
        else:
            self.text(label, x + w / 2, cy, size, "#FFFFFF", INK, 2.6)
        if badge:
            self.disc(x + w - 6, y + 6, 11, "#FFFFFF")
            self.disc(x + w - 6, y + 6, 8.5, "#FF3355")
        return self.hit(x, y, w, h) and on

    def field(self, key, value, x, y, w, h, hint="", secret=False, limit=40, size=None):
        """Ô nhập chữ. Trả về (nội dung mới, có bấm Enter không)."""
        focus = self.focus == key and self.enabled
        if self.enabled and self.press:
            inside = x <= self.press[0] <= x + w and y <= self.press[1] <= y + h
            if inside:
                self.focus = key
            elif focus:
                self.focus = None
        enter = False
        if focus:
            if self.typed:
                value = (value + self.typed.replace("\n", ""))[:limit]
            for k, mod in self.keys:
                if k == pg.K_BACKSPACE:
                    value = value[:-1]
                elif k in (pg.K_RETURN, pg.K_KP_ENTER):
                    enter = True
                elif k == pg.K_v and mod & pg.KMOD_CTRL and not secret:
                    try:
                        value = (value + pg.scrap.get_text().split("\n")[0].strip())[:limit]
                    except (pg.error, AttributeError):
                        pass
        self.panel(x, y, w, h, "#FFFFFF", "#EEF4FF", "#3D8BFF" if focus else "#7D8FC0", 3.5, 14)
        size = size or h * 0.44
        show = "•" * len(value) if secret else value
        while show and self.text_w(show, size, False) > w - 36:
            show = show[1:]
        if show:
            self.text(show, x + 16, y + h / 2, size, "#26305C", anchor="l", bold=False)
        elif not focus:
            self.text(hint, x + 16, y + h / 2, size, "#97A5CC", anchor="l", bold=False)
        if focus and pg.time.get_ticks() % 1000 < 550:
            cx = x + 18 + (self.text_w(show, size, False) if show else 0)
            self.line(cx, y + h * 0.24, cx, y + h * 0.76, 2.4, "#3D8BFF")
        return value, enter

    def bar(self, x, y, w, h, k, top, bottom, back="#1B2650", bw=3.0):
        self.panel(x, y, w, h, back, back, INK, bw, h / 2)
        k = max(0.0, min(1.0, k))
        iw = (w - 2 * bw) * k
        if iw > 3:
            self.panel(x + bw, y + bw, round(max(iw, 4) / 2) * 2, h - 2 * bw, top, bottom, None, 0, min(iw, h - 2 * bw) / 2, gloss=0.3)

    def pill(self, icon, value, x, y, w=150, h=42):
        """Ô đếm xu, ngọc."""
        self.panel(x, y, w, h, "#22306A", "#17224A", INK, 3.5, h / 2)
        self.img("ic_" + icon, x + 18, y + h / 2, h * 1.25)
        self.text(f"{value:,}".replace(",", "."), x + w / 2 + 16, y + h / 2, h * 0.5, "#FFFFFF")


class Sound:
    """Âm thanh; máy không có loa thì im lặng bỏ qua."""

    def __init__(self, volume=0.7, music=0.45):
        self.ok, self.bank, self.last = False, {}, {}
        self.volume, self.music_vol, self.song, self.chan = volume, music, None, None
        try:
            pg.mixer.init(44100, -16, 2, 512)
            pg.mixer.set_num_channels(24)
            pg.mixer.set_reserved(1)
            for f in FILES:
                if f.startswith("sounds/") and f.endswith(".ogg"):
                    self.bank[f[7:-4]] = pg.mixer.Sound(asset(f))
            self.chan = pg.mixer.Channel(0)
            self.ok = True
        except (pg.error, OSError):
            pass

    def play(self, name, vol=1.0, gap=0.04):
        if not self.ok or name not in self.bank or self.volume <= 0:
            return
        now = pg.time.get_ticks() / 1000
        if now - self.last.get(name, -9) < gap:          # nhiều va chạm cùng lúc thì không kêu dồn
            return
        self.last[name] = now
        c = pg.mixer.find_channel()
        if c:
            c.set_volume(min(1.0, vol * self.volume))
            c.play(self.bank[name])

    def music(self, name):
        if self.ok and name != self.song:
            self.song = name
            self.chan.play(self.bank[name], loops=-1, fade_ms=600)
            self.apply()

    def apply(self):
        if self.ok:
            self.chan.set_volume(self.music_vol)
