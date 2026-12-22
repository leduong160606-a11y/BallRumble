"""Ứng dụng: đăng nhập, sảnh, cửa hàng, kho bi, phòng bạn bè và vòng lặp vẽ 60 hình/giây."""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import socket
import subprocess
import sys
import threading
import time
import unicodedata

import pygame as pg

from client.gfx import INK, ROOT, H, W, Gfx, Sound, asset, ease_out, pop
from client.match import Match
from client.net import NetClient, discover
from client.voice import Voice
from common import config as C

SETTINGS = C.data("settings.json")
SPLASH = 2.4                                             # số giây hiện logo nhà sáng tạo
PRACTICE, QUEUE = "practice", "queue"


def load_settings() -> dict:
    base = {"server": "auto", "name": "", "sessions": {}, "volume": 0.7, "music": 0.4, "voice": 0.9, "full": False, "mode": "1v1"}
    try:
        with open(SETTINGS, encoding="utf-8") as fh:
            base.update(json.load(fh))
    except (OSError, ValueError):
        pass
    if base["server"] not in ("auto", "solo"):
        base["server"] = "auto"
    return base


def scramble(name: str, password: str) -> str:
    """Băm mật khẩu ngay trên máy người chơi, nên mật khẩu thật không bao giờ đi qua mạng."""
    key = unicodedata.normalize("NFC", " ".join(name.split())).casefold()
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), ("ballrumble:" + key).encode("utf-8"), 100_000).hex()


class LocalServer:
    """Tự bật máy chủ trên chính máy này khi cần, và tắt theo khi đóng game."""

    def __init__(self):
        self.proc = None

    @staticmethod
    def alive(port=C.PORT) -> bool:
        try:
            socket.create_connection(("127.0.0.1", port), 0.25).close()
            return True
        except OSError:
            return False

    def ensure(self):
        if self.alive() or (self.proc and self.proc.poll() is None):
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with open(C.data("server.log"), "ab") as log:
            exe = sys.executable.replace("pythonw.exe", "python.exe")       # game mở bằng pythonw thì không có chỗ ghi nhật ký
            self.proc = subprocess.Popen([exe, "-u", "main.py", "server", "--child"], cwd=ROOT, stdin=subprocess.PIPE, stdout=log, stderr=log, creationflags=flags)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()


