"""Một phòng đấu: chờ -> chọn bi -> ngắm hướng -> đấu -> mất tim -> ... -> kết quả."""

from __future__ import annotations

import math
import random
from typing import Callable, Dict, List, Optional

from common import config as C
from common import protocol as P
from server.battle import Battle, start_spots

BOT_NAMES = ["Tí Bi Ve", "Cô Ba Lăn", "Bảy Nảy", "Sáu Tròn", "Tư Xoáy", "Út Lốc"]


class Player:
    def __init__(self, pid: int, name: str, uid: Optional[int], balls: dict, level=1, finisher="lua", favorite="sat", look=0):
        self.pid, self.name, self.uid, self.balls = pid, name, uid, balls      # balls: {mã bi: số bản đang có}
        self.level, self.finisher, self.favorite, self.look = level, finisher, favorite, look
        self.team = 0
        self.offer: List[str] = []
        self.pick: Optional[str] = None
        self.rerolled = False
        self.any_left = 1                                 # mỗi trận một lần được chọn bi bất kỳ trong kho
        self.aim: Optional[float] = None
        self.locked = False
        self.wait = 0.0                                   # máy giả vờ suy nghĩ
        self.dealt = 0.0
        self.used: List[str] = []                         # bi đã dùng qua từng hiệp, để ghi lịch sử đấu

    @property
    def bot(self) -> bool:
        return self.uid is None

    def info(self) -> dict:
        return {"pid": self.pid, "name": self.name, "bot": self.bot, "team": self.team, "level": self.level, "favorite": self.favorite,
                "finisher": self.finisher, "look": self.look}


