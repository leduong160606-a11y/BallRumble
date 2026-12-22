"""Vẽ trận đấu: hộp đấu, bi lăn, kỹ năng, tia lửa, chữ sát thương."""

from __future__ import annotations

import math
import random

from client.gfx import FILES, INK, Gfx, Sound, ease_out, pop
from common import config as C
from server import battle as B

SIZE = 572
CX, CY = 640, 346
S = SIZE * 280 / 640 / C.HALF                            # số điểm vẽ cho 1 mét trong sàn
BLUE, RED = "#38A8FF", "#FF4B6B"
DMG = {"hit": "#FFFFFF", "thorn": "#C8F08A", "bolt": "#FFE14D", "burn": "#FF9A3D", "poison": "#B5F05A", "ice": "#9BE8FF", "laser": "#5EF2FF", "hole": "#D9A8FF",
       "boom": "#FFB04D", "shot": "#FFE9B8", "orbit": "#9CCBFF", "storm": "#FF6B81"}
CAST = {"phitieu": "shot", "lienthanh": "shot", "min": "pick", "rua": "shield", "namcham": "magnet", "laser": "laser", "hoden": "hole", "rong": "whoosh", "thienthach": "whoosh"}

GEAR = {f[4:-5] for f in FILES if f.startswith("art/b_") and f.endswith(("_under.webp", "_over.webp"))}


