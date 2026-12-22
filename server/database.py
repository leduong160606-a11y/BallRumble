"""Tài khoản, kho bi, hộp bi, nhiệm vụ và bảng xếp hạng, lưu bằng SQLite. Mọi phép tính ngẫu nhiên và tiền đều làm ở server."""

from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from typing import List, Optional

from common import config as C

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, hash BLOB NOT NULL,
    coins INTEGER NOT NULL CHECK (coins >= 0), gems INTEGER NOT NULL CHECK (gems >= 0), level INTEGER DEFAULT 1, xp INTEGER DEFAULT 0,
    trophies INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, matches INTEGER DEFAULT 0, boxes INTEGER DEFAULT 0, free_boxes INTEGER DEFAULT 0,
    pity_epic INTEGER DEFAULT 0, pity_legend INTEGER DEFAULT 0, favorite TEXT, finisher TEXT DEFAULT 'lua', look INTEGER DEFAULT 0,
    day TEXT DEFAULT '', streak INTEGER DEFAULT 0, claimed INTEGER DEFAULT 0, online INTEGER DEFAULT 0, gifts INTEGER DEFAULT 0, created REAL
);
CREATE TABLE IF NOT EXISTS inventory (user INTEGER, ball TEXT, copies INTEGER NOT NULL, PRIMARY KEY (user, ball));
CREATE TABLE IF NOT EXISTS finishers (user INTEGER, item TEXT, PRIMARY KEY (user, item));
CREATE TABLE IF NOT EXISTS quests (user INTEGER, quest TEXT, progress INTEGER DEFAULT 0, claimed INTEGER DEFAULT 0, PRIMARY KEY (user, quest));
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user INTEGER, expires REAL);
CREATE TABLE IF NOT EXISTS matches (id INTEGER PRIMARY KEY AUTOINCREMENT, played_at REAL, mode TEXT, rounds INTEGER, winners TEXT, losers TEXT);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user INTEGER NOT NULL, played_at REAL, mode TEXT, won INTEGER, rounds INTEGER, foes TEXT, mates TEXT,
    mine INTEGER, theirs INTEGER, balls TEXT, dealt INTEGER, coins INTEGER, trophies INTEGER, quit INTEGER
);
CREATE INDEX IF NOT EXISTS history_user ON history (user, id);
CREATE TABLE IF NOT EXISTS cups (user INTEGER PRIMARY KEY, won INTEGER NOT NULL);
"""
ROUNDS = 200_000                              # số vòng băm PBKDF2
SESSION_DAYS = 30


class GameError(Exception):
    """Lỗi do người chơi (sai mật khẩu, thiếu xu...), nội dung được hiện thẳng lên màn hình."""


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ROUNDS)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Database:
    def __init__(self, path: str, rng=None):
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.rng = rng or secrets.SystemRandom()  # ngẫu nhiên của hệ điều hành, không đoán trước được
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.executescript(SCHEMA)

    def close(self):
        with self.lock:
            self.db.close()

    @staticmethod
    def today() -> str:
        return datetime.date.today().isoformat()

    # ------------------------------------------------------------ đăng ký, đăng nhập
    def register(self, name: str, password: str) -> int:
        name = " ".join(unicodedata.normalize("NFC", str(name)).split())
        if not C.NAME_MIN <= len(name) <= C.NAME_MAX or not re.fullmatch(r"[\w ]+", name):
            raise GameError(f"Tên dài {C.NAME_MIN}–{C.NAME_MAX} ký tự, chỉ gồm chữ, số, dấu cách và gạch dưới")
        if not isinstance(password, str) or len(password) < C.PASS_MIN:
            raise GameError(f"Mật khẩu cần ít nhất {C.PASS_MIN} ký tự")
        salt = os.urandom(16)
        digest = hash_password(password, salt)
        try:
            with self.lock, self.db:
                cur = self.db.execute("INSERT INTO users (name, name_key, salt, hash, coins, gems, free_boxes, favorite, look, created) "
                                      "VALUES (?,?,?,?,?,?,1,?,8,?)", (name, name_key(name), salt, digest, C.START_COINS, C.START_GEMS,
                                                                     C.STARTERS[0], time.time()))
                uid = cur.lastrowid
                self.db.executemany("INSERT INTO inventory VALUES (?,?,1)", [(uid, b) for b in C.STARTERS])
                self.db.execute("INSERT INTO finishers VALUES (?, 'lua')", (uid,))
            return uid
        except sqlite3.IntegrityError:
            raise GameError("Tên này đã có người dùng") from None

    def login(self, name: str, password: str) -> int:
        with self.lock:
            row = self.db.execute("SELECT id, salt, hash FROM users WHERE name_key=?", (name_key(" ".join(str(name).split())),)).fetchone()
        salt = row["salt"] if row else b"0" * 16             # vẫn băm để không lộ tên nào có thật qua thời gian trả lời
        ok = hmac.compare_digest(hash_password(str(password), salt), row["hash"] if row else b"0" * 32)
        if not ok:
            raise GameError("Sai tên hoặc mật khẩu")
        return row["id"]

    def new_session(self, uid: int) -> str:
        """Mã ghi nhớ đăng nhập. CSDL chỉ giữ bản băm nên lộ file CSDL cũng không dùng được mã."""
        token = secrets.token_urlsafe(32)
        with self.lock, self.db:
            self.db.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
            self.db.execute("INSERT INTO sessions VALUES (?,?,?)", (_token_hash(token), uid, time.time() + SESSION_DAYS * 86400))
        return token

    def resume(self, token: str) -> int:
        with self.lock:
            row = self.db.execute("SELECT user FROM sessions WHERE token=? AND expires>?", (_token_hash(str(token)), time.time())).fetchone()
        if not row:
            raise GameError("Phiên đăng nhập đã hết hạn, hãy đăng nhập lại")
        return row["user"]

    def end_session(self, token: str):
        with self.lock, self.db:
            self.db.execute("DELETE FROM sessions WHERE token=?", (_token_hash(str(token)),))

    # ------------------------------------------------------------ hồ sơ
    def _user(self, uid: int) -> sqlite3.Row:
        return self.db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()

    def _new_day(self, uid: int):
        """Sang ngày mới: làm mới nhiệm vụ, quà online và lượt điểm danh."""
        u, today = self._user(uid), self.today()
        if u["day"] == today:
            return
        yesterday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
        streak = u["streak"] if u["day"] == yesterday and u["claimed"] else 0
        self.db.execute("UPDATE users SET day=?, streak=?, claimed=0, online=0, gifts=0 WHERE id=?", (today, streak, uid))
        self.db.execute("DELETE FROM quests WHERE user=?", (uid,))
        self.db.executemany("INSERT INTO quests (user, quest) VALUES (?,?)", [(uid, q) for q in C.QUESTS])

    def inventory(self, uid: int) -> dict:
        with self.lock:
            return {r["ball"]: r["copies"] for r in self.db.execute("SELECT * FROM inventory WHERE user=?", (uid,)) if r["ball"] in C.BALLS}

    def profile(self, uid: int) -> dict:
        with self.lock, self.db:
            self._new_day(uid)
            u = self._user(uid)
            out = {k: u[k] for k in ("id", "name", "coins", "gems", "level", "xp", "trophies", "wins", "matches", "boxes", "free_boxes",
                                     "pity_epic", "pity_legend", "favorite", "finisher", "look", "streak", "claimed", "online", "gifts")}
            out["balls"] = self.inventory(uid)
            out["finishers"] = [r["item"] for r in self.db.execute("SELECT item FROM finishers WHERE user=?", (uid,))]
            out["quests"] = {r["quest"]: [r["progress"], r["claimed"]] for r in
                             self.db.execute("SELECT * FROM quests WHERE user=?", (uid,)) if r["quest"] in C.QUESTS}
            return out

    # ------------------------------------------------------------ hộp bi
    def _roll(self, u: dict) -> str:
        """Quay một viên theo tỉ lệ công bố; đủ số hộp bảo hiểm thì chắc chắn được bậc cao."""
        names = C.RARITIES
        if u["pity_legend"] + 1 >= C.PITY["legend"]:
            names = names[names.index("legend"):]
        elif u["pity_epic"] + 1 >= C.PITY["epic"]:
            names = names[names.index("epic"):]
        rarity = self.rng.choices(names, [C.RARITY[r]["box"] for r in names])[0]
        i = C.RARITIES.index(rarity)
        u["pity_epic"] = 0 if i >= C.RARITIES.index("epic") else u["pity_epic"] + 1
        u["pity_legend"] = 0 if i >= C.RARITIES.index("legend") else u["pity_legend"] + 1
        return self.rng.choice(C.by_rarity(rarity))

    def _give(self, uid: int, ball: str) -> dict:
        """Thêm bi vào kho. Bi đã đủ cấp tối đa thì đổi thành xu."""
        row = self.db.execute("SELECT copies FROM inventory WHERE user=? AND ball=?", (uid, ball)).fetchone()
        have = row["copies"] if row else 0
        if have >= C.LEVEL_COPIES[-1]:
            back = C.RARITY[C.BALLS[ball]["rarity"]]["refund"]
            self.db.execute("UPDATE users SET coins=coins+? WHERE id=?", (back, uid))
            return {"ball": ball, "new": False, "level": len(C.LEVEL_COPIES), "refund": back, "up": False}
        self.db.execute("INSERT INTO inventory VALUES (?,?,1) ON CONFLICT(user, ball) DO UPDATE SET copies=copies+1", (uid, ball))
        a, b = C.level_of(have), C.level_of(have + 1)
        return {"ball": ball, "new": have == 0, "level": b, "refund": 0, "up": b > a > 0}

    def open_boxes(self, uid: int, count: int, free=False) -> List[dict]:
        """Mở 1 hoặc 10 hộp. Trừ xu và thêm bi nằm chung một giao dịch: hoặc xong hết, hoặc không có gì xảy ra."""
        if count not in (1, 10) or (free and count != 1):
            raise GameError("Chỉ mở được 1 hoặc 10 hộp")
        price = 0 if free else C.BOX_PRICE if count == 1 else C.BOX10_PRICE
        with self.lock, self.db:
            u = dict(self._user(uid))
            if free and u["free_boxes"] < 1:
                raise GameError("Bạn chưa có hộp miễn phí")
            if u["coins"] < price:
                raise GameError(f"Còn thiếu {price - u['coins']} xu")
            self.db.execute("UPDATE users SET coins=coins-?, boxes=boxes+?, free_boxes=free_boxes-? WHERE id=?", (price, count, int(free), uid))
            out = [self._give(uid, self._roll(u)) for _ in range(count)]
            self.db.execute("UPDATE users SET pity_epic=?, pity_legend=? WHERE id=?", (u["pity_epic"], u["pity_legend"], uid))
            return out

    # ------------------------------------------------------------ quà, nhiệm vụ, cửa hàng
    def claim(self, uid: int, kind: str) -> dict:
        with self.lock, self.db:
            self._new_day(uid)
            u = self._user(uid)
            coins = gems = 0
            if kind == "daily":
                if u["claimed"]:
                    raise GameError("Hôm nay bạn đã điểm danh rồi")
                coins = C.DAILY[u["streak"] % len(C.DAILY)]
                self.db.execute("UPDATE users SET claimed=1, streak=streak+1 WHERE id=?", (uid,))
            elif kind == "gift":
                if u["gifts"] >= len(C.GIFTS):
                    raise GameError("Bạn đã nhận hết quà online hôm nay")
                minutes, coins = C.GIFTS[u["gifts"]]
                if u["online"] < minutes * 60:
                    raise GameError("Chưa đủ thời gian online")
                self.db.execute("UPDATE users SET gifts=gifts+1 WHERE id=?", (uid,))
            elif kind in C.QUESTS:
                q = self.db.execute("SELECT * FROM quests WHERE user=? AND quest=?", (uid, kind)).fetchone()
                if not q or q["claimed"] or q["progress"] < C.QUESTS[kind]["goal"]:
                    raise GameError("Nhiệm vụ chưa xong hoặc đã nhận thưởng")
                coins, gems = C.QUESTS[kind]["coins"], C.QUESTS[kind]["gems"]
                self.db.execute("UPDATE quests SET claimed=1 WHERE user=? AND quest=?", (uid, kind))
            else:
                raise GameError("Không có phần thưởng này")
            self.db.execute("UPDATE users SET coins=coins+?, gems=gems+? WHERE id=?", (coins, gems, uid))
            return {"coins": coins, "gems": gems}

    def add_online(self, uid: int, seconds: int):
        with self.lock, self.db:
            self._new_day(uid)
            self.db.execute("UPDATE users SET online=online+? WHERE id=?", (seconds, uid))

    def spend_gems(self, uid: int, n: int):
        with self.lock, self.db:
            if self.db.execute("UPDATE users SET gems=gems-? WHERE id=? AND gems>=?", (n, uid, n)).rowcount != 1:
                raise GameError("Không đủ ngọc")

    def set_favorite(self, uid: int, ball: str):
        with self.lock, self.db:
            if ball in self.inventory(uid):
                self.db.execute("UPDATE users SET favorite=? WHERE id=?", (ball, uid))

    def set_look(self, uid: int, look: int):
        if look not in range(len(C.LOOKS)):
            raise GameError("Không có nhân vật này")
        with self.lock, self.db:
            self.db.execute("UPDATE users SET look=? WHERE id=?", (look, uid))

    def finisher(self, uid: int, item: str):
        """Mua (nếu chưa có) rồi dùng một kiểu kết liễu."""
        if item not in C.FINISHERS:
            raise GameError("Không có món này")
        with self.lock, self.db:
            if not self.db.execute("SELECT 1 FROM finishers WHERE user=? AND item=?", (uid, item)).fetchone():
                price = C.FINISHERS[item]["price"]
                if self.db.execute("UPDATE users SET coins=coins-? WHERE id=? AND coins>=?", (price, uid, price)).rowcount != 1:
                    raise GameError("Không đủ xu")
                self.db.execute("INSERT INTO finishers VALUES (?,?)", (uid, item))
            self.db.execute("UPDATE users SET finisher=? WHERE id=?", (item, uid))

    # ------------------------------------------------------------ kết quả trận
    def finish_match(self, mode: str, rounds: int, winners: list, losers: list, humans: int, friends: bool, ranked: bool,
                     notes: Optional[dict] = None) -> dict:
        """winners, losers: [(uid hoặc None nếu là máy, tên)]. notes: chi tiết từng người để ghi lịch sử.
        Trả về phần thưởng của từng tài khoản."""
        out = {}
        with self.lock, self.db:
            self.db.execute("INSERT INTO matches (played_at, mode, rounds, winners, losers) VALUES (?,?,?,?,?)",
                            (time.time(), mode, rounds, ", ".join(n for _, n in winners), ", ".join(n for _, n in losers)))
            for side, won in ((winners, True), (losers, False)):
                for uid, _ in side:
                    if uid is None:
                        continue
                    self._new_day(uid)
                    u = self._user(uid)
                    coins, xp = (C.COINS_WIN, C.XP_WIN) if won else (C.COINS_LOSE, C.XP_LOSE)
                    cup = 0
                    if ranked:
                        cup = (C.TROPHY_WIN if won else C.TROPHY_LOSE) if humans > 1 else (C.TROPHY_BOT if won else 0)
                    cup = max(-u["trophies"], cup)
                    level, total, ups = u["level"], u["xp"] + xp, 0
                    while total >= C.xp_need(level):
                        total -= C.xp_need(level)
                        level += 1
                        ups += 1
                    self.db.execute("UPDATE users SET coins=coins+?, gems=gems+?, free_boxes=free_boxes+?, level=?, xp=?, trophies=trophies+?, "
                                    "wins=wins+?, matches=matches+1 WHERE id=?", (coins, ups * C.LEVEL_GEMS, ups, level, total, cup, int(won), uid))
                    for quest, step in (("play", 1), ("win", int(won)), ("friend", int(friends))):
                        self.db.execute("UPDATE quests SET progress=MIN(progress+?, ?) WHERE user=? AND quest=?",
                                        (step, C.QUESTS[quest]["goal"], uid, quest))
                    out[uid] = {"coins": coins, "xp": xp, "trophies": cup, "levels": ups, "won": won}
                    n = (notes or {}).get(uid)
                    if n:
                        self.db.execute("INSERT INTO history (user, played_at, mode, won, rounds, foes, mates, mine, theirs, balls, dealt, coins, trophies, quit) "
                                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                        (uid, time.time(), mode, int(won), rounds, n["foes"], n["mates"], n["mine"], n["theirs"], json.dumps(n["balls"]),
                                         n["dealt"], coins, cup, int(n["quit"])))
                        self.db.execute("DELETE FROM history WHERE user=? AND id NOT IN (SELECT id FROM history WHERE user=? ORDER BY id DESC LIMIT ?)",
                                        (uid, uid, C.HISTORY_KEEP))
        return out

    def history(self, uid: int) -> dict:
        """Các trận gần nhất (mới trước) kèm vài con số tổng kết."""
        with self.lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM history WHERE user=? ORDER BY id DESC LIMIT ?", (uid, C.HISTORY_KEEP))]
            cups = self.db.execute("SELECT won FROM cups WHERE user=?", (uid,)).fetchone()
        used = {}
        for r in rows:
            r["balls"] = [b for b in json.loads(r["balls"]) if b in C.BALLS]
            for b in r["balls"]:
                used[b] = used.get(b, 0) + 1
        streak = 0
        for r in rows:
            if not r["won"]:
                break
            streak += 1
        return {"rows": rows, "streak": streak, "cups": cups["won"] if cups else 0, "top": max(used, key=used.get) if used else None}

    def cup_prize(self, uid: int, place: int, full: bool) -> dict:
        """Thưởng thêm khi vô địch hoặc á quân. Giải có từ 2 người thật thì thưởng đủ, vô địch được thêm 1 hộp bi."""
        coins, boxes = C.CUP_PRIZE[place] // (1 if full else 2), int(full and place == 1)
        with self.lock, self.db:
            self.db.execute("UPDATE users SET coins=coins+?, free_boxes=free_boxes+? WHERE id=?", (coins, boxes, uid))
            if place == 1:
                self.db.execute("INSERT INTO cups VALUES (?,1) ON CONFLICT(user) DO UPDATE SET won=won+1", (uid,))
        return {"place": place, "coins": coins, "boxes": boxes}

    def leaderboard(self, limit: int = 20) -> list:
        with self.lock:
            rows = self.db.execute("SELECT name, level, trophies, wins, matches, favorite, look FROM users ORDER BY trophies DESC, wins DESC, id "
                                   "LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