class App:
    def __init__(self, size=(1280, 720)):
        os.environ.setdefault("SDL_MOUSE_FOCUS_CLICKTHROUGH", "1")      # cú bấm đầu tiên vào cửa sổ cũng được tính
        pg.init()
        pg.display.set_caption(C.GAME_NAME)
        try:
            pg.display.set_icon(pg.image.load(asset("art/icon.webp"), "icon.webp"))
        except pg.error:
            pass
        self.cfg = load_settings()
        self.g = Gfx(size, self.cfg["full"])
        self.snd = Sound(self.cfg["volume"], self.cfg["music"])
        self.g.on_click = lambda: self.snd.play("click", 0.7, 0)
        self.net, self.local = NetClient(), LocalServer()
        self.voice = Voice(self.net.send_voice, self.cfg["voice"])
        self.net.on_voice = self.voice.hear
        self.clock, self.running = pg.time.Clock(), True
        self.scene, self.profile = "login", None
        self.tab, self.password, self.name, self.busy = "login", "", self.cfg["name"], ""
        self.pending = None                              # việc cần làm ngay khi nối được máy chủ
        self.key = ""                                    # máy chủ đang dùng, để nhớ đăng nhập theo từng máy chủ
        self.tried_lan = False
        self.toasts, self.question = [], None
        self.window = None                               # cửa sổ đang mở trong sảnh
        self.opening = None
        self.crowd = {"online": 0, "queue": {}}
        self.queued = None
        self.match = None
        self.next_game = None
        self.history, self.page = None, 0
        self.board, self.join_id, self.sel = None, "", None
        self.show_fps = self.hand = False
        self.fx_t = 0.0
        self.splash = time.perf_counter()
        self.splash_rung = False
        pg.key.start_text_input()
        pg.key.set_repeat(350, 35)
        self.snd.music("music_lobby")
        if self.cfg["sessions"].get(self.server_key()):
            self.connect({"how": "resume", "session": self.cfg["sessions"][self.server_key()]})

    # ------------------------------------------------------------ tiện ích
    def save(self):
        with open(SETTINGS, "w", encoding="utf-8") as fh:
            json.dump(self.cfg, fh, ensure_ascii=False, indent=1)

    def toast(self, text, good=False):
        self.toasts = [t for t in self.toasts if t[0] != text][-2:] + [(text, time.perf_counter(), good)]

    def ask(self, title, text, yes):
        self.question = (title, text, yes)

    def server_key(self) -> str:
        return self.cfg["server"]

    @property
    def is_host(self) -> bool:
        return os.path.exists(C.data(C.HOST_MARK))

    # ------------------------------------------------------------ kết nối
    def connect(self, auth: dict):
        """Không bắt người chơi chọn gì: máy chủ thì tự bật máy chủ, máy khác thì vào qua tên miền."""
        self.key, self.pending, self.busy, self.tried_lan = self.server_key(), auth, "Đang kết nối", False
        if self.cfg["server"] == "solo" or self.is_host:
            self.local.ensure()
            self.net.connect("127.0.0.1", C.PORT, 10.0)
        else:
            self.net.connect(C.PUBLIC_SERVER, 443)

    def submit(self):
        name = " ".join(self.name.split())
        if len(name) < C.NAME_MIN:
            return self.toast(f"Tên cần ít nhất {C.NAME_MIN} ký tự")
        if len(self.password) < C.PASS_MIN:
            return self.toast(f"Mật khẩu cần ít nhất {C.PASS_MIN} ký tự")
        self.connect({"how": self.tab, "name": name, "password": scramble(name, self.password)})

    def try_lan(self, why):
        """Tên miền không vào được thì tìm máy chủ trong cùng Wi-Fi trước khi báo lỗi."""
        def job():
            found = discover()
            if found:
                self.net.connect(found[0]["host"], found[0]["port"])
            else:
                self.net.events.put({"type": "connect_failed", "text": why})
        threading.Thread(target=job, daemon=True).start()

    def play(self, how, mode):
        self.next_game = None
        self.window = None
        self.quick = (how, mode)
        self.net.send(type=how, mode=mode)

    # ------------------------------------------------------------ gói tin từ máy chủ
    def pump(self):
        while not self.net.events.empty():
            p = self.net.events.get()
            fn = getattr(self, "on_" + p["type"], None)
            if fn:
                fn(p)
            elif self.match:
                self.match.on(p)

    def on_welcome(self, p):
        if self.pending:
            self.busy = "Đang đăng nhập"
            self.net.send(type="auth", ver=C.VERSION, **self.pending)

    def on_auth_ok(self, p):
        self.cfg["sessions"][self.key] = p["session"]
        self.cfg["name"] = self.name = p["name"]
        self.password, self.busy, self.pending = "", "", None
        self.save()

    def on_auth_failed(self, p):
        self.busy, self.pending = "", None
        if p["how"] == "resume":
            self.cfg["sessions"].pop(self.key, None)
            self.save()
        self.net.close()
        self.toast(p["text"])

    def on_profile(self, p):
        first, self.profile = self.profile is None, p
        if self.scene == "login":
            self.scene = "lobby"
            self.fx_t = time.perf_counter()
            if first and p["matches"] == 0 and p["boxes"] == 0:
                self.window = "help"

    def on_connect_failed(self, p):
        if self.pending and not self.tried_lan and self.cfg["server"] == "auto" and not self.is_host:
            self.tried_lan = True
            return self.try_lan(p["text"])
        self.busy, self.pending = "", None
        self.toast(p["text"])

    def on_disconnected(self, p):
        self.back_to_login(p["text"])

    def on_kicked(self, p):
        self.cfg["sessions"].pop(self.key, None)
        self.save()
        self.net.close()
        self.back_to_login(p["text"])

    def on_logged_out(self, p):
        self.cfg["sessions"].pop(self.key, None)
        self.save()
        self.net.close()
        self.back_to_login("")

    def back_to_login(self, text):
        self.voice.close()
        self.scene, self.profile, self.match, self.window, self.opening, self.queued, self.busy, self.question = "login", None, None, None, None, None, "", None
        self.snd.music("music_lobby")
        if text:
            self.toast(text)

    def on_error(self, p):
        self.toast(p["text"])
        self.busy = ""
        if self.opening == "wait":
            self.opening = None

    def on_crowd(self, p):
        self.crowd = p

    def on_queued(self, p):
        self.queued = (p["mode"], time.perf_counter())

    def on_unqueued(self, p):
        self.queued = None

    def on_history(self, p):
        self.history = p

    def on_board(self, p):
        self.board = p["rows"]

    def on_claimed(self, p):
        self.snd.play("coin")
        self.toast("Nhận được " + " và ".join(s for s in (f"{p['coins']} xu" if p["coins"] else "", f"{p['gems']} ngọc" if p["gems"] else "") if s), True)

    def on_opened(self, p):
        self.opening = dict(balls=p["balls"], t=time.perf_counter(), i=0, rung=False)
        self.snd.play("roll")

    def on_room(self, p):
        if self.match is None or (self.match.room and self.match.room["id"] != p["id"]):       # vào phòng mới, hoặc sang trận khác của giải
            old, self.match = self.match, Match(self, getattr(self, "quick", None) if p["quick"] else None)
            if old:
                self.match.bubble, self.match.chat_open, self.match.chat_text = old.bubble, old.chat_open, old.chat_text
        if not p["quick"] and sum(not q["bot"] for q in p["players"]) > 1:
            self.voice.open_speaker()
        self.queued, self.window, self.opening, self.join_id = None, None, None, ""
        if p["phase"] == "lobby" and self.match.phase not in ("", "lobby"):
            self.match = Match(self)
            self.snd.music("music_lobby")
        self.match.on_room(p)
        if p["phase"] in ("bracket", "podium"):
            self.scene = "cup"
            self.cup = p
            if p["phase"] == "podium":
                self.snd.music("music_lobby")
                self.snd.play("win")
            else:
                self.snd.play("reveal")
        else:
            self.scene = "room" if p["phase"] == "lobby" else "match"

    def on_left(self, p):
        self.voice.close()                               # ra khỏi phòng là tắt mic
        self.scene, self.match, self.question = "lobby", None, None
        self.snd.music("music_lobby")
        self.fx_t = time.perf_counter()
        if self.next_game:
            self.play(*self.next_game)

    # ------------------------------------------------------------ khung hình
    def frame(self, events, dt):
        g = self.g
        for e in events:
            if e.type == pg.QUIT:
                friends = self.crowd["online"] > 1 or (self.match and sum(not q["bot"] for q in self.match.room.get("players", [])) > 1)
                if self.is_host and self.profile and friends and not self.question:
                    self.ask("Đóng game?", "Máy này là máy chủ. Đóng game thì bạn bè đang chơi cũng bị thoát.", self.quit)
                else:
                    self.running = False
        g.begin(events)
        self.pump()
        for k, _ in g.keys:
            if k == pg.K_F11:
                self.toggle_full()
            elif k == pg.K_F3:
                self.show_fps = not self.show_fps
        now = time.perf_counter()
        if self.splash:
            return self._splash(now - self.splash)
        modal = bool(self.question)
        g.enabled = not modal
        getattr(self, "scene_" + self.scene)(dt, now)
        g.enabled = True
        if self.question:
            self._question()
        self.toasts = [t for t in self.toasts if now - t[1] < 3.6]
        for i, (text, t, good) in enumerate(self.toasts):
            q = min(1, (now - t) * 6, (3.6 - now + t) * 4)
            w = round(g.text_w(text, 22) + 60)
            y = 70 + i * 56 - (1 - ease_out(q)) * 40
            g.panel(W / 2 - w / 2, y, w, 46, "#4BD675" if good else "#FF6B7F", "#28A04E" if good else "#D62F4C", INK, 4, 20, alpha=q)
            g.text(text, W / 2, y + 23, 22, "#FFFFFF", INK, 2, alpha=q)
        if self.show_fps:
            g.text(f"{self.clock.get_fps():.0f} hình/giây · {self.net.ping_ms:.0f} ms", W - 10, H - 12, 16, "#FFFFFF", INK, 2, "r")
        if g.hand != self.hand:
            self.hand = g.hand
            try:
                pg.mouse.set_cursor(pg.SYSTEM_CURSOR_HAND if g.hand else pg.SYSTEM_CURSOR_ARROW)
            except pg.error:
                pass

    def quit(self):
        self.running = False

    def toggle_full(self):
        self.cfg["full"] = not self.cfg["full"]
        self.g.set_mode((1280, 720), self.cfg["full"])
        self.save()

    def _splash(self, t):
        """Logo nhà sáng tạo MINGD bật ra rồi mờ dần; bấm chuột hoặc phím bất kỳ để bỏ qua."""
        g = self.g
        if not self.splash_rung:
            self.splash_rung = True
            self.snd.play("reveal2", 0.7)
        g.background()
        g.dim(0.78, "#1A1040")
        a = min(1.0, t * 4, (SPLASH - t) * 3)
        g.glow(W / 2, 330, 420, "#5B34C9", max(0.0, a) * 0.8)
        g.img("logo_mingd", W / 2, 330 + 5 * math.sin(t * 3), 520 * max(0.02, pop(t / 0.5)), alpha=max(0.0, a))
        g.text("giới thiệu", W / 2, 590, 28, "#C9B8FF", alpha=max(0.0, min(a, t * 2 - 1)))
        if t > SPLASH or g.release or g.keys:
            self.splash = None
            g.release = None

    def _question(self):
        g = self.g
        title, text, yes = self.question
        g.dim(0.5)
        g.panel(390, 240, 500, 240, "#FFFFFF", "#E3EBFA", INK, 5, 26)
        g.text(title, W / 2, 288, 36, "#33458A")
        g.paragraph(text, W / 2, 334, 21, 430, "#4A5890")
        if g.button("Đồng ý", 420, 400, 210, 54, "red", 25):
            self.question = None
            yes()
        elif g.button("Thôi", 650, 400, 210, 54, "gray", 25) or g.key(pg.K_ESCAPE):
            self.question = None

    # ------------------------------------------------------------ ĐĂNG NHẬP
    def scene_login(self, dt, now):
        g = self.g
        g.background()
        g.ground(560)
        for i, (n, x, w, r) in enumerate((("p1_normal", 110, 205, 4), ("p8_happy", 292, 222, -3), ("p9_happy", 988, 222, 3), ("p2_normal", 1170, 205, -4))):
            g.img(n, x, 520 - abs(math.sin(now * 2.6 + i)) * 12, w, r + 2 * math.sin(now * 2 + i))
        for i, (k, x, y) in enumerate((("ot", 118, 150), ("vetinh", 300, 230), ("rong", 985, 215), ("baotuyet", 1165, 145))):
            g.img("i_" + k, x, y + 14 * math.sin(now * 1.8 + i * 1.4), 130, 8 * math.sin(now + i))
        g.img("logo", W / 2, 142, 420 * (1 + 0.012 * math.sin(now * 2.4)))
        x, w = 420, 440
        g.panel(x, 276, w, 400, "#FFFFFF", "#E3EBFA", INK, 5, 28)
        for i, (k, t) in enumerate((("login", "Đăng nhập"), ("register", "Đăng ký"))):
            if g.button(t, x + 20 + i * 204, 290, 196, 44, "blue" if self.tab == k else "gray", 21):
                self.tab = k
        self.name, e1 = g.field("name", self.name, x + 20, 352, w - 40, 48, "Tên người chơi", limit=C.NAME_MAX)
        self.password, e2 = g.field("pass", self.password, x + 20, 410, w - 40, 48, "Mật khẩu (ít nhất 6 ký tự)", True, 64)
        if g.key(pg.K_TAB):
            g.focus = "pass" if g.focus == "name" else "name"
        solo = self.cfg["server"] == "solo"
        g.paragraph("Chơi một mình: không cần mạng, tài khoản chỉ lưu trên máy này." if solo else "Có mạng Internet là chơi được với bạn bè ở bất cứ đâu.", W / 2, 488, 18, 380, "#4A5890")
        if g.button("Chuyển sang chơi với bạn bè" if solo else "Không có mạng? Chơi một mình", x + 80, 544, 280, 38, "gray", 17) and not self.busy:
            self.cfg["server"] = "auto" if solo else "solo"
        label = self.busy + "." * (1 + int(now * 3) % 3) if self.busy else ("VÀO CHƠI" if self.tab == "login" else "TẠO TÀI KHOẢN")
        go = g.button(label, x + 70, 608, 300, 52, "green", 24, on=not self.busy)
        if (go or e1 or e2) and not self.busy:
            self.submit()

    # ------------------------------------------------------------ SẢNH
    def scene_lobby(self, dt, now):
        g, me = self.g, self.profile
        over = self.window or self.opening or self.queued
        g.enabled = g.enabled and not over
        g.background()
        g.ground(540)
        self._top(me)
        # máy quay bi bên trái
        hover = g.over(50, 130, 300, 440)
        g.img("machine", 200, 362, 306 * (1.03 if hover else 1), 1.6 * math.sin(now * 3) if hover else 0)
        price = "Miễn phí!" if me["free_boxes"] else f"{C.BOX_PRICE} xu"
        if g.button(f"MỞ HỘP · {price}", 62, 590, 276, 58, "pink", 23, badge=bool(me["free_boxes"])) or g.hit(50, 130, 300, 440):
            self.window = "shop"
        # nhân vật và bi yêu thích ở giữa
        q = min(1.0, (now - self.fx_t) / 0.5)
        y = 560 - (1 - pop(q)) * 60
        g.panel(500, 552, 280, 46, "#6CB4F7", "#2F6FE0", INK, 5, 23)
        g.img(f"p{me['look']}_{'happy' if math.sin(now * 0.7) > 0.75 else 'normal'}", 640, y - 176, 262, 0, 1, 1 - 0.012 * math.sin(now * 3), 1 + 0.012 * math.sin(now * 3))
        g.img(f"i_{me['favorite']}", 812, 260 + 12 * math.sin(now * 2.2), 150, 10 * math.sin(now * 1.3))
        if g.hit(520, 210, 240, 340):
            self.window = "look"
        g.text(me["name"], 640, 575, 27, "#FFFFFF", INK, 3.5)
        # bảng chơi bên phải
        g.panel(900, 120, 344, 452, "#FFFFFF", "#E3EBFA", INK, 5, 28)
        g.img("ic_swords", 954, 164, 56)
        g.text("VÀO TRẬN", 990, 164, 32, "#33458A", anchor="l")
        for i, (m, t) in enumerate(C.MODES.items()):
            if g.button(t, 920 + i * 103, 198, 98, 44, "yellow" if self.cfg["mode"] == m else "gray", 18):
                self.cfg["mode"] = m
        cup = self.cfg["mode"] == "cup"
        if cup:
            g.img("ic_cup", 950, 285, 56)
            g.paragraph("4 người. Vô địch thêm 200 xu và 1 hộp bi nếu có từ 2 người thật", 1100, 266, 16, 236, "#4A5890")
        elif g.button("CHƠI NHANH", 920, 252, 304, 66, "green", 32):
            self.play(QUEUE, self.cfg["mode"])
        if g.button("Tạo giải, lấy mã" if cup else "Tạo phòng, lấy mã", 920, 332, 304, 54, "green" if cup else "purple", 24, "friends"):
            self.net.send(type="create", mode=self.cfg["mode"])
        self.join_id, enter = g.field("join", self.join_id, 920, 402, 184, 52, "Nhập mã", limit=4, size=25)
        self.join_id = "".join(c for c in self.join_id if c.isdigit())
        if (g.button("Vào", 1114, 402, 110, 48, "yellow", 24) or enter) and self.join_id:
            if len(self.join_id) == 4:
                self.net.send(type="join", id=int(self.join_id))
            else:
                self.toast("Mã phòng có 4 số")
        if g.button("Đấu giải với máy" if cup else "Đấu với máy", 920, 474, 304, 54, "blue", 24, "bot"):
            self.play(PRACTICE, self.cfg["mode"])
        g.disc(1010, 556, 5, "#3DBB4C")
        g.text(f"{max(1, self.crowd['online'])} người đang online", 1022, 555, 16, "#4A5890", anchor="l", bold=False)
        # hàng nút dưới
        for i, (k, t, ic, badge) in enumerate((("bag", "Kho bi", "bag", False), ("look", "Nhân vật", "star", False), ("tasks", "Nhiệm vụ", "tasks", self._claimable()), ("board", "Xếp hạng", "cup", False), ("history", "Lịch sử", "history", False), ("finish", "Kết liễu", "shop", False),
                                               ("settings", "Cài đặt", "gear", False))):
            if g.button(t, 354 + i * 129, 626, 123, 60, "dark", 16, ic, badge=badge):
                self.window = k
                if k == "board":
                    self.board = None
                    self.net.send(type="board")
                elif k == "history":
                    self.history, self.page = None, 0
                    self.net.send(type="history")
        g.enabled = not self.question
        if self.opening:
            self._opening(now)
        elif self.queued:
            self._queue(now)
        elif self.window:
            self._window(now)

    def _top(self, me):
        g = self.g
        g.panel(16, 12, 296, 62, "#4A5FA0", "#2A3A70", INK, 4, 22)
        g.panel(22, 17, 52, 52, "#BDE8FF", "#6CB4F7", INK, 3, 16)
        self._face(me["look"], 48, 43, 44)
        g.text(g.fit(me["name"], 20, 160), 84, 31, 20, "#FFFFFF", anchor="l")
        need = C.xp_need(me["level"])
        g.bar(84, 44, 170, 20, me["xp"] / need, "#FFE57A", "#FFB01E", bw=2.5)
        g.text(f"{me['xp']}/{need}", 169, 54, 14, "#FFFFFF", INK, 1.5)
        g.disc(284, 43, 21, INK)
        g.disc(284, 43, 17.5, "#7A4CE0")
        g.text(me["level"], 284, 43, 22, "#FFFFFF", INK, 2)
        g.pill("cup", me["trophies"], 760, 22, 140)
        g.pill("gem", me["gems"], 922, 22, 140)
        g.pill("coin", me["coins"], 1084, 22, 170)

    def _face(self, look, x, y, n):
        """Ảnh đại diện: cắt phần đầu của nhân vật."""
        g = self.g
        px = max(1, round(n * g.k))

        def make():
            im = g.image(f"p{look}_normal")
            w = im.get_width()
            s = pg.transform.smoothscale(im.subsurface((int(w * 0.11), int(w * 0.05), int(w * 0.78), int(w * 0.78))), (px, px))
            m = pg.Surface((px * 3, px * 3), pg.SRCALPHA)
            pg.draw.rect(m, (255, 255, 255, 255), m.get_rect(), border_radius=px)
            s.blit(pg.transform.smoothscale(m, (px, px)), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
            return s
        a, b = g.xy(x - n / 2, y - n / 2)
        g.screen.blit(g._keep(("face", look, px), make), (a, b))

    def _claimable(self) -> bool:
        p = self.profile
        gift = p["gifts"] < len(C.GIFTS) and self._online() >= C.GIFTS[p["gifts"]][0] * 60
        return not p["claimed"] or gift or any(not done and n >= C.QUESTS[q]["goal"] for q, (n, done) in p["quests"].items())

    def _online(self) -> float:
        return self.profile["online"]

    def _queue(self, now):
        g = self.g
        mode, t = self.queued
        g.dim(0.82)
        for i in range(6):
            a = now * 2.6 + i * math.pi / 3
            g.img("i_" + ("ot", "nuocda", "set", "rau", "rong", "hoden")[i], W / 2 + math.cos(a) * 130, 290 + math.sin(a) * 130, 92)
        g.text(f"{int(now - t)}", W / 2, 290, 76, "#FFFFFF", INK, 6)
        g.text("Đang tìm đối thủ " + ("1 đấu 1" if mode == "1v1" else "2 đấu 2"), W / 2, 478, 34, "#FFE14D", INK, 4)
        g.text(f"Chờ quá {C.QUEUE_BOT_AFTER:.0f} giây sẽ ghép với máy", W / 2, 518, 21, "#FFFFFF", INK, 2.5)
        if g.button("Hủy", W / 2 - 100, 560, 200, 56, "red", 26) or g.key(pg.K_ESCAPE):
            self.net.send(type="unqueue")
            self.queued = None

    # ------------------------------------------------------------ các cửa sổ trong sảnh
    TITLES = {"shop": "Máy quay bi", "bag": "Kho bi", "look": "Chọn nhân vật", "tasks": "Nhiệm vụ và quà", "board": "Bảng xếp hạng", "history": "Lịch sử đấu", "finish": "Hiệu ứng kết liễu", "settings": "Cài đặt", "help": "Cách chơi"}

    def _window(self, now):
        g, k = self.g, self.window
        g.dim(0.5)
        x, y, w, h = 110, 66, 1060, 600
        g.panel(x, y, w, h, "#F4F8FF", "#D7E4FA", INK, 6, 32)
        g.panel(x + 6, y + 6, w - 12, 66, "#6CB4F7", "#3283EA", None, 0, 26)
        g.text(self.TITLES[k], W / 2, y + 40, 36, "#FFFFFF", INK, 4)
        p = self.profile
        if k in ("shop", "finish"):
            g.pill("coin", p["coins"], x + 26, y + 18, 160)
        getattr(self, "_w_" + k)(x, y + 84, w, h - 84, now)
        if g.button("", x + w - 66, y + 13, 48, 44, "red") or g.key(pg.K_ESCAPE):
            self.window, g.focus = None, None
            self.voice.close()
            self.save()
        g.text("×", x + w - 42, y + 32, 40, "#FFFFFF", INK, 2.5)

    def _w_help(self, x, y, w, h, now):
        g = self.g
        steps = (("i_caosu", "1. Chọn bi", "Mỗi hiệp máy bốc 3 viên trong kho của bạn, bạn chọn 1 viên."), ("ic_lock", "2. Ngắm hướng", "Rê chuột để ngắm, bấm chuột để khóa hướng lăn đầu tiên."),
                 ("ic_swords", "3. Bi tự đánh nhau", "Bi tự lăn, tự nảy, tự tung kỹ năng. Số trên bi là máu."), ("ic_heart", "4. Giữ tim", "Bi thua thì bạn mất 1 tim. Ai hết 3 tim trước là thua."))
        for i, (ic, t, d) in enumerate(steps):
            cx = x + 26 + i * 255
            g.panel(cx, y + 24, 243, 330, "#FFFFFF", "#EAF2FF", "#7D8FC0", 3.5, 22)
            g.img(ic, cx + 121, y + 118, 150 if ic[0] == "i" and ic[1] == "_" else 110)
            g.text(t, cx + 121, y + 212, 24, "#33458A")
            g.paragraph(d, cx + 121, y + 246, 18, 210, "#4A5890")
        g.paragraph("Thắng trận được 100 xu, đủ 150 xu thì mở hộp để có bi mới. Bi trùng sẽ cộng dồn để lên cấp.", W / 2, y + 386, 20, 800, "#4A5890")
        if g.button("ĐÃ HIỂU, CHƠI THÔI!", W / 2 - 180, y + 436, 360, 58, "green", 26):
            self.window = None

    def _w_shop(self, x, y, w, h, now):
        g, p = self.g, self.profile
        g.img("machine", x + 178, y + 236, 272)
        gx = x + 370
        g.text("Mỗi hộp có 1 viên bi ngẫu nhiên. Tỉ lệ:", gx, y + 26, 21, "#33458A", anchor="l")
        for i, (k, r) in enumerate(C.RARITY.items()):
            yy = y + 48 + i * 50
            g.panel(gx, yy, 660, 44, "#FFFFFF", None, "#B9C8E8", 2.5, 14)
            g.panel(gx + 8, yy + 7, 132, 30, r["color"], None, INK, 2.5, 14)
            g.text(r["name"], gx + 74, yy + 22, 18, "#FFFFFF", INK, 2)
            g.text(f"{r['box']:.0f}%", gx + 206, yy + 22, 24, "#33458A", anchor="r")
            for j, b in enumerate(C.by_rarity(k)):
                g.img(f"i_{b}", gx + 262 + j * 60, yy + 22, 52)
        g.text(f"Chắc chắn có Sử thi trở lên sau {C.PITY['epic'] - p['pity_epic']} hộp nữa, Huyền thoại trở lên sau {C.PITY['legend'] - p['pity_legend']} hộp nữa.", gx, y + 316, 17, "#7A4CE0", anchor="l")
        g.text("Tất cả xu đều kiếm trong game, không dùng tiền thật.", gx, y + 340, 17, "#4A5890", anchor="l", bold=False)
        if p["free_boxes"] and g.button(f"Mở miễn phí (còn {p['free_boxes']})", gx, y + 362, 660, 54, "green", 25, "box", badge=True):
            self._open(1, True)
        if g.button(f"Mở 1 · {C.BOX_PRICE} xu", gx, y + 430, 322, 62, "pink", 26, "coin", on=p["coins"] >= C.BOX_PRICE):
            self._open(1)
        if g.button(f"Mở 10 · {C.BOX10_PRICE} xu", gx + 338, y + 430, 322, 62, "purple", 26, "coin", on=p["coins"] >= C.BOX10_PRICE):
            self._open(10)

    def _open(self, n, free=False):
        self.opening = "wait"
        self.net.send(type="open", count=n, free=free)

    def _opening(self, now):
        """Máy rung, viên nhộng rơi ra, rồi bi bật sáng."""
        g, o = self.g, self.opening
        g.dim(0.72)
        if o == "wait":
            return
        t = now - o["t"]
        if t < 1.25:
            k = min(1, t / 1.1)
            g.img("machine", W / 2 + random.uniform(-9, 9) * k, 350 + random.uniform(-5, 5) * k, 400, 4 * k * math.sin(t * 46))
            if g.release:
                o["t"] -= 1.25 - t
            return
        t -= 1.25
        balls = o["balls"]
        if len(balls) == 1:
            b = balls[0]
            r = C.RARITY[C.BALLS[b["ball"]]["rarity"]]
            if not o["rung"]:
                o["rung"] = True
                self.snd.play("reveal2" if C.RARITIES.index(C.BALLS[b["ball"]]["rarity"]) >= 2 else "reveal")
            for i in range(12):                          # tia sáng xoay phía sau
                a = now * 0.5 + i * math.pi / 6
                pts = [g.xy(W / 2, 290), g.xy(W / 2 + math.cos(a) * 620, 290 + math.sin(a) * 620), g.xy(W / 2 + math.cos(a + 0.24) * 620, 290 + math.sin(a + 0.24) * 620)]
                g.shape(pts, r["color"], 0.20 * min(1, t * 3))
            g.glow(W / 2, 290, 300, r["color"], 1.0)
            g.glow(W / 2, 290, 420, "#FFFFFF", max(0.0, 1 - t * 2.4))
            g.img(f"i_{b['ball']}", W / 2, 290, 330 * pop(t / 0.4) + 1, 4 * math.sin(now * 2))
            if t > 0.25:
                self._prize(b, W / 2, 470, 1.0)
        else:
            for i, b in enumerate(balls):
                q = t - i * 0.16
                if q < 0:
                    break
                if i >= o["i"]:
                    o["i"] = i + 1
                    self.snd.play("reveal2" if C.RARITIES.index(C.BALLS[b["ball"]]["rarity"]) >= 2 else "reveal", 0.7, 0)
                x, y = 196 + (i % 5) * 222, 190 + (i // 5) * 256
                r = C.RARITY[C.BALLS[b["ball"]]["rarity"]]
                g.panel(x - 102, y - 116, 204, 240, "#33458A", "#1A2555", r["color"], 4, 20)
                g.glow(x, y - 28, 100, r["color"], 0.9)
                g.img(f"i_{b['ball']}", x, y - 28, 150 * pop(q / 0.3) + 1)
                self._prize(b, x, y + 60, 0.6)
        if t > (0.7 if len(balls) == 1 else 0.16 * len(balls) + 0.4):
            if g.button("Tuyệt!", W / 2 - 110, 636, 220, 58, "green", 28) or g.key(pg.K_SPACE, pg.K_RETURN, pg.K_ESCAPE):
                self.opening = None
        elif g.release and t > 0.1:
            o["t"] -= 5

    def _prize(self, b, x, y, z):
        g, d = self.g, C.BALLS[b["ball"]]
        r = C.RARITY[d["rarity"]]
        g.text(d["name"], x, y, 46 * z if z == 1 else 22, "#FFFFFF", INK, 5 * z)
        if z == 1:
            g.text(r["name"], x, y + 42, 26, r["color"], INK, 3.5)
            g.text(f"{d['skill']}: {d['desc']}", x, y + 78, 21, "#E6EDFF", INK, 2)
        note, col = ("BI MỚI!", "#8BEA72") if b["new"] else (f"Trùng, đổi {b['refund']} xu", "#FFE14D") if b["refund"] else (f"LÊN CẤP {b['level']}!", "#FFE14D") if b["up"] else ("Thêm 1 bản", "#C9D6F5")
        g.text(note, x, y + (112 if z == 1 else 32), 26 if z == 1 else 18, col, INK, 3)

    def _w_bag(self, x, y, w, h, now):
        g, p = self.g, self.profile
        own = p["balls"]
        self.sel = self.sel or p["favorite"]
        g.text(f"Đã có {len(own)}/{len(C.BALLS)} loại bi", x + 24, y + 12, 19, "#4A5890", anchor="l")
        for i, k in enumerate(C.BALL_IDS):
            cx, cy, n = x + 20 + (i % 6) * 126, y + 28 + (i // 6) * 118, own.get(k, 0)
            col = C.RARITY[C.BALLS[k]["rarity"]]["color"]
            hover = g.over(cx, cy, 120, 112)
            g.panel(cx, cy, 120, 112, "#FFFFFF" if n else "#C3CDE4", "#EAF2FF" if n else "#AEBAD6", "#FF8A1F" if self.sel == k else col, 5 if self.sel == k else 3.5, 16)
            g.img(f"i_{k}", cx + 60, cy + 46, 92 if hover else 84, alpha=1 if n else 0.28)
            if n:
                lv = C.level_of(n)
                nxt = C.LEVEL_COPIES[lv] if lv < len(C.LEVEL_COPIES) else 0
                g.bar(cx + 10, cy + 88, 100, 18, (n - C.LEVEL_COPIES[lv - 1]) / (nxt - C.LEVEL_COPIES[lv - 1]) if nxt else 1, "#8BEA72", "#3DBB4C", bw=2)
                g.text(f"Cấp {lv}" + (f" · {n}/{nxt}" if nxt else " tối đa"), cx + 60, cy + 97, 13, "#FFFFFF", INK, 1.5)
            else:
                g.img("ic_lock", cx + 60, cy + 90, 32)
            if g.hit(cx, cy, 120, 112):
                self.sel = k
        k = self.sel
        Match.card(self, k, x + w - 278, y - 2, 258, own.get(k, 1), h=430)
        if k not in own:
            g.text("Chưa có. Mở hộp để tìm", x + w - 149, y + 460, 20, "#7A4CE0")
        elif p["favorite"] == k:
            g.text("Đang là bi yêu thích", x + w - 149, y + 460, 20, "#2A8A4A")
        elif g.button("Đặt làm bi yêu thích", x + w - 278, y + 438, 258, 48, "yellow", 21):
            self.net.send(type="favorite", ball=k)

    def _w_look(self, x, y, w, h, now):
        g, p = self.g, self.profile
        for n, i in enumerate(C.LOOK_ORDER):
            name, (cx, cy) = C.LOOKS[i], (x + 25 + (n % 5) * 203, y + 4 + (n // 5) * 252)
            on = p["look"] == i
            hover = g.over(cx, cy, 197, 244)
            g.panel(cx, cy, 197, 244, "#FFF6C9" if on else "#FFFFFF", "#FFE08A" if on else "#DCEBFF", "#FF9A1F" if on else "#7D8FC0", 5 if on else 3.5, 22)
            g.img(f"p{i}_{'happy' if hover or on else 'normal'}", cx + 98, cy + 106 - (abs(math.sin(now * 6)) * 6 if hover else 0), 148)
            g.text(name + (" · đang dùng" if on else ""), cx + 98, cy + 222, 20, "#33458A")
            if g.hit(cx, cy, 197, 244) and not on:
                self.net.send(type="look", look=i)
                self.snd.play("pick", 0.7)

    def _w_tasks(self, x, y, w, h, now):
        g, p = self.g, self.profile
        g.text("Điểm danh mỗi ngày", x + 28, y + 14, 23, "#33458A", anchor="l")
        day = p["streak"] % len(C.DAILY) if not p["claimed"] else (p["streak"] - 1) % len(C.DAILY)
        for i, c in enumerate(C.DAILY):
            cx = x + 24 + i * 116
            got, today = i < day or (i == day and p["claimed"]), i == day
            g.panel(cx, y + 34, 108, 112, "#D4F5CF" if got else "#FFF6C9" if today else "#FFFFFF", None, "#FF9A1F" if today else "#7D8FC0", 4 if today else 3, 16)
            g.text(f"Ngày {i + 1}", cx + 54, y + 52, 16, "#4A5890")
            g.img("ic_check" if got else "ic_coin", cx + 54, y + 86, 48)
            g.text(c, cx + 54, y + 128, 19, "#33458A")
        if g.button("Nhận" if not p["claimed"] else "Đã nhận", x + w - 196, y + 60, 172, 56, "green", 24, on=not p["claimed"], badge=not p["claimed"]):
            self.net.send(type="claim", what="daily")
        g.text("Nhiệm vụ hôm nay", x + 28, y + 172, 23, "#33458A", anchor="l")
        for i, (k, q) in enumerate(C.QUESTS.items()):
            n, done = p["quests"].get(k, (0, 0))
            yy = y + 192 + i * 62
            g.panel(x + 24, yy, w - 48, 56, "#FFFFFF", None, "#7D8FC0", 3, 16)
            g.text(q["name"], x + 46, yy + 28, 21, "#33458A", anchor="l")
            g.bar(x + 360, yy + 16, 220, 25, n / q["goal"], "#8BEA72", "#3DBB4C", bw=2.5)
            g.text(f"{n}/{q['goal']}", x + 470, yy + 28, 16, "#FFFFFF", INK, 2)
            g.img("ic_coin", x + 626, yy + 28, 34)
            g.text(q["coins"], x + 648, yy + 28, 19, "#33458A", anchor="l")
            g.img("ic_gem", x + 722, yy + 28, 34)
            g.text(q["gems"], x + 744, yy + 28, 19, "#33458A", anchor="l")
            ready = n >= q["goal"] and not done
            if g.button("Đã nhận" if done else "Nhận", x + w - 196, yy + 7, 160, 38, "green", 19, on=ready, badge=ready):
                self.net.send(type="claim", what=k)
        yy = y + 398
        g.text("Quà online (tính theo thời gian chơi hôm nay)", x + 28, yy, 23, "#33458A", anchor="l")
        mins = int(self._online() // 60)
        for i, (m, c) in enumerate(C.GIFTS):
            cx = x + 24 + i * 204
            got, ready = i < p["gifts"], i == p["gifts"] and mins >= m
            g.panel(cx, yy + 18, 196, 72, "#D4F5CF" if got else "#FFF6C9" if ready else "#FFFFFF", None, "#7D8FC0", 3, 16)
            g.img("ic_check" if got else "ic_box", cx + 38, yy + 54, 52)
            g.text(f"{m} phút", cx + 72, yy + 42, 18, "#4A5890", anchor="l")
            g.text(f"{c} xu", cx + 72, yy + 66, 20, "#33458A", anchor="l")
        ready = p["gifts"] < len(C.GIFTS) and mins >= C.GIFTS[p["gifts"]][0]
        if g.button("Nhận quà" if ready else f"{mins} phút", x + w - 196, yy + 26, 172, 50, "green", 22, on=ready, badge=ready):
            self.net.send(type="claim", what="gift")

    def _w_board(self, x, y, w, h, now):
        g = self.g
        if self.board is None:
            return g.text("Đang tải…", W / 2, y + 200, 28, "#33458A")
        for i, r in enumerate(self.board[:20]):
            cx, cy = x + 24 + (i // 10) * 510, y + 2 + (i % 10) * 50
            mine = r["name"] == self.profile["name"]
            g.panel(cx, cy, 500, 46, "#FFF6C9" if mine else "#FFFFFF", None, "#FF9A1F" if mine else "#B9C8E8", 3, 14)
            col = ("#FFB01E", "#A3AECB", "#D98B4A")[i] if i < 3 else "#DCE6FA"
            g.disc(cx + 28, cy + 23, 17, col)
            g.text(i + 1, cx + 28, cy + 23, 19, "#FFFFFF" if i < 3 else "#4A5890", INK if i < 3 else None, 2)
            self._face(r["look"], cx + 72, cy + 23, 38)
            g.text(g.fit(r["name"], 19, 170), cx + 100, cy + 23, 19, "#33458A", anchor="l")
            g.text(f"{r['wins']}/{r['matches']} thắng", cx + 366, cy + 23, 16, "#4A5890", anchor="r", bold=False)
            g.img("ic_cup", cx + 410, cy + 23, 34)
            g.text(r["trophies"], cx + 484, cy + 23, 20, "#33458A", anchor="r")

    @staticmethod
    def _when(t):
        """Giờ đấu viết cho dễ hiểu: vừa xong, 12 phút trước, hôm nay 20:15, 21/12 08:30."""
        ago, a, b = time.time() - t, time.localtime(t), time.localtime()
        if ago < 90:
            return "Vừa xong"
        if ago < 3600:
            return f"{ago / 60:.0f} phút trước"
        return time.strftime("Hôm nay %H:%M" if a[:3] == b[:3] else "%d/%m %H:%M", a)

    def _w_history(self, x, y, w, h, now):
        g, d = self.g, self.history
        if d is None:
            return g.text("Đang tải…", W / 2, y + 200, 28, "#33458A")
        p, rows = self.profile, d["rows"]
        cards = (("Số trận", p["matches"]), ("Tỉ lệ thắng", f"{p['wins'] * 100 // max(1, p['matches'])}%"), ("Đang thắng liền", d["streak"]), ("Vô địch giải", d["cups"]))
        for i, (t, v) in enumerate(cards):
            g.panel(x + 24 + i * 200, y + 2, 190, 74, "#FFFFFF", "#EAF2FF", "#7D8FC0", 3, 16)
            g.text(v, x + 119 + i * 200, y + 27, 30, "#33458A")
            g.text(t, x + 119 + i * 200, y + 58, 16, "#4A5890", bold=False)
        g.panel(x + 824, y + 2, 212, 74, "#FFFFFF", "#EAF2FF", "#7D8FC0", 3, 16)
        if d["top"]:
            g.img(f"i_{d['top']}", x + 862, y + 39, 62)
            g.text("Hay dùng nhất", x + 898, y + 25, 16, "#4A5890", anchor="l", bold=False)
            g.text(g.fit(C.BALLS[d["top"]]["name"], 19, 132), x + 898, y + 50, 19, "#33458A", anchor="l")
        if not rows:
            g.text("Chưa có trận nào. Vào đấu một trận rồi quay lại đây nhé", W / 2, y + 250, 24, "#4A5890")
            return None
        per = 7
        pages = (len(rows) + per - 1) // per
        self.page = max(0, min(pages - 1, self.page - g.wheel))
        for i, r in enumerate(rows[self.page * per:(self.page + 1) * per]):
            yy, won = y + 86 + i * 52, r["won"]
            g.panel(x + 24, yy, w - 48, 47, "#E4F8DF" if won else "#FDE6EA", None, "#5DB558" if won else "#E08A9A", 2.5, 14)
            g.panel(x + 32, yy + 8, 74, 31, "#4BD675" if won else "#FF6B7F", None, INK, 2.5, 13)
            g.text("Thắng" if won else "Bỏ trận" if r["quit"] else "Thua", x + 69, yy + 24, 16, "#FFFFFF", INK, 2)
            g.text(C.MODES.get(r["mode"], r["mode"]), x + 120, yy + 24, 17, "#4A5890", anchor="l", bold=False)
            g.text(f"{r['mine']} – {r['theirs']}", x + 236, yy + 24, 22, "#33458A")
            g.img("ic_heart", x + 280, yy + 24, 28)
            who = "với " + r["foes"] + (f" (cùng {r['mates']})" if r["mates"] else "")
            g.text(g.fit(who, 18, 262), x + 306, yy + 24, 18, "#33458A", anchor="l")
            for j, b in enumerate(r["balls"][:6]):
                g.img(f"i_{b}", x + 592 + j * 32, yy + 24, 38)
            g.text(f"{r['dealt']} sát thương", x + 880, yy + 24, 15, "#4A5890", anchor="r", bold=False)
            g.text(self._when(r["played_at"]), x + w - 38, yy + 24, 15, "#4A5890", anchor="r", bold=False)
        if pages > 1:
            if g.button("Mới hơn", W / 2 - 190, y + 458, 120, 38, "blue", 17, on=self.page > 0):
                self.page -= 1
            g.text(f"Trang {self.page + 1}/{pages}", W / 2, y + 478, 18, "#33458A")
            if g.button("Cũ hơn", W / 2 + 70, y + 458, 120, 38, "blue", 17, on=self.page < pages - 1):
                self.page += 1
        return None

    def _w_finish(self, x, y, w, h, now):
        g, p = self.g, self.profile
        g.text("Hiệu ứng nổ khi bi của bạn hạ đối thủ. Chỉ để đẹp, không tăng sức mạnh.", W / 2, y + 14, 19, "#4A5890", bold=False)
        for i, (k, f) in enumerate(C.FINISHERS.items()):
            cx, cy = x + 28 + (i % 3) * 338, y + 34 + (i // 3) * 232
            own, on = k in p["finishers"], p["finisher"] == k
            g.panel(cx, cy, 328, 222, "#1E2B5E", "#0F1738", "#FF9A1F" if on else "#7D8FC0", 5 if on else 3.5, 22)
            t = (now * 0.8 + i * 0.3) % 1.6
            for j, c in enumerate(f["colors"]):
                g.disc(cx + 164, cy + 78, 10 + (50 + j * 8) * ease_out(t), c, max(0, 1 - t), 6)
            for j in range(14):
                a = j * 0.449 + i
                d = 74 * ease_out(t * 0.9)
                g.glow(cx + 164 + math.cos(a) * d * 1.5, cy + 78 + math.sin(a) * d, 13, f["colors"][j % len(f["colors"])], max(0, 1.2 - t))
            g.text(f["name"], cx + 164, cy + 146, 23, "#FFFFFF", INK, 3)
            label = "Đang dùng" if on else "Dùng" if own else f"Mua · {f['price']} xu"
            if g.button(label, cx + 54, cy + 164, 220, 42, "green" if own else "yellow", 20, on=not on and (own or p["coins"] >= f["price"])):
                self.net.send(type="finisher", item=k)
                self.snd.play("coin" if not own else "pick")

    def _w_settings(self, x, y, w, h, now):
        g = self.g
        for i, (k, t) in enumerate((("volume", "Âm thanh"), ("music", "Nhạc nền"), ("voice", "Giọng nói"))):
            yy = y + 24 + i * 62
            g.text(t, x + 210, yy + 16, 26, "#33458A", anchor="l")
            bx, bw = x + 390, 420
            g.bar(bx, yy, bw, 32, self.cfg[k], "#FFE57A", "#FFB01E")
            g.disc(bx + 16 + (bw - 32) * self.cfg[k], yy + 16, 21, INK)
            g.disc(bx + 16 + (bw - 32) * self.cfg[k], yy + 16, 17, "#FFFFFF")
            a = g.press_at
            if g.held and a and bx - 20 <= a[0] <= bx + bw + 20 and yy - 12 <= a[1] <= yy + 44:
                self.cfg[k] = max(0.0, min(1.0, (g.mouse[0] - bx - 16) / (bw - 32)))
                self.snd.volume, self.snd.music_vol, self.voice.volume = self.cfg["volume"], self.cfg["music"], self.cfg["voice"]
                self.snd.apply()
        g.text("Micro", x + 210, y + 232, 26, "#33458A", anchor="l")
        v = self.voice
        if g.button("Dừng thử" if v.loop else "Thử micro", x + 390, y + 208, 200, 46, "red" if v.loop else "purple", 21, "mic"):
            if v.loop:
                v.close()
            else:
                why = v.open_mic()
                if why:
                    self.toast(why)
                else:
                    v.open_speaker()
                    v.loop = True
        if v.loop:
            g.bar(x + 612, y + 218, 198, 26, v.level, "#8BEA72", "#3DBB4C")
        g.text("Nói thử, bạn sẽ nghe lại giọng mình. Nên đeo tai nghe" if v.loop else "nói và nghe lại giọng mình", x + 612, y + 264 if v.loop else y + 231, 16 if v.loop else 19, "#4A5890", anchor="l", bold=False)
        g.text("Toàn màn hình", x + 210, y + 306, 26, "#33458A", anchor="l")
        if g.button("Đang bật" if self.cfg["full"] else "Đang tắt", x + 390, y + 282, 200, 46, "green" if self.cfg["full"] else "gray", 22):
            self.toggle_full()
        g.text("hoặc bấm phím F11", x + 612, y + 306, 19, "#4A5890", anchor="l", bold=False)
        g.text(("Chơi một mình" if self.key == "solo" else "Máy này là máy chủ" if self.is_host else f"Nối qua {self.net.via}") + f" · độ trễ {self.net.ping_ms:.0f} ms", W / 2, y + 362, 19, "#4A5890", bold=False)
        if g.button("Xem lại cách chơi", W / 2 - 280, y + 392, 270, 54, "blue", 23):
            self.window = "help"
        if g.button("Đăng xuất", W / 2 + 10, y + 392, 270, 54, "red", 23):
            self.net.send(type="logout")
        g.text(f"{C.GAME_NAME} {C.VERSION} · Lê Minh Đương, Bùi Trọng Phúc · mingd", W / 2, y + 482, 17, "#7D8FC0", bold=False)

    # ------------------------------------------------------------ PHÒNG BẠN BÈ
    def scene_room(self, dt, now):
        g, m = self.g, self.match
        r = m.room
        host = r["host"] == self.net.pid
        g.background()
        g.ground(566)
        g.panel(440, 20, 400, 120, "#4A5FA0", "#2A3A70", INK, 5, 28)
        g.text("Gửi mã này cho bạn bè" if host else "Mã phòng", W / 2, 44, 20, "#C9D6F5")
        g.text(" ".join(str(r["id"])), W / 2, 94, 66, "#FFE14D", INK, 5)
        m.people(now)
        n, size = len(r["players"]), r["size"]
        g.panel(420, 190, 440, 270, "#FFFFFF", "#E3EBFA", INK, 5, 28)
        g.text(C.MODES[r["mode"]], W / 2, 226, 34, "#33458A")
        g.text(f"{n}/{size} người đã vào", W / 2, 262, 21, "#4A5890")
        if host:
            if n < size and g.button("Thêm máy", 450, 292, 186, 50, "blue", 21, "bot"):
                self.net.send(type="bot", add=True)
            if any(p["bot"] for p in r["players"]) and g.button("Bớt máy", 646, 292, 186, 50, "gray", 21):
                self.net.send(type="bot", add=False)
            if g.button("BẮT ĐẦU", 450, 366, 380, 72, "green", 34, on=n == size):
                self.net.send(type="start")
        else:
            g.text("Chờ chủ phòng bấm Bắt đầu" + "." * (1 + int(now * 2) % 3), W / 2, 400, 23, "#33458A")
        if r["mode"] == "2v2" and g.button("Đổi đội", 540, 480, 200, 48, "yellow", 21, "reroll"):
            self.net.send(type="swap")
        if g.button("Rời phòng", 540, 590, 200, 50, "red", 22):
            self.net.send(type="leave")
        m._chat()
        self.voice_bar()

    def voice_bar(self):
        """Hai nút mic và loa ở góc dưới bên trái, chỉ có trong phòng bạn bè."""
        g, v = self.g, self.voice
        room = self.match.room if self.match else {}
        if room.get("quick") or self.match.chat_open:
            return
        if g.button("", 104, H - 40, 46, 32, "green" if v.on else "red", icon="mic" if v.on else "mic_off") or (g.key(pg.K_m) and not g.focus):
            if v.on:
                v.close_mic()
                self.toast("Đã tắt mic")
            else:
                why = v.open_mic()
                self.toast(why or "Mic đang mở, bạn bè nghe được bạn. Bấm M để tắt", not why)
        if v.on:
            g.bar(156, H - 34, 70, 18, v.level, "#8BEA72", "#3DBB4C", bw=2.5)
        if g.button("Không nghe" if not v.muted else "Nghe lại", 232 if v.on else 156, H - 40, 118, 32, "dark" if not v.muted else "yellow", 14):
            v.muted = not v.muted

    # ------------------------------------------------------------ GIẢI ĐẤU
    def scene_cup(self, dt, now):
        """Bảng đấu giữa các vòng và bục trao giải."""
        g, p, m = self.g, self.cup, self.match
        g.background()
        g.ground(600)
        left = max(0.0, m.deadline - now)
        who = p["who"]
        if p["phase"] == "podium":
            self._podium(p, who, now)
        else:
            g.img("ic_cup", W / 2 - 200, 62, 84)
            g.img("ic_cup", W / 2 + 200, 62, 84)
            g.text("CHUNG KẾT" if p["stage"] else "BÁN KẾT", W / 2, 62, 58, "#FFE14D", INK, 6)
            for i, tie in enumerate(p["ties"][:2]):
                x, y = 60, 146 + i * 226
                self._tie(tie, who, x, y, f"Bán kết {i + 1}")
                g.line(x + 470, y + 97, 590, y + 97, 9, INK)
                g.line(590, y + 97, 590, 356, 9, INK)
            g.line(588, 356, 680, 356, 9, INK)
            self._tie(p["ties"][2] if len(p["ties"]) > 2 else {"a": None, "b": None, "win": None, "score": None}, who, 680, 259, "Chung kết")
            g.panel(W / 2 - 170, 610, 340, 58, "#FFE57A", "#FFB01E", INK, 4, 24)
            g.text(f"Vào trận sau {math.ceil(left)} giây", W / 2, 640, 27, "#FFFFFF", INK, 3)
        if g.button("Rời giải", 1130, 646, 130, 46, "red", 20):
            self.ask("Rời giải đấu?", "Bạn sẽ bị loại và đối thủ đi tiếp." if p["phase"] != "podium" else "Bạn sẽ về sảnh.", lambda: self.net.send(type="leave"))
        m._chat()
        self.voice_bar()

    def _tie(self, tie, who, x, y, title):
        """Một cặp đấu trong bảng: hai hàng tên, mặt nhân vật và tỉ số tim."""
        g = self.g
        g.panel(x, y, 470, 194, "#FFFFFF", "#E3EBFA", INK, 5, 26)
        g.panel(x + 135, y - 18, 200, 38, "#7A4CE0", "#5B34C9", INK, 4, 18)
        g.text(title, x + 235, y + 1, 22, "#FFFFFF", INK, 2.5)
        for i, side in enumerate("ab"):
            q, yy = who.get(str(tie[side])), y + 30 + i * 78
            won, lost = tie["win"] is not None and tie["win"] == tie[side], tie["win"] is not None and tie["win"] != tie[side]
            me = q and q["pid"] == self.net.pid
            g.panel(x + 14, yy, 442, 70, "#FFF6C9" if me else "#EEF4FF", None, "#FFB01E" if won else "#7D8FC0", 5 if won else 3, 18)
            if not q:
                g.text("Chờ người thắng", x + 235, yy + 36, 22, "#97A5CC")
                continue
            self._face(q["look"], x + 54, yy + 35, 58)
            g.text(g.fit(q["name"], 24, 220), x + 94, yy + 24, 24, "#9AA6C6" if lost else "#33458A", anchor="l")
            g.text(("Bạn" if me else "Máy" if q["bot"] else "Người chơi") + f" · Cấp {q['level']}", x + 94, yy + 51, 15, "#4A5890", anchor="l", bold=False)
            if self.voice.talking(-1 if me else q["pid"]):
                g.img("ic_mic", x + 330, yy + 35, 34)
            if tie["score"]:
                g.text(tie["score"][i], x + 392, yy + 36, 38, "#3DBB4C" if won else "#E0304A", INK, 3)
                g.img("ic_heart", x + 426, yy + 36, 36)
            elif won:
                g.img("ic_check", x + 420, yy + 35, 44)

    def _podium(self, p, who, now):
        g, last = self.g, p["ties"][2]
        champ = who.get(str(p["champion"]))
        mine = p["champion"] == self.net.pid
        fx = self.match.arena.fx
        fx.update(1 / 60)
        if random.random() < 0.35:
            fx.add("paper", random.uniform(0, W), -10, 3.5, vy=150, vx=random.uniform(-60, 60), size=10, rot=random.uniform(0, 360), spin=random.uniform(-300, 300),
                   color=random.choice(("#FFE57A", "#FF9CC8", "#8BEA72", "#74C4FF")), drag=0.0)
        g.text("BẠN VÔ ĐỊCH!" if mine else "NHÀ VÔ ĐỊCH", W / 2, 58, 64, "#FFE14D", INK, 7)
        second = who.get(str(last["b"] if last["a"] == p["champion"] else last["a"]))
        semis = [who.get(str(t["b"] if t["win"] == t["a"] else t["a"])) for t in p["ties"][:2]]
        spots = [(champ, W / 2, 430, 236, 180, "#FFE57A", "#FFB01E", "1", "happy")]
        spots += [(second, W / 2 - 290, 500, 180, 110, "#E9EEF8", "#A3AECB", "2", "normal")]
        spots += [(semis[0], W / 2 + 250, 540, 140, 70, "#F0C49A", "#C98745", "3", "normal"), (semis[1], W / 2 + 430, 540, 140, 70, "#F0C49A", "#C98745", "3", "normal")]
        for q, x, y, w, h, c1, c2, no, mood in spots:
            if not q:
                continue
            bw = w * 0.98
            g.panel(x - bw / 2, y, bw, h, c1, c2, INK, 5, 16)
            g.text(no, x, y + min(h / 2, 62), 50 if h > 80 else 38, "#FFFFFF", INK, 5)
            hop = abs(math.sin(now * 5)) * 22 if mood == "happy" else 0
            ph = w * 560 / 416
            g.img(f"p{q['look']}_{mood}", x, y + 6 - ph / 2 - hop, w)
            nw = max(90, g.text_w(q["name"], 20) + 28)
            g.panel(x - nw / 2, y - 16, nw, 32, "#4A5FA0", None, INK, 3, 14)
            g.text(q["name"], x, y, 20, "#FFFFFF", INK, 2)
        g.img("ic_cup", W / 2 + 128, 232 + 8 * math.sin(now * 3), 96, 8 * math.sin(now * 2))
        fx.draw()
        prize = p["prizes"].get(str(self.net.pid))
        if prize:
            text = f"Thưởng {'vô địch' if prize['place'] == 1 else 'á quân'}: +{prize['coins']} xu" + (" và 1 hộp bi" if prize["boxes"] else "")
            tw = g.text_w(text, 22) + 50
            g.panel(40, 118, tw, 46, "#4BD675", "#28A04E", INK, 4, 20)
            g.text(text, 40 + tw / 2, 141, 22, "#FFFFFF", INK, 2.5)
        if not p["quick"]:
            if p["host"] == self.net.pid:
                if g.button("Đấu giải mới", W / 2 - 130, 644, 260, 54, "green", 26, "reroll"):
                    self.net.send(type="again")
            else:
                g.text("Chờ chủ phòng mở giải mới", W / 2, 670, 21, "#FFFFFF", INK, 3)

    def scene_match(self, dt, now):
        self.match.frame(dt)
        if self.match:
            self.voice_bar()

    # ------------------------------------------------------------ vòng lặp
    def loop(self):
        while self.running:
            dt = min(0.05, self.clock.tick(60) / 1000)
            self.frame(pg.event.get(), dt)
            pg.display.flip()
        self.close()

    def close(self):
        self.cfg["name"] = self.name or self.cfg["name"]
        self.save()
        self.voice.close()
        self.net.close()
        self.local.stop()
        pg.quit()


def bring_to_front():
    """Windows có thể mở cửa sổ ở dạng thu nhỏ dưới thanh tác vụ; hiện hẳn nó lên trước."""
    if os.name == "nt":
        try:
            import ctypes
            hwnd = pg.display.get_wm_info()["window"]
            ctypes.windll.user32.ShowWindow(hwnd, 1)         # lần đầu Windows có thể bỏ qua, nên gọi thêm lần nữa
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except (OSError, AttributeError, KeyError, pg.error):
            pass


def main():
    if os.name == "nt":                                  # để Windows không phóng mờ cửa sổ trên màn hình 125%, 150%
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mingd.BallRumble")      # thanh tác vụ hiện logo game, không hiện logo Python
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    pg.display.init()
    w, h = pg.display.get_desktop_sizes()[0]
    k = min(1.5, w * 0.86 / 1280, h * 0.84 / 720)
    app = App((round(1280 * k), round(720 * k)))
    bring_to_front()
    app.loop()