class Fx:
    """Các hạt nhỏ: tia lửa, khói, vòng sóng, chữ số. Mỗi loại một hàm vẽ ngắn."""

    def __init__(self, g: Gfx):
        self.g, self.items, self.shake = g, [], 0.0

    def add(self, kind, x, y, life, **kw):
        if len(self.items) < 420:
            self.items.append(dict(kind=kind, x=x, y=y, t=0.0, life=life, vx=0.0, vy=0.0, grav=0.0, drag=0.0) | kw)

    def sparks(self, x, y, n, colors, speed=300, size=5, life=0.5, grav=0.0, kind="spark"):
        for _ in range(int(n)):
            a, v = random.uniform(0, 2 * math.pi), speed * random.uniform(0.35, 1.0)
            self.add(kind, x, y, life * random.uniform(0.6, 1.2), vx=math.cos(a) * v, vy=math.sin(a) * v, color=random.choice(colors), size=size * random.uniform(0.6, 1.3), grav=grav, drag=3.0,
                     rot=random.uniform(0, 360), spin=random.uniform(-400, 400))

    def ring(self, x, y, r0, r1, color, life=0.45, width=8):
        self.add("ring", x, y, life, r0=r0, r1=r1, color=color, width=width)

    def explode(self, x, y, r, colors, power=1.0):
        self.add("flash", x, y, 0.22, r=r * 1.5, color="#FFFFFF")
        self.add("fire", x, y, 0.42, r=r, color=colors[0])
        self.ring(x, y, r * 0.3, r * 1.15, "#FFFFFF", 0.38, 10)
        self.ring(x, y, r * 0.2, r * 0.95, colors[0], 0.5, 14)
        for _ in range(int(7 * power)):
            a = random.uniform(0, 6.283)
            self.add("smoke", x + math.cos(a) * r * 0.4, y + math.sin(a) * r * 0.4, random.uniform(0.5, 0.9), vx=math.cos(a) * r * 1.1, vy=math.sin(a) * r * 1.1 - 30, size=r * random.uniform(0.22, 0.4), drag=3.0, color="#E9DDF2")
        self.sparks(x, y, 16 * power, colors, 420, 7, 0.65, 260)
        self.shake = max(self.shake, 9 * power)

    def number(self, x, y, text, color, size=26):
        self.add("num", x + random.uniform(-12, 12), y - 22, 0.85, vy=-95, vx=random.uniform(-35, 35), drag=1.6, text=text, color=color, size=size)

    def finisher(self, x, y, name):
        cols = C.FINISHERS.get(name, C.FINISHERS["lua"])["colors"]
        self.explode(x, y, 95, cols, 1.6)
        kind = {"sen": "petal", "phaogiay": "paper", "bang": "shard", "ngocluc": "shard", "nganha": "star"}.get(name, "spark")
        self.sparks(x, y, 46, cols, 560, 13 if kind != "spark" else 9, 1.3, 230, kind)
        for i, c in enumerate(cols):
            self.ring(x, y, 20, 150 + 45 * i, c, 0.55 + 0.12 * i, 12)

    def update(self, dt):
        self.shake = max(0.0, self.shake - dt * 26)
        for p in self.items:
            p["t"] += dt
            q = max(0.0, 1 - p["drag"] * dt)
            p["vx"] *= q
            p["vy"] = p["vy"] * q + p["grav"] * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        self.items = [p for p in self.items if p["t"] < p["life"]]

    def draw(self, front=None):
        g = self.g
        for p in self.items:
            k, x, y, kind = p["t"] / p["life"], p["x"], p["y"], p["kind"]
            if front is not None and (kind == "num") != front:
                continue
            if kind == "spark":
                n = p["size"] * (1 - k)
                g.line(x, y, x - p["vx"] * 0.035, y - p["vy"] * 0.035, max(1.5, n), p["color"], 1 - k * k)
                g.glow(x, y, n * 3, p["color"], 0.55 * (1 - k))
            elif kind == "ring":
                g.disc(x, y, p["r0"] + (p["r1"] - p["r0"]) * ease_out(k), p["color"], (1 - k) * 0.9, max(1.0, p["width"] * (1 - k)))
            elif kind == "smoke":
                g.disc(x, y, p["size"] * (0.6 + 0.8 * ease_out(k)), p["color"], 0.55 * (1 - k))
            elif kind == "flash":
                g.glow(x, y, p["r"], p["color"], 1 - k)
            elif kind == "fire":
                g.glow(x, y, p["r"] * (0.8 + 0.6 * k), p["color"], 1 - k)
                g.disc(x, y, p["r"] * 0.62 * (0.7 + 0.5 * k), "#FFF3C4", max(0, 0.9 - 2.2 * k))
            elif kind == "bubble":
                g.disc(x, y, p["size"], p["color"], 0.8 * (1 - k), 2.5)
            elif kind == "flame":
                n = p["size"] * (1 - 0.7 * k)
                g.glow(x, y, n * 2.1, "#FF5A14", 0.7 * (1 - k))
                g.disc(x, y, n * 0.62, "#FF8A2A" if k > 0.35 else "#FFE27A", 0.8 * (1 - k))
            elif kind == "snow":
                g.disc(x, y, p["size"] * (1 - 0.4 * k), "#FFFFFF", 1 - k)
            elif kind == "star":
                self._star(x, y, p["size"] * (1 - 0.5 * k), p["rot"] + p["spin"] * p["t"], p["color"], 1 - k * k)
            elif kind in ("petal", "paper", "shard"):
                a = math.radians(p["rot"] + p["spin"] * p["t"])
                n, m = p["size"] * (1 - 0.3 * k), p["size"] * (0.5 if kind != "paper" else 0.7 * abs(math.cos(p["t"] * 9)) + 0.1)
                c, s = math.cos(a), math.sin(a)
                q = [(n, 0), (0, m), (-n, 0), (0, -m)] if kind != "paper" else [(n, m), (-n, m), (-n, -m), (n, -m)]
                g.shape([g.xy(x + u * c - v * s, y + u * s + v * c) for u, v in q], p["color"], min(1.0, 2.2 * (1 - k)))
            elif kind == "bolt":
                self._bolt(p, k)
            elif kind == "num":
                g.text(p["text"], x, y, p["size"], p["color"], INK, 3.2, alpha=min(1.0, 2.5 * (1 - k)), zoom=pop(p["t"] / 0.16))

    def _star(self, x, y, r, rot, color, a):
        g, t0 = self.g, math.radians(rot)
        g.shape([g.xy(x + math.cos(t0 + i * math.pi / 4) * (r if i % 2 == 0 else r * 0.36), y + math.sin(t0 + i * math.pi / 4) * (r if i % 2 == 0 else r * 0.36)) for i in range(8)], color, a)

    def _bolt(self, p, k):
        g, r = self.g, random.Random(int(p["seed"] + p["t"] * 24))
        x0, y0, x1, y1 = p["x"], p["y"], p["x1"], p["y1"]
        d = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / d, (x1 - x0) / d
        n = max(3, int(d / 34))
        pts = [(x0 + (x1 - x0) * i / n + nx * o, y0 + (y1 - y0) * i / n + ny * o) for i in range(n + 1) for o in [0 if i in (0, n) else r.uniform(-20, 20)]]
        for w, c, a in ((15, "#FFB81E", 0.45), (8, "#FFE14D", 0.9), (3.5, "#FFFFFF", 1.0)):
            for u, v in zip(pts, pts[1:]):
                g.line(*u, *v, w * (1 - 0.6 * k), c, a * (1 - k * k))
        g.glow(x1, y1, 80, "#FFE14D", 1 - k)


