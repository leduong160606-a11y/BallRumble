"""Luật đấu: bi tự lăn, tự nảy, tự tung kỹ năng. Không dính tới mạng nên mô phỏng hàng nghìn trận để cân bằng được."""

from __future__ import annotations

import math
import random
from collections import deque
from typing import Dict, List, Optional

from common import config as C

F_ALIVE, F_SLOW, F_FROZEN, F_BURN, F_POISON, F_SHIELD, F_PULL, F_DASH, F_HIDE, F_LASER, F_REBORN, F_CHARGED = (1 << i for i in range(12))
# loại vật thể trên sàn (số gửi qua mạng)
SHOT, BULLET, FIREBALL, MINE, FLAME, HOLE, METEOR = 1, 2, 3, 4, 5, 6, 7


def start_spots(teams: List[int]) -> List[tuple]:
    """Chỗ xuất phát: đội thứ nhất bên trái, đội thứ hai bên phải."""
    left, out = min(teams), []
    for i, t in enumerate(teams):
        row, n = teams[:i].count(t), teams.count(t)
        out.append((-C.START_X if t == left else C.START_X, (row - (n - 1) / 2) * 5.0))
    return out


class Ball:
    def __init__(self, uid: int, owner: int, team: int, kind: str, level: int, x: float, y: float, main=True):
        b = C.BALLS[kind]
        k = C.stat_scale(level)
        self.uid, self.owner, self.team, self.kind, self.level, self.main = uid, owner, team, kind, level, main
        self.x, self.y, self.vx, self.vy = x, y, 0.0, 0.0
        self.r = C.BALL_R if main else 0.55
        self.mass = b["mass"] if main else 0.45
        self.max_hp = b["hp"] * k * (1 if main else 0.22)
        self.hp = self.max_hp
        self.atk = b["atk"] * k * (1 if main else 0.5)
        self.speed = b["speed"] * (1 if main else 1.15)
        self.cd = b["cd"] * 0.6
        self.alive = True
        self.slow = self.frozen = self.burn = self.poison_t = self.shield = self.pull = self.dash = self.hide = self.laser = 0.0
        self.burn_dps = 0.0
        self.poison = self.bounces = 0
        self.laser_a = 0.0
        self.burst = 0
        self.burst_t = 0.0
        self.split = 0
        self.reborn = False
        self.past: deque = deque(maxlen=3 * C.TICK)       # máu 3 giây gần nhất (Bi Đồng Hồ)
        self.orbit_a = 0.0
        self.dealt = 0.0

    def flags(self) -> int:
        pairs = ((self.alive, F_ALIVE), (self.slow > 0, F_SLOW), (self.frozen > 0, F_FROZEN), (self.burn > 0, F_BURN),
                 (self.poison > 0, F_POISON), (self.shield > 0, F_SHIELD), (self.pull > 0, F_PULL),
                 (self.dash > 0, F_DASH), (self.hide > 0, F_HIDE), (self.laser > 0, F_LASER),
                 (self.reborn, F_REBORN), (self.kind == "caosu" and self.bounces >= 3, F_CHARGED))
        return sum(f for on, f in pairs if on)


class Thing:
    """Đạn, mìn, vệt lửa, hố đen, thiên thạch."""
    __slots__ = ("uid", "kind", "team", "owner", "x", "y", "vx", "vy", "r", "dmg", "life", "t", "bounce", "src")

    def __init__(self, uid, kind, src: Ball, x, y, vx=0.0, vy=0.0, r=0.3, dmg=0.0, life=3.0, bounce=0):
        self.uid, self.kind, self.team, self.owner, self.src = uid, kind, src.team, src.uid, src
        self.x, self.y, self.vx, self.vy, self.r, self.dmg, self.life, self.t, self.bounce = x, y, vx, vy, r, dmg, life, 0.0, bounce