class Room:
    def __init__(self, rid: int, mode: str, send: Callable[[int, dict], None], on_finish: Callable, quick=False, seed=None):
        self.id, self.mode, self.quick, self._send, self._on_finish = rid, mode, quick, send, on_finish
        self.size = 2 if mode == "1v1" else 4
        self.rng = random.Random(seed)
        self.players: Dict[int, Player] = {}
        self.host: Optional[int] = None
        self.phase, self.timer, self.round, self.tick = "lobby", 0.0, 0, 0
        self.hearts = [C.HEARTS, C.HEARTS]
        self.battle: Optional[Battle] = None
        self.over: Optional[float] = None
        self.closed = False
        self.win: Optional[int] = None
        self.label = mode                                 # tên chế độ ghi vào lịch sử
        self.watchers: List[int] = []                     # người ngồi xem (trong giải đấu)
        self.cup: Optional[dict] = None                   # trận này thuộc vòng nào của giải
        self.last_reveal: Optional[dict] = None
        self.spend_gems: Callable[[int, int], None] = lambda uid, n: None

    # ------------------------------------------------------------ gửi tin
    def broadcast(self, packet: dict):
        for p in list(self.players.values()):
            if not p.bot:
                self._send(p.pid, packet)
        for pid in self.watchers:
            self._send(pid, packet)

    def state(self) -> dict:
        return {"type": "room", "id": self.id, "mode": self.mode, "quick": self.quick, "host": self.host, "phase": self.phase,
                "left": round(max(0.0, self.timer), 2), "round": self.round, "hearts": self.hearts, "size": self.size,
                "ready": [p.pid for p in self.players.values() if (p.pick if self.phase == "pick" else p.locked)],
                "players": [p.info() for p in self.players.values()], "cup": self.cup}

    def sync(self):
        self.broadcast(self.state())

    def summary(self) -> dict:
        host = self.players.get(self.host)
        return {"id": self.id, "mode": self.mode, "phase": self.phase, "count": len(self.players), "size": self.size,
                "host": host.name if host else "?"}

    @property
    def humans(self) -> int:
        return sum(not p.bot for p in self.players.values())

    # ------------------------------------------------------------ vào, ra
    def add(self, p: Player) -> bool:
        if self.phase != "lobby" or len(self.players) >= self.size:
            return False
        teams = [q.team for q in self.players.values()]
        p.team = 0 if teams.count(0) <= teams.count(1) else 1
        self.players[p.pid] = p
        if self.host is None and not p.bot:
            self.host = p.pid
        self.sync()
        return True

    def add_bot(self):
        pid = next(i for i in range(200, 250) if i not in self.players)
        name = self.rng.choice([n for n in BOT_NAMES if n not in {p.name for p in self.players.values()}])
        names, weights = C.BALL_IDS, [C.RARITY[C.BALLS[b]["rarity"]]["box"] for b in C.BALL_IDS]
        balls = {b: 1 for b in self.rng.choices(names, weights, k=9)}
        for b in C.STARTERS:
            balls.setdefault(b, 1)
        human = max((p.level for p in self.players.values() if not p.bot), default=1)
        self.add(Player(pid, name, None, balls, max(1, human + self.rng.randint(-1, 1)), self.rng.choice(list(C.FINISHERS)),
                        self.rng.choice(list(balls)), self.rng.choice([i for i in range(8) if i not in {p.look for p in self.players.values()}])))

    def remove_bot(self):
        bots = [p.pid for p in self.players.values() if p.bot]
        if bots and self.phase == "lobby":
            del self.players[bots[-1]]
            self.sync()

    def swap_team(self, pid: int):
        p = self.players.get(pid)
        if p and self.phase == "lobby" and self.mode == "2v2":
            p.team = 1 - p.team
            self.sync()

    def remove(self, pid: int):
        p = self.players.pop(pid, None)
        if p is None:
            return
        if self.host == pid:
            self.host = next((q.pid for q in self.players.values() if not q.bot), None)
        if self.humans == 0:
            self.closed = True
        elif self.phase in ("lobby", "result"):
            self.sync()
        else:                                             # bỏ trận: đội kia thắng
            self._finish(1 - p.team, quitter=p)

    # ------------------------------------------------------------ vòng đời trận
    def start(self) -> str:
        teams = [p.team for p in self.players.values()]
        if self.phase != "lobby":
            return "Trận đấu đang diễn ra"
        if len(teams) != self.size or teams.count(0) != teams.count(1):
            return "Cần đủ người và hai đội bằng nhau. Bạn có thể thêm máy"
        self.hearts, self.round = [C.HEARTS, C.HEARTS], 0
        for p in self.players.values():
            p.any_left, p.dealt, p.used = 1, 0.0, []
        self._to_pick()
        return ""

    def _to_pick(self):
        self.phase, self.timer, self.battle = "pick", C.PICK_TIME, None
        self.round += 1
        for p in self.players.values():
            p.pick, p.aim, p.locked, p.rerolled = None, None, False, False
            p.wait = self.rng.uniform(1.5, 4.0)
        self.sync()
        for p in self.players.values():
            self._deal(p)

    def _deal(self, p: Player):
        """Bốc 3 bi khác nhau từ kho của chính người chơi."""
        p.offer = self.rng.sample(sorted(p.balls), min(3, len(p.balls)))
        if not p.bot:
            self._send(p.pid, {"type": "offer", "balls": p.offer, "rerolled": p.rerolled, "any": p.any_left})

    def reroll(self, pid: int):
        p = self.players.get(pid)
        if p and self.phase == "pick" and not p.pick and not p.rerolled:
            self.spend_gems(p.uid, C.REROLL_GEMS)            # thiếu ngọc thì báo lỗi và dừng ở đây
            p.rerolled = True
            self._deal(p)

    def choose(self, pid: int, ball: str):
        p = self.players.get(pid)
        if p is None or self.phase != "pick" or p.pick or ball not in p.balls:
            return
        if ball not in p.offer:
            if p.any_left <= 0:
                return
            p.any_left -= 1
        p.pick = ball
        self.sync()                                       # chỉ báo "đã chọn", không cho biết chọn bi nào

    def set_aim(self, pid: int, angle: float, lock: bool):
        p = self.players.get(pid)
        if p and self.phase == "aim" and not p.locked and isinstance(angle, (int, float)) and math.isfinite(angle):
            p.aim = float(angle) % (2 * math.pi)
            if lock:
                p.locked = True
                self.sync()

    def _fighters(self) -> List[dict]:
        return [dict(owner=p.pid, team=p.team, kind=p.pick, level=C.level_of(p.balls.get(p.pick, 1)), aim=p.aim)
                for p in self.players.values()]

    def _to_aim(self):
        self.phase, self.timer = "aim", C.AIM_TIME
        fs = self._fighters()
        for p in self.players.values():
            p.wait = self.rng.uniform(1.0, 2.5)
            p.used.append(p.pick)
        self.sync()
        self.last_reveal = {"type": "reveal", "balls": [dict(f, x=x, y=y) for f, (x, y) in zip(fs, start_spots([f["team"] for f in fs]))]}
        self.broadcast(self.last_reveal)

    def _to_fight(self):
        self.battle = Battle(self._fighters(), self._event, self.rng)
        self.phase, self.timer, self.over, self.tick = "countdown", C.COUNTDOWN, None, 0
        self.sync()

    def _event(self, e: dict):
        e["t"] = round(self.battle.t, 2)
        self.broadcast({"type": "ev", **e})

    def _end_round(self):
        b = self.battle
        alive = b.teams_alive()
        a, c = b.health(0), b.health(1)
        win = next(iter(alive)) if len(alive) == 1 else (0 if a > c else 1 if c > a else None)
        for p in self.players.values():
            p.dealt += sum(q.dealt for q in b.balls.values() if q.owner == p.pid)
        if win is not None:
            self.hearts[1 - win] -= 1
        self.phase, self.timer = "round_end", C.ROUND_END_TIME
        self.sync()
        self.broadcast({"type": "round_end", "win": win, "hearts": self.hearts,
                        "by": next((q.uid for q in b.balls.values() if q.main and q.alive and q.team == win), 0)})

    def _finish(self, win: Optional[int], quitter: Optional[Player] = None):
        self.phase, self.timer, self.battle = "result", C.RESULT_TIME, None
        everyone = list(self.players.values()) + ([quitter] if quitter else [])
        if win is None:
            win = self.rng.randint(0, 1)                   # hòa sau 9 hiệp: bốc thăm
        self.win = win
        rewards = self._on_finish(self, win, everyone)
        rows = [{**p.info(), "won": p.team == win, "dealt": round(p.dealt), "reward": rewards.get(p.uid) if p.uid else None} for p in everyone]
        self.sync()
        self.broadcast({"type": "result", "win": win, "hearts": self.hearts, "rows": rows, "quit": quitter.name if quitter else ""})

    def again(self, pid: int):
        """Chủ phòng bạn bè bấm Đấu lại: cả phòng về màn chờ."""
        if self.phase == "result" and not self.quick:
            self.phase, self.timer = "lobby", 0.0
            self.sync()

    # ------------------------------------------------------------ mỗi nhịp 1/30 giây
    def update(self):
        dt = C.DT
        if self.phase == "lobby":
            return
        self.timer -= dt
        ps = list(self.players.values())
        if self.phase == "pick":
            for p in ps:
                if p.bot and not p.pick:
                    p.wait -= dt
                    if p.wait <= 0:
                        self.choose(p.pid, max(p.offer, key=lambda b: C.RARITIES.index(C.BALLS[b]["rarity"]) + self.rng.random() * 1.6))
                elif not p.pick and self.timer <= 0:
                    p.pick = self.rng.choice(p.offer)      # hết giờ thì chọn giúp
            if all(p.pick for p in ps):
                self._to_aim()
        elif self.phase == "aim":
            for p in ps:
                if p.bot and not p.locked:
                    p.wait -= dt
                    if p.wait <= 0:
                        self.set_aim(p.pid, self.rng.uniform(-1.1, 1.1) + (0 if p.team == 0 else math.pi), True)
            if all(p.locked for p in ps) or self.timer <= 0:
                self._to_fight()
        elif self.phase == "countdown":
            if self.timer <= 0:
                self.phase, self.timer = "fight", C.ROUND_TIME
                self.sync()
        elif self.phase == "fight":
            self.battle.update()
            self.tick += 1
            if self.over is None and (len(self.battle.teams_alive()) < 2 or self.timer <= 0):
                self.over = 1.1                           # để mọi người kịp nhìn cú kết liễu
            if self.over is not None:
                self.over -= dt
                if self.over <= 0:
                    self._end_round()
        elif self.phase == "round_end":
            if self.timer <= 0:
                if min(self.hearts) <= 0 or self.round >= C.MAX_ROUNDS:
                    a, b = self.hearts
                    self._finish(0 if a > b else 1 if b > a else None)
                else:
                    self._to_pick()
        elif self.phase == "result" and self.timer <= 0:
            if self.quick:
                self.closed = True
            else:
                self.again(self.host)

    def snapshot(self) -> Optional[bytes]:
        return P.pack_snapshot(self.tick, self.battle) if self.battle and self.phase in ("countdown", "fight") else None

    def feeds(self):
        """Ảnh chụp trận đấu và những người cần nhận nó."""
        snap = self.snapshot()
        if snap:
            yield snap, [p.pid for p in self.players.values() if not p.bot] + self.watchers
