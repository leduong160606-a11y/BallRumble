"""Màn hình trận đấu: chọn bi, ngắm hướng, xem bi đánh, mất tim và kết quả."""

from __future__ import annotations

import math
import random
import time

import pygame as pg

from client.arena import BLUE, CX, CY, RED, S, SIZE, Arena
from client.gfx import INK, H, W, ease_out, pop
from client.net import Timeline
from common import config as C

FEET = 640


class Match:
    def __init__(self, app, quick_mode=None):
        self.app, self.g, self.snd, self.net = app, app.g, app.snd, app.net
        self.arena = Arena(app.g, app.snd)
        self.line = Timeline()
        self.quick_mode = quick_mode                     # cách vào trận, để nút "Chơi tiếp" làm lại đúng như vậy
        self.room, self.offer, self.reveal, self.events = {}, None, None, []
        self.end = self.result = None
        self.hearts = [C.HEARTS, C.HEARTS]
        self.t0 = self.deadline = time.perf_counter()
        self.phase = ""
        self.any_mode = False
        self.my_pick = None
        self.aim, self.locked, self.aim_sent = 0.0, False, 0.0
        self.hurt, self.bubble = {}, {}
        self.chat_open, self.chat_text = False, ""
        self.beep = 99
        self.offer_t = 0.0
        self.heart_pop = [0.0, 0.0]

    # ------------------------------------------------------------ gói tin
    @property
    def me(self):
        return next((p for p in self.room.get("players", []) if p["pid"] == self.net.pid), None)

    def on_room(self, p):
        now = time.perf_counter()
        old, self.room = self.phase, p
        self.phase = p["phase"]
        self.deadline = now + p["left"]
        me = self.me
        if me:
            self.arena.team, self.arena.mir = me["team"], 1 if me["team"] == 0 else -1
        self.arena.owner_team.update({q["pid"]: q["team"] for q in p["players"]})
        self.arena.finish.update({q["pid"]: q["finisher"] for q in p["players"]})
        if self.phase != old:
            self.t0, self.beep = now, 99
            if self.phase in ("bracket", "podium", "lobby"):
                self.result = self.end = None
            if self.phase == "pick":
                self.offer = self.reveal = self.end = self.my_pick = None
                self.any_mode, self.hearts = False, list(p["hearts"])
                self.arena.reset()
                self.events.clear()
                self.app.snd.music("music_fight")
            elif self.phase == "aim":
                self.aim, self.locked, self.any_mode = 0.0, False, False
            elif self.phase == "countdown":
                self.line = Timeline()
                self.arena.reset()
                self.events.clear()

    def on(self, p):
        kind = p["type"]
        if kind == "snap":
            if self.phase in ("countdown", "fight", "round_end"):
                self.line.push(p)
        elif kind == "ev":
            self.events.append(p)
        elif kind == "offer":
            self.offer, self.offer_t = p, time.perf_counter()
            self.snd.play("reveal", 0.6)
        elif kind == "reveal":
            self.reveal = p["balls"]
            self.snd.play("whoosh", 0.6)
        elif kind == "round_end":
            alive = {b["owner"]: b for b in self.arena.balls.values() if b["flags"] & 4096}
            self.end = dict(win=p["win"], hearts=p["hearts"], t=time.perf_counter(), done=False, by=[b for b in alive.values() if self.arena.owner_team.get(b["owner"]) == p["win"] and b["flags"] & 1])
        elif kind == "result":
            self.result = dict(p, t=time.perf_counter())
            won = bool(self.me and self.me["team"] == p["win"])
            self.snd.music("music_lobby")
            self.snd.play("win" if won or not self.me else "lose")
        elif kind == "chat":
            self.bubble[p["pid"]] = (p["text"], time.perf_counter())
            self.snd.play("click", 0.5)

    # ------------------------------------------------------------ nhân vật
    def _spots(self):
        """Chỗ đứng của từng người: đội mình bên trái, đội kia bên phải."""
        out = {}
        for side in (0, 1):
            team = [p for p in self.room.get("players", []) if (p["team"] == self.arena.team) == (side == 0)]
            n = len(team)
            for i, p in enumerate(team):
                x, w = (152, 206) if n == 1 else ((92, 150) if i == 0 else (228, 150))
                out[p["pid"]] = (x if side == 0 else W - x, w, side)
        return out

    def people(self, now):
        g, spots = self.g, self._spots()
        win = self.result["win"] if self.result else self.end["win"] if self.end and self.end["done"] else None
        for p in self.room.get("players", []):
            x, w, side = spots[p["pid"]]
            t = now + p["pid"] * 1.7
            mood, dy, rot, sx, sy, dx = "normal", 0.0, 0.0, 1.0, 1.0, 0.0
            sy = 1 + 0.012 * math.sin(t * 3.2)
            sx = 2 - sy
            if win is not None and p["team"] == win:
                mood = "happy"
                q = abs(math.sin(t * 6.5))
                dy, sy, sx = -34 * q, 0.96 + 0.07 * q, 1.04 - 0.07 * q
            elif win is not None:
                mood = "cry" if self.result else "hurt"
                q = now - (self.result or self.end)["t"]
                if self.result:
                    dx = 2.5 * math.sin(t * 26)
                else:                                    # bị viên bi thắng cuộc tông văng ra
                    q = (q - 1.05) / 0.9
                    if 0 <= q < 1:
                        k = math.sin(q * math.pi)
                        dx, dy, rot = (-1 if side == 0 else 1) * 60 * k, -120 * k, (1 if side == 0 else -1) * 360 * ease_out(q)
            elif now - self.hurt.get(p["pid"], -9) < 0.4:
                mood, dx = "hurt", 6 * math.sin(now * 60)
            h = w * 560 / 416
            self._shadow(x, w, dy)
            g.img(f"p{p['look']}_{mood}", x + dx, FEET - h / 2 * sy + dy, w, rot, 1.0, sx, sy, flip=side == 1 and p["look"] not in C.LOOK_LETTER)
            col = BLUE if side == 0 else RED
            name = g.fit(p["name"], 20, w * 0.95 if len(spots) > 2 else 220)
            tw = max(90, g.text_w(name, 20) + 30)
            g.panel(round(x - tw / 2), FEET + 8, round(tw), 32, col, None, INK, 3, 14)
            g.text(name, x, FEET + 24, 20, "#FFFFFF", INK, 2)
            if self.app.voice.talking(-1 if p["pid"] == self.net.pid else p["pid"]):
                q = (now * 1.8) % 1                      # sóng tỏa ra khi đang nói
                g.disc(x + tw / 2 + 20, FEET + 24, 15 + 12 * q, "#8BEA72", 0.9 * (1 - q), 4)
                g.img("ic_mic", x + tw / 2 + 20, FEET + 24, 34)
            say = self.bubble.get(p["pid"])
            if say and now - say[1] < 5:
                lines = g.wrap(say[0], 18, 190)[:4]
                bw = max(g.text_w(s, 18, False) for s in lines) + 30
                bh, bx = 22 * len(lines) + 18, min(max(x - bw / 2, 8), W - bw - 8)
                by = FEET - h - 74 - bh
                g.panel(bx, by, bw, bh, "#FFFFFF", None, INK, 3, 14)
                for i, s in enumerate(lines):
                    g.text(s, bx + bw / 2, by + 20 + i * 22, 18, "#26305C", bold=False)

    def _shadow(self, x, w, dy):
        g = self.g
        n = round(w * 0.62 * (1 + dy / 400))

        def make():
            s = pg.Surface((300, 80), pg.SRCALPHA)
            pg.draw.ellipse(s, (14, 40, 92, 90), s.get_rect())
            return pg.transform.smoothscale(s, (max(1, round(n * g.k)), max(1, round(n * 0.24 * g.k))))
        px, py = g.xy(x - n / 2, FEET - 6 - n * 0.12)
        g.screen.blit(g._keep(("shadow", n), make), (px, py))

    def hearts_row(self, now):
        g = self.g
        tall = 206 if len(self.room.get("players", [])) <= 2 else 150
        y = FEET - tall * 560 / 416 - 30
        for side in (0, 1):
            team = self.arena.team if side == 0 else 1 - self.arena.team
            x = 152 if side == 0 else W - 152
            for i in range(C.HEARTS):
                full = i < self.hearts[team]
                q = now - self.heart_pop[team]
                n = 46.0
                if i == self.hearts[team] and q < 0.5:
                    n *= 1 + 0.9 * (1 - q / 0.5)
                elif full and self.hearts[team] == 1:
                    n *= 1 + 0.10 * math.sin(now * 9)
                g.img("ic_heart" if full else "ic_heart_off", x + (i - 1) * 48, y, n)

    # ------------------------------------------------------------ mỗi khung hình
    def frame(self, dt):
        g, now, a = self.g, time.perf_counter(), self.arena
        left = max(0.0, self.deadline - now)
        slow = self.phase == "round_end"
        if self.phase in ("countdown", "fight", "round_end"):
            balls, things = self.line.view(now)
            if slow and balls:
                things = {}
            a.step(dt, balls, things)
            for e in [e for e in self.events if e["t"] <= self.line.t + 0.001 or slow]:
                a.event(e)
                self.events.remove(e)
                if e["e"] == "dmg" and e["v"] >= 7 and e["id"] in a.balls:
                    self.hurt[a.balls[e["id"]]["owner"]] = now
        else:
            a.fx.update(dt)
        k = a.fx.shake
        g.shake_x, g.shake_y = random.uniform(-k, k) * 0.7, random.uniform(-k, k) * 0.7
        g.background()
        g.ground(566)
        self.people(now)
        self.hearts_row(now)
        if self.phase == "aim" and self.reveal:
            self._aim(now, left)
        elif self.phase in ("countdown", "fight"):
            a.draw()
        elif self.phase == "round_end":
            self._round_end(now)
        else:
            a.box()
            a.fx.draw()
        g.shake_x = g.shake_y = 0.0
        if self.phase == "pick" and self.offer:
            g.dim(0.30)
        self._hud(now, left)
        if self.phase == "pick":
            self._pick(now, left)
        elif self.phase == "countdown":
            n = math.ceil(left - 0.2)
            q = (left - 0.2) % 1
            text = str(n) if n > 0 else "ĐẤU!"
            if n != self.beep:
                self.beep = n
                self.snd.play("beep" if n > 0 else "go")
            if n > 0:
                g.text(text, CX, CY, 150, "#FFE14D", INK, 9, zoom=0.75 + 0.6 * q, alpha=min(1, 0.3 + q * 1.6))
            else:
                g.text(text, CX, CY, 130, "#FF7A5C", INK, 9)
        elif self.phase == "fight" and now - self.t0 < 0.55:
            q = (now - self.t0) / 0.55
            g.text("ĐẤU!", CX, CY, 130, "#FF7A5C", INK, 9, zoom=1 + q * 0.6, alpha=1 - q)
        if self.result:
            self._result(now)
        else:
            self._chat()
            if self.phase != "lobby" and g.button("", 14, 14, 52, 46, "red", icon=None):
                self.app.ask("Rời giải đấu?" if self.room.get("cup") else "Rời trận?", "Bạn sẽ bị loại khỏi giải." if self.room.get("cup") else "Bạn sẽ bị xử thua trận này.", lambda: self.net.send(type="leave"))
            g.text("×", 40, 34, 40, "#FFFFFF", INK, 2.5)

    def _hud(self, now, left):
        g, a = self.g, self.arena
        cup = self.room.get("cup")
        if cup and self.phase != "result":
            text = cup["name"] + ("" if self.me else " · bạn đang xem")
            tw = g.text_w(text, 20) + 44
            g.panel(W - 14 - tw, 14, tw, 40, "#7A4CE0", "#5B34C9", INK, 4, 18)
            g.text(text, W - 14 - tw / 2, 34, 20, "#FFFFFF", INK, 2.5)
        if not self.me and self.phase in ("pick", "aim"):
            g.text("Hai bạn đang chọn bi" if self.phase == "pick" else "Hai bạn đang ngắm hướng", CX, CY - 200, 30, "#FFFFFF", INK, 4)
        if not self.room.get("round") or self.phase == "result":
            return
        g.panel(CX - 74, 6, 148, 46, "#FFE57A", "#FFB01E", INK, 4, 20)
        shown = math.ceil(left) if self.phase in ("pick", "aim", "fight") else 0
        hot = self.phase in ("pick", "aim") and shown <= 5 and shown > 0
        if hot and shown != self.beep:
            self.beep = shown
            self.snd.play("beep", 0.5)
        g.text(shown if shown else f"HIỆP {self.room['round']}", CX, 29, 30 if shown else 25, "#FF6B5C" if hot else "#FFFFFF", INK, 3)
        if self.phase in ("countdown", "fight", "round_end"):
            for side in (0, 1):
                bs = [b for b in a.balls.values() if b["flags"] & 4096 and (a.owner_team.get(b["owner"]) == a.team) == (side == 0)]
                top = sum(b["max"] for b in bs)
                k = sum(b["hp"] for b in bs) / top if top else 1
                x = CX - 74 - 14 - 230 if side == 0 else CX + 74 + 14
                cols = ("#7CCBFF", "#2A86F0") if side == 0 else ("#FF9AAE", "#E8324F")
                g.bar(x, 14, 230, 30, k, *cols)
                names = ", ".join(C.BALLS[b["kind"]]["name"] for b in bs)
                g.text(g.fit(names, 17, 210), x + 115, 29, 17, "#FFFFFF", INK, 2)
            if self.phase == "fight" and self.line.t > C.STORM_AT:
                q = 0.75 + 0.25 * math.sin(now * 8)
                g.text("BÃO! Mọi đòn mạnh dần", CX, CY + SIZE / 2 - 62, 22, "#FF9A8A", INK, 3, alpha=q)
        elif self.phase in ("pick", "aim"):
            ready = self.room.get("ready", [])
            foes = [p for p in self.room["players"] if p["team"] != a.team]
            if foes and all(p["pid"] in ready for p in foes):
                g.text("Đối thủ đã xong", W - 152, 330, 20, "#FFFFFF", INK, 3)

    # ------------------------------------------------------------ chọn bi
    def _pick(self, now, left):
        g, me = self.g, self.app.profile
        if not self.offer:
            return
        q = now - self.offer_t
        g.text("CHỌN BI CỦA BẠN", CX, 88, 40, "#FFFFFF", INK, 5)
        if self.my_pick:
            g.img(f"i_{self.my_pick}", CX, 320, 250 + 8 * math.sin(now * 4))
            g.text(C.BALLS[self.my_pick]["name"], CX, 470, 40, "#FFE14D", INK, 4)
            g.text("Đang chờ đối thủ chọn" + "." * (1 + int(now * 2) % 3), CX, 522, 26, "#FFFFFF", INK, 3)
            return
        if self.any_mode:
            return self._any(me)
        cw, gap = 246, 18
        for i, k in enumerate(self.offer["balls"]):
            n = len(self.offer["balls"])
            z = pop((q - 0.10 * i) / 0.35)
            if z <= 0:
                continue
            x, y = CX + (i - (n - 1) / 2) * (cw + gap) - cw / 2, 124 + (1 - z) * 240
            self.card(k, x, y, cw, me["balls"].get(k, 1), pick=True)
        if self.offer["any"] > 0 and g.button("Chọn bất kỳ (còn 1 lượt)", CX - 300, 622, 330, 54, "purple", 22, "bag"):
            self.any_mode = True
        if not self.offer["rerolled"] and g.button(f"Đổi 3 bi khác ({C.REROLL_GEMS} ngọc)", CX + 44, 622, 290, 54, "blue", 22, "reroll", on=me["gems"] >= C.REROLL_GEMS):
            self.net.send(type="reroll")

    def choose(self, k):
        self.my_pick = k
        self.snd.play("pick")
        self.net.send(type="pick", ball=k)

    def card(self, k, x, y, w, copies, pick=False, h=478):
        g, b = self.g, C.BALLS[k]
        r = C.RARITY[b["rarity"]]
        hover = pick and g.over(x, y, w, h)
        y -= 8 if hover else 0
        lv = max(1, C.level_of(copies))
        if hover:
            g.panel(x - 6, y - 6, w + 12, h + 12, r["color"], None, None, 0, 26, 0.9)
        g.panel(x, y, w, h, "#33458A", "#1A2555", "#FFFFFF", 4, 22)
        g.panel(x + 8, y + 8, w - 16, 168, r["color"], None, None, 0, 16, 0.32)
        g.glow(x + w / 2, y + 92, 112, r["color"], 0.8)
        g.img(f"i_{k}", x + w / 2, y + 92 + (3 * math.sin(time.perf_counter() * 5) if hover else 0), 186 if hover else 172)
        g.text(b["name"], x + w / 2, y + 200, 26, "#FFFFFF", INK, 3)
        label = f"{r['name']} · Cấp {lv}"
        tw = round(g.text_w(label, 17) + 24)
        g.panel(round(x + w / 2 - tw / 2), y + 218, tw, 27, r["color"], None, INK, 2.5, 13)
        g.text(label, x + w / 2, y + 231, 17, "#FFFFFF", INK, 2)
        sc = C.stat_scale(lv)
        for i, (t, v, top, c1, c2) in enumerate((("Máu", b["hp"] * sc / C.HP_SHOW, 165, "#8BEA72", "#3DBB4C"), ("Đòn", b["atk"] * sc / C.HP_SHOW, 10.5, "#FF9A8A", "#E0304A"), ("Tốc độ", b["speed"], 11, "#74C4FF", "#3283EA"))):
            yy = y + 254 + i * 25
            g.text(t, x + 16, yy + 9, 16, "#C9D6F5", anchor="l", bold=False)
            g.bar(x + 74, yy, w - 74 - 58, 18, v / top, c1, c2, bw=2.5)
            g.text(f"{v:.0f}" if v > 20 else f"{v:.1f}".replace(".", ","), x + w - 16, yy + 9, 17, "#FFFFFF", anchor="r")
        g.text(b["skill"], x + w / 2, y + 342, 20, "#FFE14D", INK, 2.5)
        g.paragraph(b["desc"], x + w / 2, y + 364, 16, w - 26, "#E6EDFF")
        if pick and (g.button("CHỌN", x + 38, y + h - 56, w - 76, 42, "green", 23) or g.hit(x, y, w, h)):
            self.choose(k)

    def _any(self, me):
        g = self.g
        g.panel(CX - 400, 118, 800, 490, "#33458A", "#1A2555", "#FFFFFF", 4, 24)
        g.text("Mỗi trận bạn được tự chọn 1 lần trong kho", CX, 142, 21, "#FFE14D", INK, 2.5)
        own = [k for k in C.BALL_IDS if k in me["balls"]]
        cols = 8
        for i, k in enumerate(own):
            x, y = CX - 384 + (i % cols) * 97, 164 + (i // cols) * 142
            col = C.RARITY[C.BALLS[k]["rarity"]]["color"]
            hover = g.over(x, y, 90, 134)
            g.panel(x, y, 90, 134, "#5C74C8" if hover else "#3F54A0", "#27356F", col, 3.5, 14)
            g.img(f"i_{k}", x + 45, y + 46, 92 if hover else 84)
            for j, s in enumerate(g.wrap(C.BALLS[k]["name"][3:], 16, 84, True)[:2]):
                g.text(s, x + 45, y + 100 + j * 17, 16, "#FFFFFF", INK, 2)
            if g.hit(x, y, 90, 134):
                self.choose(k)
        if g.button("Quay lại 3 bi", CX - 110, 622, 220, 50, "gray", 22):
            self.any_mode = False

    # ------------------------------------------------------------ ngắm hướng
    def _aim(self, now, left):
        g, a = self.g, self.arena
        a.box()
        mine = next((b for b in self.reveal if b["owner"] == self.net.pid), None)
        q = now - self.t0
        if mine:
            x, y = a.at(mine["x"], mine["y"])
            inside = abs(g.mouse[0] - CX) < SIZE / 2 and abs(g.mouse[1] - CY) < SIZE / 2
            if not self.locked and inside and g.enabled:
                self.aim = math.atan2(g.mouse[1] - y, (g.mouse[0] - x) * a.mir)
                if now - self.aim_sent > 0.1:
                    self.aim_sent = now
                    self.net.send(type="aim", a=self.aim)
            # đường ngắm: đi thẳng, tới tường thì nảy lại đúng như bi sẽ nảy
            px, py, dx, dy = mine["x"], mine["y"], math.cos(self.aim), math.sin(self.aim)
            lim, step, run = C.HALF - C.BALL_R, 0.62, (now * 3.2) % 0.62
            px, py = px + dx * (1.35 + run), py + dy * (1.35 + run)
            for i in range(24):
                sx, sy = a.at(px, py)
                ex, ey = a.at(px + dx * 0.34, py + dy * 0.34)
                fade = 1 - i / 25
                g.line(sx, sy, ex, ey, 9, INK, fade)
                g.line(sx, sy, ex, ey, 5, "#FFE14D" if self.locked else "#FFFFFF", fade)
                px, py = px + dx * step, py + dy * step
                if abs(px) > lim:
                    px, dx = math.copysign(2 * lim, px) - px, -dx
                if abs(py) > lim:
                    py, dy = math.copysign(2 * lim, py) - py, -dy
        for b in self.reveal:
            x, y = a.at(b["x"], b["y"])
            z = pop((q - 0.1) / 0.35)
            if z > 0.05:
                a.ball(b["kind"], x, y, S * z, now * 40 * a.mir, team=a.color(b["owner"]))
                g.text(C.BALLS[b["kind"]]["name"], x, y + 52, 20, "#FFFFFF", INK, 3)
                g.text(f"Cấp {b['level']}", x, y + 74, 16, "#FFE14D", INK, 2.5)
        if mine:
            g.text("Đã khóa hướng" if self.locked else "Rê chuột để ngắm, bấm để khóa", CX, CY - SIZE / 2 + 66, 24, "#FFE14D", INK, 3.5)
        if mine and not self.locked:
            go = g.button("KHÓA HƯỚNG", CX - 130, 648, 260, 58, "green", 27, "lock")
            if go or (q > 0.4 and g.hit(CX - SIZE / 2, CY - SIZE / 2, SIZE, SIZE)) or g.key(pg.K_SPACE, pg.K_RETURN) and not self.chat_open:
                self.locked = True
                self.snd.play("lock")
                self.net.send(type="aim", a=self.aim, lock=True)

    # ------------------------------------------------------------ hết hiệp
    def _round_end(self, now):
        g, a, e = self.g, self.arena, self.end
        a.box()
        a.fx.draw(False)
        if not e:
            return
        t = now - e["t"]
        win = e["win"]
        if win is not None:
            for i, b in enumerate(e["by"]):
                x, y = a.at(b["x"], b["y"])
                foe_x = W - 152 if win == a.team else 152
                if t < 0.55:                             # viên thắng cuộc phình ra ở giữa hộp
                    q = ease_out(t / 0.55)
                    a.ball(b["kind"], x + (CX - x) * q, y + (CY - y) * q, S * (1 + 1.1 * q), t * 700, team=a.color(b["owner"]))
                elif t < 1.05:                           # rồi lao vào nhân vật của người thua
                    q = ((t - 0.55) / 0.5) ** 2
                    bx, by = CX + (foe_x - CX) * q, CY + (FEET - 150 - CY) * q - 60 * math.sin(q * math.pi)
                    for j in range(5):
                        r = max(0, q - j * 0.05)
                        g.glow(CX + (foe_x - CX) * r, CY + (FEET - 150 - CY) * r - 60 * math.sin(r * math.pi), 90 - j * 12, C.BALLS[b["kind"]]["color"], 0.7 - j * 0.1)
                    a.ball(b["kind"], bx, by, S * (2.1 - 0.7 * q), t * 1400, team=a.color(b["owner"]))
            if t >= 1.05 and not e["done"]:
                e["done"] = True
                x = W - 152 if win == a.team else 152
                name = next((a.finish[o] for o, q in a.owner_team.items() if q == win and o in a.finish), "lua")
                a.fx.finisher(x, FEET - 160, name)
                self.hearts = list(e["hearts"])
                self.heart_pop[1 - win] = now
                self.snd.play("ouch")
                self.snd.play("boom")
        else:
            e["done"] = True
        a.fx.draw(True)
        if t > 0.2:
            text, col = ("HÒA HIỆP NÀY", "#FFFFFF") if win is None else (self._team_name(win) + " THẮNG HIỆP", "#8BEA72") if not self.me else ("BẠN THẮNG HIỆP!", "#8BEA72") if win == a.team else ("THUA HIỆP NÀY", "#FF8A9A")
            g.text(text, CX, CY - 150, 56, col, INK, 6, zoom=pop((t - 0.2) / 0.35))
            if e["done"]:
                h = self.hearts
                g.text(f"{h[a.team]}  –  {h[1 - a.team]}", CX, CY + 20, 100, "#FFFFFF", INK, 7, zoom=pop((t - 1.05) / 0.3))
                g.text("Số tim còn lại", CX, CY + 96, 24, "#C9D6F5", INK, 3)

    def _team_name(self, team):
        return ", ".join(p["name"] for p in self.room["players"] if p["team"] == team).upper() or "ĐỐI THỦ"

    # ------------------------------------------------------------ kết quả
    def _result(self, now):
        g, r, t = self.g, self.result, now - self.result["t"]
        won = bool(self.me) and self.me["team"] == r["win"]
        cup = self.room.get("cup")
        title = "CHIẾN THẮNG!" if won else "THUA MẤT RỒI" if self.me else self._team_name(r["win"]) + " THẮNG"
        z = pop(t / 0.4)
        cols = ("#FFE57A", "#FFB01E", "#8BEA72", "#74C4FF", "#FF9CC8")
        if won and random.random() < 0.3 and t < 6:
            self.arena.fx.add("paper", random.uniform(0, W), -10, 3.5, vy=150, vx=random.uniform(-60, 60), size=10, rot=random.uniform(0, 360), spin=random.uniform(-300, 300), color=random.choice(cols), drag=0.0)
        g.panel(CX - 330, 150, 660, 420, "#33458A", "#1A2555", "#FFFFFF", 5, 28, alpha=min(1, t * 4))
        g.text(title, CX, 128, 82 if len(title) < 15 else 54, "#FFE14D" if won or not self.me else "#C9D6F5", INK, 8, zoom=max(0.02, z))
        if r.get("quit"):
            g.text(f"{r['quit']} đã rời trận", CX, 192, 20, "#C9D6F5", bold=False)
        rows = sorted(r["rows"], key=lambda q: (q["team"] != self.arena.team, -q["dealt"]))
        best = max((q["dealt"] for q in rows), default=0)
        h = 62 if len(rows) <= 2 else 46
        for i, q in enumerate(rows):
            y = 214 + i * (h + 6)
            mine = q["pid"] == self.net.pid
            g.panel(CX - 300, y, 600, h, "#4A62B8" if mine else "#2C3C7C", None, "#FFE14D" if mine else None, 3, 14)
            g.img(f"i_{q['favorite']}", CX - 270, y + h / 2, h * 1.05)
            g.text(g.fit(q["name"], 22, 210), CX - 234, y + h / 2, 22, "#8FD0FF" if q["team"] == self.arena.team else "#FFA3B4", anchor="l")
            g.text(f"Sát thương {round(q['dealt'] / C.HP_SHOW)}", CX + 284, y + h / 2, 20, "#FFFFFF", anchor="r", bold=False)
            if q["dealt"] == best and best:
                g.img("ic_star", CX + 70, y + h / 2, 34)
        me = next((q for q in r["rows"] if q["pid"] == self.net.pid), None)
        rw = me and me.get("reward")
        if rw and t > 0.5:
            y = 446
            for i, (ic, s) in enumerate((("coin", f"+{rw['coins']}"), ("star", f"+{rw['xp']} KN"), ("cup", f"{rw['trophies']:+d}"))):
                x = CX - 190 + i * 190
                g.img("ic_" + ic, x - 40, y, 50 * pop((t - 0.5 - i * 0.15) / 0.3) + 1)
                g.text(s, x - 8, y, 28, "#FFFFFF", INK, 3, "l")
            if rw["levels"]:
                g.text(f"LÊN CẤP! Tặng {rw['levels']} hộp bi và {rw['levels'] * C.LEVEL_GEMS} ngọc", CX, 482, 20, "#8BEA72", INK, 3)
        if t > 0.6:
            if cup:
                last = cup["name"] == "Chung kết"
                text = ("Bạn là nhà vô địch!" if won else "Bạn được giải nhì") if last and self.me else "Vào chung kết!" if won else "Ngồi xem chung kết để cổ vũ nhé" if self.me else ""
                g.text(text, CX, 512, 28, "#8BEA72" if won else "#FFFFFF", INK, 3.5)
                g.text("Lên bục nhận giải…" if last else "Chờ các trận khác xong…", CX, 546, 18, "#C9D6F5")
            elif self.room.get("quick"):
                if g.button("Chơi tiếp", CX - 262, 496, 254, 58, "green", 28, "swords"):
                    self.app.next_game = self.quick_mode
                    self.net.send(type="leave")
                if g.button("Về sảnh", CX + 12, 496, 250, 58, "blue", 28):
                    self.net.send(type="leave")
            else:
                host = self.room.get("host") == self.net.pid
                if host and g.button("Đấu lại", CX - 262, 496, 254, 58, "green", 28, "reroll"):
                    self.net.send(type="again")
                elif not host:
                    g.text("Chờ chủ phòng bấm Đấu lại", CX - 140, 525, 20, "#C9D6F5")
                if g.button("Rời phòng", CX + 12, 496, 250, 58, "blue", 28):
                    self.net.send(type="leave")
        self.arena.fx.draw()

    # ------------------------------------------------------------ trò chuyện
    def _chat(self):
        g = self.g
        if self.chat_open:
            self.chat_text, enter = g.field("chat", self.chat_text, 14, H - 46, 300, 40, "Nhắn gì đó rồi bấm Enter", limit=C.CHAT_MAX, size=18)
            if enter or g.key(pg.K_ESCAPE):
                if enter and self.chat_text.strip():
                    self.net.send(type="chat", text=self.chat_text.strip())
                self.chat_open, self.chat_text, g.focus = False, "", None
        elif g.button("Chat", 14, H - 36, 84, 28, "dark", 16) or (g.key(pg.K_t) and self.phase != "lobby"):
            self.chat_open, g.focus, g.typed = True, "chat", ""