class Arena:
    def __init__(self, g: Gfx, snd: Sound):
        self.g, self.snd, self.fx = g, snd, Fx(g)
        self.clock = 0.0
        self.mir = 1                                     # mình luôn đứng bên trái: thuộc đội phải thì lật gương
        self.team = 0
        self.owner_team, self.finish = {}, {}
        self.reset()

    def reset(self):
        self.vis = {}                                    # góc lăn, độ bẹp, vệt đuôi... của từng viên
        self.balls, self.things = {}, {}
        self.dead = set()
        self.last_hit = None

    def at(self, x, y):
        return CX + x * S * self.mir, CY + y * S

    def color(self, owner):
        return BLUE if self.owner_team.get(owner) == self.team else RED

    def box(self):
        self.g.panel(CX - SIZE / 2 + 6, CY - SIZE / 2 + 16, SIZE - 12, SIZE, "#16305F", None, None, 0, 26, 0.28)
        self.g.img("box", CX, CY, SIZE)

    # ------------------------------------------------------------ một viên bi
    def ball(self, kind, x, y, r, spin=0.0, sx=1.0, sy=1.0, team=None, hp=None, alpha=1.0, k=1.0):
        """r: bán kính tính bằng điểm vẽ. Thân xoay theo spin, bóng sáng và phụ kiện đứng yên."""
        g, w = self.g, r * 3.2
        if team:
            g.glow(x, y, r * 2.0, team, 0.55 * alpha)
            g.disc(x, y, r + 4.5, team, alpha)
        for name, rot in ((f"b_{kind}_under", 0), (f"b_{kind}", spin), ("shade", 0), (f"b_{kind}_over", 0)):
            if name.endswith(("_under", "_over")) and name not in GEAR:
                continue
            g.img(name, x, y, w, rot % 360, alpha, sx, sy)
        if hp is not None:
            g.text(hp, x, y, r * 0.98, "#FFFFFF", INK, 3.4)

    # ------------------------------------------------------------ sự kiện từ máy chủ
    def event(self, e):
        g, fx, snd, kind = self.g, self.fx, self.snd, e["e"]
        b = self.balls.get(e.get("id"))
        x, y = self.at(e["x"], e["y"]) if "x" in e else self.at(b["x"], b["y"]) if b else (CX, CY)
        if kind == "clash":
            k = min(1.6, e["k"])
            snd.play("clash", 0.35 + 0.5 * k)
            fx.add("flash", x, y, 0.16, r=46 + 40 * k, color="#FFFFFF")
            fx.sparks(x, y, 7 + 9 * k, ("#FFFFFF", "#FFE98A", "#FFB52E"), 330 + 170 * k, 6, 0.42)
            fx.ring(x, y, 8, 44 + 34 * k, "#FFFFFF", 0.3, 7)
            fx.add("star", x, y, 0.18, size=22 + 14 * k, rot=random.uniform(0, 90), spin=60, color="#FFFFFF")
            fx.shake = max(fx.shake, 3 + 4.5 * k)
        elif kind == "dmg" and b:
            v, how = e["v"], e.get("k", "hit")
            fx.number(x, y, f"-{max(1, round(v))}", DMG.get(how, "#FFFFFF"), min(40, 21 + v * 0.75))
            q = self.vis.get(e["id"])
            if q:
                q["flash"] = 0.13 if how not in ("burn", "poison", "hole", "storm") else 0.0
            self.last_hit = (b["owner"], v)
        elif kind == "heal":
            fx.number(x, y, f"+{max(1, round(e['v']))}", "#7BF08A", 25)
            snd.play("heal", 0.35, 0.4)
        elif kind == "block":
            fx.ring(x, y, 30, 58, "#C9F2FF", 0.3, 8)
            fx.number(x, y, "CHẶN", "#C9F2FF", 20)
            snd.play("shield", 0.6, 0.15)
        elif kind == "reborn":
            fx.explode(x, y, 105, ("#FFB52E", "#FF6A1F", "#FFF0A8"), 1.6)
            fx.number(x, y - 20, "TÁI SINH!", "#FFE14D", 32)
            snd.play("reveal2", 0.8)
        elif kind == "die":
            self.dead.add(e["id"])
            if b and b["flags"] & (1 << 12):
                foe = [f for o, f in self.finish.items() if self.owner_team.get(o) != self.owner_team.get(b["owner"])]
                fx.finisher(x, y, foe[0] if foe else "lua")
                fx.shake = 18
                snd.play("die")
                snd.play("boom", 0.8)
            else:
                fx.explode(x, y, 34, ("#C9B8FF", "#A78BFA"), 0.5)
                snd.play("wall", 0.6)
        elif kind == "split":
            fx.ring(x, y, 10, 90, "#C9B8FF", 0.4, 9)
            fx.sparks(x, y, 14, ("#C9B8FF", "#FFFFFF"), 380, 6)
            snd.play("pick", 0.8)
        elif kind == "boom":
            cols = {"fire": ("#FF7A1F", "#FFD23D", "#FF4B2B"), "meteor": ("#FF5A14", "#FFC53D", "#FFFFFF")}.get(e["k"], ("#FFB04D", "#FFE98A", "#FF6A3D"))
            fx.explode(x, y, e["r"] * S, cols, 1.35 if e["k"] == "meteor" else 1.0)
            snd.play("boom", 0.9, 0.08)
        elif kind == "bolt":
            q = self.balls.get(e["to"])
            if b and q:
                x1, y1 = self.at(q["x"], q["y"])
                fx.add("bolt", x, y, 0.3, x1=x1, y1=y1, seed=random.random() * 999)
                fx.sparks(x1, y1, 12, ("#FFE14D", "#FFFFFF"), 380, 6, 0.4)
                fx.shake = max(fx.shake, 6)
                snd.play("bolt", 0.8)
        elif kind == "vanish":
            for _ in range(9):
                a = random.uniform(0, 6.283)
                fx.add("smoke", x, y, 0.55, vx=math.cos(a) * 110, vy=math.sin(a) * 110, drag=3.0, size=random.uniform(14, 26), color="#6D5BD0")
            snd.play("whoosh", 0.7)
        elif kind == "nova":
            fx.ring(x, y, 20, 6.2 * S, "#D8F4FF", 0.5, 18)
            fx.ring(x, y, 10, 5.2 * S, "#7CCBF5", 0.6, 12)
            fx.sparks(x, y, 34, ("#FFFFFF",), 560, 7, 0.8, 0, "snow")
            snd.play("ice")
        elif kind == "rewind":
            for i in range(3):
                fx.ring(x, y, 110 - i * 24, 24, "#FFD23D", 0.45 + i * 0.12, 7)
            snd.play("lock", 0.8)
        elif kind == "cast" and b:
            fx.ring(x, y, 26, 56, C.BALLS[b["kind"]]["color"], 0.3, 6)
            snd.play(CAST.get(b["kind"], "shot"), 0.55, 0.1)

    # ------------------------------------------------------------ cập nhật và vẽ
    def step(self, dt, balls, things):
        self.clock += dt
        self.fx.update(dt)
        self.balls, self.things = balls, things
        for uid, b in balls.items():
            v = self.vis.get(uid)
            if v is None:
                v = self.vis[uid] = dict(x=b["x"], y=b["y"], vx=0.0, vy=0.0, spin=random.uniform(0, 360), squash=0.0, flash=0.0, trail=[], wall=0.0, ax=1.0)
            dx, dy = b["x"] - v["x"], b["y"] - v["y"]
            r = C.BALL_R if b["flags"] & (1 << 12) else 0.55
            if abs(dx) + abs(dy) > 2.2:
                v["trail"].clear()
            elif dt > 0:
                nx, ny = dx / dt, dy / dt
                lim = C.HALF - r - 0.12
                if (abs(b["x"]) > lim and nx * v["vx"] <= 0 and abs(v["vx"]) > 2) or (abs(b["y"]) > lim and ny * v["vy"] <= 0 and abs(v["vy"]) > 2):
                    v["squash"], v["ax"] = 1.0, 1.0 if abs(b["x"]) > lim else -1.0
                    if self.clock - v["wall"] > 0.12:
                        v["wall"] = self.clock
                        self.snd.play("wall", 0.32)
                v["vx"] += (nx - v["vx"]) * min(1, dt * 30)
                v["vy"] += (ny - v["vy"]) * min(1, dt * 30)
            v["spin"] -= dx * self.mir * 57.3 / r * 0.55 + dy * 12
            v["x"], v["y"] = b["x"], b["y"]
            v["squash"] = max(0.0, v["squash"] - dt * 5.5)
            v["flash"] = max(0.0, v["flash"] - dt)
            v["trail"].append((b["x"], b["y"], self.clock))
            while v["trail"] and self.clock - v["trail"][0][2] > 0.26:
                v["trail"].pop(0)
            f, (x, y) = b["flags"], self.at(b["x"], b["y"])
            if f & B.F_ALIVE:
                if f & B.F_BURN and random.random() < dt * 26:
                    self.fx.add("flame", x + random.uniform(-16, 16), y - 8, 0.45, vy=-80, size=random.uniform(9, 15))
                if f & B.F_POISON and random.random() < dt * 12:
                    self.fx.add("bubble", x + random.uniform(-22, 22), y - 10, 0.7, vy=-55, size=random.uniform(3, 7), color="#B5F05A")
                if f & B.F_SLOW and random.random() < dt * 12:
                    self.fx.add("snow", x + random.uniform(-24, 24), y - 26, 0.6, vy=60, size=random.uniform(2, 4))
        for t in things.values():
            x, y = self.at(t["x"], t["y"])
            if t["kind"] == B.FIREBALL and random.random() < dt * 60:
                self.fx.add("flame", x + random.uniform(-6, 6), y + random.uniform(-6, 6), 0.4, size=random.uniform(9, 16))
            elif t["kind"] == B.FLAME and random.random() < dt * 9:
                self.fx.add("flame", x + random.uniform(-16, 16), y + random.uniform(-10, 14), 0.5, vy=-60, size=random.uniform(8, 14))

    def draw(self):
        g, mir = self.g, self.mir
        self.box()
        for t in self.things.values():
            if t["kind"] in (B.MINE, B.FLAME, B.HOLE, B.METEOR):
                self._thing(t)
        for uid, b in sorted(self.balls.items(), key=lambda q: q[1]["flags"] & (1 << 12)):
            f = b["flags"]
            if not f & B.F_ALIVE or f & B.F_HIDE or uid in self.dead:
                continue
            v, (x, y), main = self.vis[uid], self.at(b["x"], b["y"]), bool(f & (1 << 12))
            r, col = (C.BALL_R if main else 0.55) * S, C.BALLS[b["kind"]]["color"]
            tr = v["trail"]
            for i in range(0, len(tr) - 1, 2):
                q = (i + 1) / len(tr)
                g.glow(*self.at(tr[i][0], tr[i][1]), r * (0.5 + 0.7 * q), "#FF4B2B" if f & B.F_DASH else col, 0.42 * q)
            if f & B.F_PULL:
                for i in range(3):
                    q = 1 - (self.clock * 1.6 + i / 3) % 1
                    g.disc(x, y, r + 110 * q, "#FF6B8A", 0.7 * (1 - q), 5)
            if f & B.F_LASER:
                self._laser(x, y, b["ang"])
            if f & B.F_CHARGED:
                g.glow(x, y, r * 2.6, "#FF7AB6", 0.7 + 0.3 * math.sin(self.clock * 14))
            sq = v["squash"] * 0.2 * v["ax"]
            self.ball(b["kind"], x, y, r, v["spin"] * 1.0, 1 - sq, 1 + sq, self.color(b["owner"]))
            if v["flash"] > 0:
                g.disc(x, y, r, "#FFFFFF", min(0.8, v["flash"] * 6))
            if f & B.F_FROZEN:
                g.img("iceblock", x, y, r * 2.75, alpha=0.9)
            elif f & B.F_SLOW:
                g.disc(x, y, r + 1, "#7DD3FC", 0.35)
            if f & B.F_SHIELD:
                g.disc(x, y, r * 1.38, "#A8F0FF", 0.28)
                g.disc(x, y, r * 1.38, "#E4FBFF", 0.8 + 0.2 * math.sin(self.clock * 16), 4)
            if b["kind"] == "vetinh" and main:
                for i in range(3):
                    a = b["ang"] + i * 2.0944
                    ox, oy = x + math.cos(a) * 2.35 * S * mir, y + math.sin(a) * 2.35 * S
                    g.glow(ox, oy, 24, "#60A5FA", 0.8)
                    g.disc(ox, oy, 14, INK)
                    g.disc(ox, oy, 11, "#CFE4FF")
                    g.disc(ox - 3, oy - 4, 3.5, "#FFFFFF")
            if main:
                g.text(b["hp"], x, y, r * 0.98, "#FFFFFF" if b["hp"] > b["max"] * 0.3 else "#FFD6DC", INK if b["hp"] > b["max"] * 0.3 else "#A3122E", 3.6)
        for t in self.things.values():
            if t["kind"] in (B.SHOT, B.BULLET, B.FIREBALL):
                self._thing(t)
        for t in self.things.values():
            if t["kind"] == B.METEOR:
                self._meteor(t)
        self.fx.draw(False)
        self.fx.draw(True)

    def _laser(self, x, y, ang):
        g, c, s = self.g, math.cos(ang) * self.mir, math.sin(ang)
        half = C.HALF * S
        far = min((half - (x - CX) * math.copysign(1, c)) / max(1e-3, abs(c)), (half - (y - CY) * math.copysign(1, s)) / max(1e-3, abs(s)))
        x1, y1 = x + c * far, y + s * far
        w = 1 + 0.2 * math.sin(self.clock * 40)
        for n, col, a in ((24, "#22D3EE", 0.35), (13, "#7DF3FF", 0.8), (6, "#FFFFFF", 1.0)):
            g.line(x, y, x1, y1, n * w, col, a)
        g.glow(x1, y1, 46, "#5EF2FF", 1.0)

    def _thing(self, t):
        g, clk, (x, y), k = self.g, self.clock, self.at(t["x"], t["y"]), t["kind"]
        col = BLUE if t["team"] == self.team else RED
        if k == B.SHOT:
            g.glow(x, y, 26, col, 0.8)
            g.img("shuriken", x, y, 38, -clk * 1100 % 360)
        elif k == B.BULLET:
            g.glow(x, y, 19, "#FFB01E", 1.0)
            g.disc(x, y, 6.5, INK)
            g.disc(x, y, 4.6, "#FFF0A8")
        elif k == B.FIREBALL:
            g.glow(x, y, 52, "#FF5A14", 1.0)
            g.img("fireball", x, y, 58 + 5 * math.sin(clk * 30))
        elif k == B.MINE:
            on = clk * (2.5 if t["age"] < 9 else 7) % 1 < 0.35
            g.disc(x, y, 21, col, 0.55, 4)
            g.img("mine", x, y, 36)
            if on:
                g.glow(x, y, 26, "#FF3030", 1.0)
        elif k == B.FLAME:
            q = max(0.0, min(1.0, (2.3 - t["age"]) / 0.6)) * min(1.0, t["age"] / 0.12)
            g.glow(x, y, 36, "#FF5A14", 0.55 * q)
            g.disc(x, y + 4, 13 + 2 * math.sin(clk * 18 + x), "#FF7A1F", 0.6 * q)
            g.disc(x, y + 7, 7, "#FFE27A", 0.8 * q)
        elif k == B.HOLE:
            q = min(1.0, t["age"] / 0.3) * min(1.0, max(0.0, (2.7 - t["age"]) / 0.3))
            r = t["r"] * S * q
            if r > 4:
                g.disc(x, y, r, "#12052B", 0.62)
                for i in range(3):
                    a = 1 - (clk * 0.9 + i / 3) % 1
                    g.disc(x, y, r * a, "#C084FC", 0.75 * (1 - a), 4)
                for i in range(10):                       # bụi xoáy vào tâm
                    a, d = clk * 5 + i * 0.628, 1 - (clk * 0.8 + i * 0.37) % 1
                    g.glow(x + math.cos(a) * r * d, y + math.sin(a) * r * d, 12, "#E0B3FF", 0.9 * (1 - d) + 0.2)
                g.img("b_hoden", x, y, r * 1.35, clk * 420 % 360)
        elif k == B.METEOR:
            q = 0.6 + 0.4 * math.sin(clk * 22)
            g.disc(x, y, t["r"] * S, "#FF3B1F", 0.22)
            g.disc(x, y, t["r"] * S, "#FF7A1F", q, 4)
            g.disc(x, y, t["r"] * S * min(1, t["age"]), "#FFD23D", 0.8, 3)

    def _meteor(self, t):
        left, (x, y) = t["age"], self.at(t["x"], t["y"])
        if left < 0.75:
            mx, my = x + left * 260, y - left * 760
            for i in range(5):
                self.g.glow(mx + i * 14, my - i * 40, 44 - i * 6, "#FF6A1F", 0.9 - i * 0.15)
            self.g.img("meteor", mx, my, 78, self.clock * 300 % 360)