class Battle:
    MAX_THINGS = 46

    def __init__(self, fighters: List[dict], emit=lambda e: None, rng: Optional[random.Random] = None):
        """fighters: [{owner, team, kind, level, aim}] – aim là góc lăn ban đầu (radian), do người chơi ngắm."""
        self.rng = rng or random.Random()
        self.emit = emit
        self.t = 0.0
        self.uid = 0
        self.balls: Dict[int, Ball] = {}
        self.things: Dict[int, Thing] = {}
        self.hit_cd: Dict[tuple, float] = {}
        self.acc: Dict[tuple, float] = {}                 # gom sát thương nhỏ để hiện một con số
        self.acc_t = 0.0
        self.settled = False
        for f, (x, y) in zip(fighters, start_spots([f["team"] for f in fighters])):
            b = self._ball(f["owner"], f["team"], f["kind"], f["level"], x, y)
            a = f.get("aim")
            if a is None:
                a = self.rng.uniform(-0.9, 0.9) + (0 if x < 0 else math.pi)
            b.vx, b.vy = math.cos(a) * b.speed, math.sin(a) * b.speed

    # ------------------------------------------------------------ tiện ích
    def _id(self) -> int:
        self.uid = self.uid % 60000 + 1
        return self.uid

    def _ball(self, *args, **kw) -> Ball:
        b = Ball(self._id(), *args, **kw)
        self.balls[b.uid] = b
        return b

    def _thing(self, *args, **kw):
        if len(self.things) < self.MAX_THINGS:
            t = Thing(self._id(), *args, **kw)
            self.things[t.uid] = t

    def living(self) -> List[Ball]:
        return [b for b in self.balls.values() if b.alive]

    def foes(self, b) -> List[Ball]:
        return [q for q in self.living() if q.team != b.team]

    def nearest(self, b) -> Optional[Ball]:
        fs = self.foes(b)
        return min(fs, key=lambda q: math.hypot(q.x - b.x, q.y - b.y) - (2.0 if q.main else 0)) if fs else None

    def teams_alive(self) -> set:
        return {b.team for b in self.balls.values() if b.alive and b.main}

    def storm(self) -> float:
        """Hệ số bão: 1 lúc đầu, tăng dần để hiệp nào cũng kết thúc."""
        return 1.0 + max(0.0, self.t - C.STORM_AT) * 0.07

    def health(self, team) -> float:
        bs = [b for b in self.balls.values() if b.team == team and b.main]
        return sum(b.hp / b.max_hp for b in bs) / max(1, len(bs))

    # ------------------------------------------------------------ một nhịp 1/30 giây
    def update(self):
        dt = C.DT / C.SUBSTEPS
        for b in self.living():
            self._status(b, C.DT)
            if b.alive and b.frozen <= 0:
                self._skill(b, C.DT)
        for _ in range(C.SUBSTEPS):
            self.t += dt
            for b in self.living():
                self._move(b, dt)
            self._contacts()
            self._things(dt)
        for k in [k for k, v in self.hit_cd.items() if v <= self.t]:
            del self.hit_cd[k]
        self.acc_t -= C.DT
        if self.acc_t <= 0:
            self.acc_t = 0.3
            self.flush()

    def _status(self, b: Ball, dt: float):
        b.past.append(b.hp)
        for n in ("slow", "frozen", "shield", "pull", "dash", "hide"):
            v = getattr(b, n)
            if v > 0:
                setattr(b, n, max(0.0, v - dt))
        if b.burn > 0:
            b.burn -= dt
            self.damage(b, b.burn_dps * dt, None, "burn", True)
        if b.poison and b.alive:
            b.poison_t -= dt
            self.damage(b, b.poison * 4.4 * dt, None, "poison", True)
            if b.poison_t <= 0:
                b.poison = 0
        if b.kind == "rau" and b.main and b.alive:
            self.heal(b, 9.0 * dt)
        if self.t > C.STORM_AT and b.alive:
            self.damage(b, b.max_hp * 0.0032 * (self.t - C.STORM_AT) * dt, None, "storm", True)

    def _move(self, b: Ball, dt: float):
        if b.frozen > 0:
            k = max(0.0, 1 - 6 * dt)
            b.vx *= k
            b.vy *= k
        else:
            v = math.hypot(b.vx, b.vy)
            if v < 0.01:
                a = self.rng.uniform(0, 6.283)
                b.vx, b.vy, v = math.cos(a), math.sin(a), 1.0
            q = self.nearest(b)
            if q and self.t > 1.5:                       # khẽ bẻ lái về phía đối thủ, để cú ngắm có ý nghĩa nhưng không bao giờ lạc nhau
                a = math.atan2(q.y - b.y, q.x - b.x)
                cur = math.atan2(b.vy, b.vx)
                diff = (a - cur + math.pi) % (2 * math.pi) - math.pi
                cur += max(-1.0, min(1.0, diff)) * (2.6 if b.dash > 0 else min(0.9, self.t * 0.06)) * dt
                b.vx, b.vy = math.cos(cur) * v, math.sin(cur) * v
            goal = b.speed * (0.45 if b.slow > 0 else 1.0) * (1.9 if b.dash > 0 else 1.0) * min(1.5, self.storm())
            v2 = v + (goal - v) * min(1.0, (1.2 if v > goal else 3.5) * dt)
            b.vx *= v2 / v
            b.vy *= v2 / v
        b.x += b.vx * dt
        b.y += b.vy * dt
        self._walls(b)

    def _walls(self, o) -> bool:
        """Nảy vào bốn bức tường."""
        hit = False
        lim = C.HALF - o.r
        for axis, v in (("x", "vx"), ("y", "vy")):
            p = getattr(o, axis)
            if abs(p) > lim:
                setattr(o, axis, math.copysign(lim, p))
                if getattr(o, v) * p > 0:
                    setattr(o, v, -getattr(o, v))
                    hit = True
        if hit and isinstance(o, Ball) and o.kind == "caosu":
            o.bounces = min(8, o.bounces + 1)
        return hit

    def _contacts(self):
        bs = [b for b in self.living() if b.hide <= 0]
        for i, a in enumerate(bs):
            for b in bs[i + 1:]:
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy)
                need = a.r + b.r
                if d >= need or not (a.alive and b.alive):
                    continue
                nx, ny = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
                push, m = need - d, a.mass + b.mass
                a.x -= nx * push * b.mass / m
                a.y -= ny * push * b.mass / m
                b.x += nx * push * a.mass / m
                b.y += ny * push * a.mass / m
                closing = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
                if closing > 0:
                    j = 2.0 * closing / (1 / a.mass + 1 / b.mass)
                    a.vx -= nx * j / a.mass
                    a.vy -= ny * j / a.mass
                    b.vx += nx * j / b.mass
                    b.vy += ny * j / b.mass
                if a.team == b.team or (a.uid, b.uid) in self.hit_cd:
                    continue
                self.hit_cd[(a.uid, b.uid)] = self.t + 0.28
                k = max(0.75, min(1.5, closing / 13.0))
                self.emit({"e": "clash", "x": round((a.x + b.x) / 2, 2), "y": round((a.y + b.y) / 2, 2), "k": round(k, 2)})
                self._strike(a, b, k)
                self._strike(b, a, k)
        for b in bs:                                     # đẩy nhau sát tường thì kéo lại vào trong sàn
            self._walls(b)

    def _strike(self, a: Ball, q: Ball, k: float):
        """Bi a đâm trúng bi q."""
        if a.frozen > 0 or a.hp <= 0:
            return
        dmg = a.atk * k
        if a.pull > 0:
            dmg *= 1.5
        if a.dash > 0:
            dmg *= 2.3
            a.dash = 0.0
        if a.kind == "nuocda" and q.slow > 0:
            dmg *= 1.45
        if a.kind == "caosu":
            dmg *= 1 + 0.18 * a.bounces
            a.bounces = 0
        done = self.damage(q, dmg, a, "hit")
        if q.kind == "gai" and q.main and done > 0:
            self.damage(a, done * 0.35, q, "thorn")
        if done <= 0:
            return
        if a.kind == "dia":
            self.heal(a, done * 0.65, show=True)
        elif a.kind == "nuocda":
            q.slow = max(q.slow, 1.8)
        elif a.kind == "noc":
            q.poison, q.poison_t = min(6, q.poison + 1), 5.0
        elif a.kind == "phuonghoang":
            q.burn, q.burn_dps = 2.2, 15.0

    # ------------------------------------------------------------ máu
    def damage(self, q: Ball, amount: float, src: Optional[Ball], kind: str, batch=False) -> float:
        if not q.alive or amount <= 0 or self.settled:
            return 0.0
        if q.shield > 0 and kind != "storm":
            if not batch:
                self.emit({"e": "block", "id": q.uid})
            return 0.0
        if kind != "storm":
            amount *= self.storm()
        if q.kind == "sat":
            amount *= 0.85
        amount = min(amount, q.hp)
        q.hp -= amount
        if src:
            src.dealt += amount
        key = (q.uid, kind)
        self.acc[key] = self.acc.get(key, 0.0) + amount
        if not batch or q.hp <= 0:
            self.flush(key)
        if q.kind == "phanthan" and q.main and q.hp > 0:
            while q.split < 2 and q.hp < q.max_hp * (0.70, 0.35)[q.split]:
                q.split += 1
                self._split(q)
        if q.hp <= 0:
            self._die(q)
        return amount

    def flush(self, only=None):
        for key in ([only] if only else list(self.acc)):
            v = self.acc.pop(key, 0.0)
            if v > 0:
                self.emit({"e": "dmg", "id": key[0], "k": key[1], "v": round(v / C.HP_SHOW, 1)})

    def heal(self, b: Ball, amount: float, show=False):
        amount = min(amount, b.max_hp - b.hp)
        if amount > 0 and b.alive:
            b.hp += amount
            if show and amount >= 1:
                self.emit({"e": "heal", "id": b.uid, "v": round(amount / C.HP_SHOW, 1)})

    def _die(self, b: Ball):
        if b.kind == "phuonghoang" and b.main and not b.reborn:
            b.reborn = True
            b.hp = b.max_hp * 0.42
            b.shield = 0.8
            b.burn = b.poison = b.frozen = 0
            self.emit({"e": "reborn", "id": b.uid})
            self._blast(b, b.x, b.y, 4.2, 55, "fire")
            return
        b.alive = False
        b.hp = 0.0
        self.emit({"e": "die", "id": b.uid, "x": round(b.x, 2), "y": round(b.y, 2)})
        if b.main:
            for q in self.balls.values():
                if q.owner == b.owner and not q.main and q.alive:
                    q.alive = False
                    self.emit({"e": "die", "id": q.uid, "x": round(q.x, 2), "y": round(q.y, 2)})
            if len(self.teams_alive()) < 2:
                self.settled = True

    def _split(self, b: Ball):
        a = self.rng.uniform(0, 6.283)
        for i in range(2):
            q = self._ball(b.owner, b.team, b.kind, b.level, b.x, b.y, main=False)
            q.vx, q.vy = math.cos(a + i * math.pi) * q.speed, math.sin(a + i * math.pi) * q.speed
            q.x += q.vx * 0.05
            q.y += q.vy * 0.05
        self.emit({"e": "split", "id": b.uid})

    def _blast(self, src: Ball, x: float, y: float, r: float, dmg: float, kind: str):
        """Nổ trong bán kính r: càng gần tâm càng đau."""
        self.emit({"e": "boom", "x": round(x, 2), "y": round(y, 2), "r": r, "k": kind})
        for q in self.foes(src):
            d = math.hypot(q.x - x, q.y - y)
            if d < r + q.r and q.hide <= 0:
                self.damage(q, dmg * C.stat_scale(src.level) * (1 - 0.45 * d / (r + q.r)), src, "boom")
                if d > 0.05:
                    q.vx += (q.x - x) / d * 7
                    q.vy += (q.y - y) / d * 7

    # ------------------------------------------------------------ kỹ năng
    def _skill(self, b: Ball, dt: float):
        if not b.main:
            return
        q = self.nearest(b)
        if b.kind == "vetinh":                           # ba vệ tinh quệt trúng đối thủ
            b.orbit_a = (b.orbit_a + 3.4 * dt) % 6.2832
            for i in range(3):
                a = b.orbit_a + i * 2.0944
                ox, oy = b.x + math.cos(a) * 2.35, b.y + math.sin(a) * 2.35
                for f in self.foes(b):
                    key = (b.uid, f.uid, i)
                    if math.hypot(f.x - ox, f.y - oy) < f.r + 0.42 and key not in self.hit_cd:
                        self.hit_cd[key] = self.t + 0.55
                        self.damage(f, 26 * C.stat_scale(b.level), b, "orbit")
        if b.laser > 0:
            b.laser -= dt
            b.laser_a += 3.9 * dt
            fx, fy = math.cos(b.laser_a), math.sin(b.laser_a)
            for f in self.foes(b):
                dx, dy = f.x - b.x, f.y - b.y
                if dx * fx + dy * fy > 0 and abs(dx * fy - dy * fx) < f.r + 0.15:
                    self.damage(f, 330 * C.stat_scale(b.level) * dt, b, "laser", True)
        if b.pull > 0:
            for f in self.foes(b):
                dx, dy = b.x - f.x, b.y - f.y
                d = math.hypot(dx, dy) or 1.0
                f.vx += dx / d * 42 * dt
                f.vy += dy / d * 42 * dt
        if b.burst > 0:
            b.burst_t -= dt
            if b.burst_t <= 0 and q:
                b.burst_t += 0.085
                b.burst -= 1
                self._shoot(b, q, BULLET, 19, 0.16, 9.0, spread=0.13)
        if C.BALLS[b.kind]["cd"] <= 0 or q is None:
            return
        b.cd -= dt * (0.5 if b.slow > 0 else 1.0)
        if b.cd > 0:
            return
        b.cd += C.BALLS[b.kind]["cd"]
        getattr(self, "_do_" + b.kind)(b, q)

    def _shoot(self, b, q, kind, speed, r, dmg, spread=0.0, life=2.6, bounce=0):
        lead = math.hypot(q.x - b.x, q.y - b.y) / speed * 0.7       # bắn đón đầu
        a = math.atan2(q.y + q.vy * lead - b.y, q.x + q.vx * lead - b.x) + self.rng.uniform(-spread, spread)
        self._thing(kind, b, b.x + math.cos(a) * b.r, b.y + math.sin(a) * b.r, math.cos(a) * speed, math.sin(a) * speed, r,
                    dmg * C.stat_scale(b.level), life, bounce)

    def _cast(self, b: Ball):
        self.emit({"e": "cast", "id": b.uid})

    def _do_phitieu(self, b, q):
        self._shoot(b, q, SHOT, 17, 0.32, 26, 0.06, 2.2, 1)
        self._cast(b)

    def _do_ot(self, b, q):
        self._thing(FLAME, b, b.x, b.y, r=0.95, dmg=20 * C.stat_scale(b.level), life=2.3)

    def _do_lienthanh(self, b, q):
        b.burst, b.burst_t = 7, 0.0
        self._cast(b)

    def _do_min(self, b, q):
        self._thing(MINE, b, b.x, b.y, r=0.45, dmg=70, life=11.0)
        self._cast(b)

    def _do_rua(self, b, q):
        b.shield = 1.5
        self._cast(b)

    def _do_namcham(self, b, q):
        b.pull = 1.5
        self._cast(b)

    def _do_set(self, b, q):
        self.emit({"e": "bolt", "id": b.uid, "to": q.uid})
        self.damage(q, 46 * C.stat_scale(b.level), b, "bolt")
        q.frozen = max(q.frozen, 0.22)

    def _do_laser(self, b, q):
        b.laser = 1.65
        b.laser_a = math.atan2(q.y - b.y, q.x - b.x) - 1.0
        self._cast(b)

    def _do_bongdem(self, b, q):
        self.emit({"e": "vanish", "id": b.uid, "x": round(b.x, 2), "y": round(b.y, 2)})
        v = math.hypot(q.vx, q.vy) or 1.0
        lim = C.HALF - b.r - 0.2
        b.x = max(-lim, min(lim, q.x - q.vx / v * 3.0))
        b.y = max(-lim, min(lim, q.y - q.vy / v * 3.0))
        a = math.atan2(q.y - b.y, q.x - b.x)
        b.vx, b.vy = math.cos(a) * b.speed * 1.9, math.sin(a) * b.speed * 1.9
        b.hide, b.dash = 0.22, 1.5
        self._walls(b)

    def _do_hoden(self, b, q):
        self._thing(HOLE, b, q.x, q.y, r=3.1, dmg=42 * C.stat_scale(b.level), life=2.7)
        self._cast(b)

    def _do_rong(self, b, q):
        self._shoot(b, q, FIREBALL, 10.5, 0.42, 80, 0.0, 3.4)
        self._cast(b)

    def _do_baotuyet(self, b, q):
        self.emit({"e": "nova", "id": b.uid})
        for f in self.foes(b):
            if math.hypot(f.x - b.x, f.y - b.y) < 6.2 + f.r and f.shield <= 0:
                self.damage(f, 58 * C.stat_scale(b.level), b, "ice")
                f.frozen = 1.0

    def _do_dongho(self, b, q):
        old = max(b.past) if b.past else b.hp
        self.emit({"e": "rewind", "id": b.uid})
        self.heal(b, min(old - b.hp, b.max_hp * 0.24), show=True)
        q.slow = max(q.slow, 2.2)

    def _do_thienthach(self, b, q):
        for i in range(3):
            tx = q.x + q.vx * (0.35 + 0.2 * i) + self.rng.uniform(-1.2, 1.2)
            ty = q.y + q.vy * (0.35 + 0.2 * i) + self.rng.uniform(-1.2, 1.2)
            lim = C.HALF - 0.8
            self._thing(METEOR, b, max(-lim, min(lim, tx)), max(-lim, min(lim, ty)), r=2.6, dmg=105, life=0.85 + 0.28 * i)
        self._cast(b)

    # ------------------------------------------------------------ vật thể
    def _things(self, dt: float):
        for t in list(self.things.values()):
            t.t += dt
            t.life -= dt
            gone = t.life <= 0
            if t.kind in (SHOT, BULLET, FIREBALL):
                if t.kind == FIREBALL:                   # cầu lửa bẻ lái đuổi theo mục tiêu
                    q = self.nearest(t.src)
                    if q:
                        a, cur = math.atan2(q.y - t.y, q.x - t.x), math.atan2(t.vy, t.vx)
                        cur += max(-1, min(1, (a - cur + math.pi) % 6.2832 - math.pi)) * 3.0 * dt
                        v = math.hypot(t.vx, t.vy)
                        t.vx, t.vy = math.cos(cur) * v, math.sin(cur) * v
                t.x += t.vx * dt
                t.y += t.vy * dt
                if self._walls(t):
                    t.bounce -= 1
                    gone = gone or t.bounce < 0
                for q in self.living():
                    if q.team != t.team and q.hide <= 0 and math.hypot(q.x - t.x, q.y - t.y) < q.r + t.r:
                        if t.kind != FIREBALL:
                            self.damage(q, t.dmg, t.src, "shot")
                        gone = True
                        break
                if gone and t.kind == FIREBALL:
                    self._blast(t.src, t.x, t.y, 2.4, t.dmg, "fire")
            elif t.kind == MINE:
                if t.t > 0.5 and any(q.team != t.team and math.hypot(q.x - t.x, q.y - t.y) < q.r + t.r for q in self.living()):
                    self._blast(t.src, t.x, t.y, 2.2, t.dmg, "mine")
                    gone = True
            elif t.kind == FLAME:
                for q in self.living():
                    if q.team != t.team and math.hypot(q.x - t.x, q.y - t.y) < q.r * 0.6 + t.r:
                        if q.burn < 0.9:
                            q.burn = 1.1
                        q.burn_dps = t.dmg
            elif t.kind == HOLE:
                for q in self.living():
                    dx, dy = t.x - q.x, t.y - q.y
                    d = math.hypot(dx, dy)
                    if q.team != t.team and d < t.r + 1.6:
                        q.vx += dx / (d or 1) * 46 * dt
                        q.vy += dy / (d or 1) * 46 * dt
                        if d < t.r:
                            self.damage(q, t.dmg * dt, t.src, "hole", True)
            elif t.kind == METEOR and gone:
                self._blast(t.src, t.x, t.y, t.r, t.dmg, "meteor")
            if gone:
                self.things.pop(t.uid, None)
