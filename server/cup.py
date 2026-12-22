"""Giải đấu 4 người: hai trận bán kết diễn ra cùng lúc, hai người thắng gặp nhau ở chung kết, người thua ngồi xem."""

from __future__ import annotations

from typing import Callable, List, Optional

from common import config as C
from server.room import Room


class Cup(Room):
    """Nhìn từ ngoài, giải đấu cũng là một phòng (có mã, có chủ phòng). Bên trong nó tự mở các phòng 1 đấu 1 cho từng trận."""

    def __init__(self, rid: int, send: Callable, on_finish: Callable, quick=False, seed=None):
        super().__init__(rid, "cup", send, on_finish, quick, seed)
        self.prize: Callable[[int, int, bool], dict] = lambda uid, place, full: {}
        self.count = 0                                    # để mỗi trận con có một số hiệu riêng
        self._clear()

    def _clear(self):
        self.stage = 0                                    # 0 = bán kết, 1 = chung kết
        self.ties: List[dict] = []                        # từng cặp đấu: a, b, người thắng, tỉ số tim
        self.games: List[Room] = []                       # các trận đang diễn ra
        self.who: dict = {}                               # thông tin người chơi lúc bốc thăm, giữ cả người đã bỏ giải
        self.champion: Optional[int] = None
        self.prizes: dict = {}

    def state(self) -> dict:
        return {**super().state(), "stage": self.stage, "ties": self.ties, "who": self.who, "champion": self.champion, "prizes": self.prizes}

    # ------------------------------------------------------------ bốc thăm, mở trận
    def start(self) -> str:
        if self.phase != "lobby":
            return "Giải đang diễn ra"
        if len(self.players) != self.size:
            return "Giải cần đủ 4 người. Bạn có thể thêm máy"
        self._clear()
        ids = list(self.players)
        self.rng.shuffle(ids)
        self.who = {pid: self.players[pid].info() for pid in ids}
        self.ties = [self._tie(*ids[:2]), self._tie(*ids[2:])]
        self._to_bracket()
        return ""

    @staticmethod
    def _tie(a, b) -> dict:
        return {"a": a, "b": b, "win": None, "score": None}

    def _to_bracket(self):
        self.phase, self.timer = "bracket", C.CUP_WAIT
        self.sync()

    def _launch(self):
        self.phase = "play"
        names = ("Bán kết 1", "Bán kết 2", "Chung kết")
        for i, tie in list(enumerate(self.ties))[-1 if self.stage else 0:]:
            here = [pid for pid in (tie["a"], tie["b"]) if pid in self.players]
            if len(here) < 2:                             # đối thủ đã bỏ giải: đi tiếp không cần đấu
                tie["win"] = here[0] if here else None
                continue
            self.count += 1
            game = Room(self.id * 100 + self.count, "1v1", self._send, self._on_finish)
            game.label, game.cup, game.rng, game.spend_gems = "cup", {"name": names[i], "tie": i}, self.rng, self.spend_gems
            for team, pid in enumerate((tie["a"], tie["b"])):
                game.players[pid] = self.players[pid]
                self.players[pid].team = team
            self.games.append(game)
        busy = {pid for g in self.games for pid in g.players}
        if self.games:
            self.games[0].watchers = [p.pid for p in self.players.values() if not p.bot and p.pid not in busy]
        for game in self.games:
            game.start()

    def _watch(self, pid: int, game: Room):
        """Cho một người vào xem trận đang diễn ra."""
        game.watchers.append(pid)
        self._send(pid, game.state())
        if game.phase == "aim" and game.last_reveal:
            self._send(pid, game.last_reveal)

    # ------------------------------------------------------------ hết trận, hết vòng
    def _settle(self, game: Room):
        """Ghi kết quả một trận vào bảng đấu."""
        tie = self.ties[game.cup["tie"]]
        team = {tie["a"]: 0, tie["b"]: 1}
        tie["win"] = next(pid for pid, t in team.items() if t == game.win)
        tie["score"] = list(game.hearts)
        game.closed, game.timer = True, C.CUP_RESULT

    def _advance(self):
        if self.stage == 0:
            self.stage = 1
            self.ties.append(self._tie(self.ties[0]["win"], self.ties[1]["win"]))
            here = [pid for pid in (self.ties[2]["a"], self.ties[2]["b"]) if pid in self.players]
            if len(here) == 2:
                return self._to_bracket()
            self.ties[2]["win"] = here[0] if here else None
        last = self.ties[2]
        self.champion = last["win"]
        full = self.humans > 1
        for pid in (last["a"], last["b"]):
            p = self.players.get(pid)
            if p and not p.bot:
                self.prizes[pid] = self.prize(p.uid, 1 if pid == self.champion else 2, full)
        self.phase, self.timer = "podium", C.CUP_PODIUM
        self.sync()

    def again(self, pid: int):
        if self.phase == "podium" and not self.quick:
            self._clear()
            self.phase, self.timer = "lobby", 0.0
            for i, p in enumerate(self.players.values()):
                p.team = i % 2
            self.sync()

    def update(self):
        if self.phase == "lobby":
            return
        self.timer -= C.DT
        if self.phase == "bracket" and self.timer <= 0:
            self._launch()
        elif self.phase == "play":
            for game in list(self.games):
                if game.phase != "result":
                    game.update()
                if game.phase == "result":
                    if not game.closed:
                        self._settle(game)
                    game.timer -= C.DT
                    if game.timer <= 0:
                        self.games.remove(game)
                        free = [pid for pid in [*game.players, *game.watchers] if pid in self.players and not self.players[pid].bot]
                        if self.games:
                            for pid in free:
                                self._watch(pid, self.games[0])
            if not self.games:
                self._advance()
        elif self.phase == "podium" and self.timer <= 0:
            if self.quick:
                self.closed = True
            else:
                self.again(0)

    # ------------------------------------------------------------ chuyển lệnh của người chơi vào đúng trận
    def _game_of(self, pid: int) -> Optional[Room]:
        return next((g for g in self.games if pid in g.players), None)

    def choose(self, pid: int, ball: str):
        game = self._game_of(pid)
        if game:
            game.choose(pid, ball)

    def reroll(self, pid: int):
        game = self._game_of(pid)
        if game:
            game.reroll(pid)

    def set_aim(self, pid: int, angle: float, lock: bool):
        game = self._game_of(pid)
        if game:
            game.set_aim(pid, angle, lock)

    def remove(self, pid: int):
        if self.phase == "lobby":
            return super().remove(pid)
        p = self.players.pop(pid, None)
        if p is None:
            return None
        if self.host == pid:
            self.host = next((q.pid for q in self.players.values() if not q.bot), None)
        for g in self.games:
            if pid in g.watchers:
                g.watchers.remove(pid)
        if self.humans == 0:
            self.closed = True
            return None
        game = self._game_of(pid)
        if game:
            del game.players[pid]
            if game.phase != "result":
                game._finish(1 - p.team, quitter=p)       # bỏ giải giữa trận: đối thủ đi tiếp
        elif self.phase in ("bracket", "podium"):
            self.sync()
        return None

    def feeds(self):
        for game in self.games:
            yield from game.feeds()
