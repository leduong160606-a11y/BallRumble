"""Kiểm thử tự động: luật đấu, tài khoản, hộp bi, mạng:  python tests/test_server.py"""
import math
import os
import random
import socket
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from common import config as C                                    # noqa: E402
from common import protocol as P                                  # noqa: E402
from server import battle as B                                    # noqa: E402
from server.battle import Battle                                  # noqa: E402
from server.database import Database, GameError                   # noqa: E402
from server.game_server import GameServer                         # noqa: E402

TESTS = []


def test(name):
    return lambda fn: TESTS.append((name, fn)) or fn


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except GameError:
        return True
    return False


def arena(a, b, seed=1, **kw):
    log = []
    g = Battle([dict(owner=1, team=0, kind=a, level=1, **kw), dict(owner=2, team=1, kind=b, level=1)], log.append, random.Random(seed))
    x, y = list(g.balls.values())[:2]
    return g, x, y, log


class Bot:
    """Người chơi giả nối vào máy chủ thật qua mạng."""

    def __init__(self, port, name=None, udp=True, ws=False):
        s = socket.create_connection(("127.0.0.1", port), 3)
        self.conn = P.WsConn.connect(s, "localhost") if ws else P.TcpConn(s)
        s.settimeout(None)
        self.inbox, self.snaps, self.lock = [], [], threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        self.conn.send({"type": "hello"})
        threading.Thread(target=self._ping, daemon=True).start()
        w = self.wait("welcome")
        self.pid, self.token = w["pid"], bytes.fromhex(w["token"])
        if udp and not ws:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.connect(("127.0.0.1", port))
            self.udp.send(P.pack_hello(self.token))
            self.udp.settimeout(2)
            assert P.unpack_server(self.udp.recv(2048))[0] == P.U_HELLO_OK
            threading.Thread(target=self._read_udp, daemon=True).start()
        if name:
            self.send(type="auth", ver=C.VERSION, how="register", name=name, password="matkhau1")
            self.session = self.wait("auth_ok")["session"]
            self.wait("profile")

    def _read(self):
        try:
            while True:
                p = self.conn.recv()
                with self.lock:
                    (self.snaps if isinstance(p, bytes) else self.inbox).append(P.unpack_server(p)[1] if isinstance(p, bytes) else p)
        except (OSError, P.ProtocolError):
            self.inbox.append({"type": "closed"})

    def _ping(self):
        try:
            while True:
                time.sleep(4)
                self.conn.send({"type": "ping"})
        except OSError:
            pass

    def _read_udp(self):
        while True:
            try:
                self.snaps.append(P.unpack_server(self.udp.recv(2048))[1])
            except OSError:
                continue

    def send(self, **p):
        self.conn.send(p)

    def wait(self, kind, ok=lambda p: True, t=6.0):
        end = time.time() + t
        while time.time() < end:
            with self.lock:
                for i, p in enumerate(self.inbox):
                    if p["type"] == kind and ok(p):
                        del self.inbox[:i + 1]
                        return p
            time.sleep(0.005)
        raise AssertionError(f"Không nhận được '{kind}', đang có {Counter(p['type'] for p in self.inbox)}")

    def close(self):
        self.conn.close()


# ===================================================================== LUẬT ĐẤU
@test("Bảng bi: 24 loại, đủ 5 bậc hiếm, tổng tỉ lệ hộp bi đúng 100%")
def _(ctx):
    assert len(C.BALLS) == 24 and all(C.by_rarity(r) for r in C.RARITIES)
    assert abs(sum(r["box"] for r in C.RARITY.values()) - 100) < 1e-9
    assert all(hasattr(Battle, "_do_" + k) for k, b in C.BALLS.items() if b["cd"] > 0)


@test("Bi luôn nằm trong sàn, không xuyên tường, không đứng yên (cả 24 loại)")
def _(ctx):
    for i, k in enumerate(C.BALL_IDS):
        g, *_ = arena(k, C.BALL_IDS[-1 - i], i)
        still = 0
        for _ in range(900):
            g.update()
            b = next(iter(g.balls.values()))
            still = still + 1 if b.alive and b.frozen <= 0 and math.hypot(b.vx, b.vy) < 0.5 else 0
            assert still < 15, k
            for b in g.balls.values():
                assert max(abs(b.x), abs(b.y)) <= C.HALF - b.r + 1e-6, (k, b.x, b.y)
                assert math.isfinite(b.vx + b.vy)


@test("Ngắm hướng: bi lăn đúng góc người chơi đã khóa")
def _(ctx):
    g, a, b, _ = arena("sat", "sat", aim=math.radians(60))
    assert abs(math.degrees(math.atan2(a.vy, a.vx)) - 60) < 0.01


@test("Hai bi đâm nhau thì cả hai cùng mất máu, Bi Sắt chỉ nhận 85%")
def _(ctx):
    g, a, b, log = arena("rau", "sat")
    a.x, a.y, b.x, b.y = -0.9, 0, 0.9, 0
    a.vx, a.vy, b.vx, b.vy = 9, 0, -9, 0
    g._contacts()
    assert a.hp < a.max_hp and b.hp < b.max_hp and a.vx < 0 < b.vx
    x = g.damage(b, 100, None, "hit")
    assert abs(x - 85) < 1e-6


@test("Kỹ năng: khiên chặn hết, đỉa hút máu, nọc cộng dồn, phượng hoàng sống lại đúng một lần")
def _(ctx):
    g, a, b, _ = arena("rua", "dia")
    a.shield = 1.0
    assert g.damage(a, 50, b, "hit") == 0
    a.shield, b.hp = 0, 200
    g._strike(b, a, 1.0)
    assert b.hp > 200
    g, a, b, _ = arena("noc", "sat")
    for _ in range(9):
        g._strike(a, b, 1.0)
    assert b.poison == 6
    g, a, b, _ = arena("phuonghoang", "sat")
    g.damage(a, 9999, b, "hit")
    assert a.alive and a.reborn and not g.settled
    a.shield = 0
    g.damage(a, 9999, b, "hit")
    assert not a.alive and g.settled


@test("Hiệp nào cũng kết thúc trong 60 giây dù cả hai đều trâu")
def _(ctx):
    for s in range(12):
        g, *_ = arena("rau", "rua", s)
        while len(g.teams_alive()) == 2 and g.t < C.ROUND_TIME:
            g.update()
        assert len(g.teams_alive()) < 2, g.t


# ===================================================================== TÀI KHOẢN VÀ HỘP BI
@test("Tài khoản: tên trùng (kể cả khác hoa thường), tên xấu, mật khẩu ngắn đều bị từ chối")
def _(ctx):
    db = Database(":memory:")
    uid = db.register("Đương", "matkhau1")
    assert db.login("đƯƠNG", "matkhau1") == uid
    assert raises(db.register, "đương", "matkhau2") and raises(db.register, "a", "matkhau1") and raises(db.register, "<b>x", "matkhau1")
    assert raises(db.register, "Phúc", "123") and raises(db.login, "Đương", "sai mat khau") and raises(db.login, "không có", "matkhau1")


@test("Mật khẩu và mã ghi nhớ không nằm dạng đọc được trong file CSDL")
def _(ctx):
    path = os.path.join(tempfile.mkdtemp(), "a.db")
    db = Database(path)
    token = db.new_session(db.register("Đương", "matkhau-rat-bi-mat"))
    assert db.resume(token) == 1
    db.close()
    raw = open(path, "rb").read()
    assert b"matkhau-rat-bi-mat" not in raw and token.encode() not in raw


@test("Hộp bi: trừ đúng xu, thiếu xu thì không mất gì, bi trùng được cộng để lên cấp")
def _(ctx):
    db = Database(":memory:")
    uid = db.register("Đương", "matkhau1")
    before = db.profile(uid)
    got = db.open_boxes(uid, 1)
    now = db.profile(uid)
    assert now["coins"] == before["coins"] - C.BOX_PRICE and sum(now["balls"].values()) == sum(before["balls"].values()) + 1 and len(got) == 1
    assert raises(db.open_boxes, uid, 10) and db.profile(uid)["coins"] == now["coins"] and db.profile(uid)["balls"] == now["balls"]
    db.open_boxes(uid, 1, free=True)
    assert raises(db.open_boxes, uid, 1, free=True) and raises(db.open_boxes, uid, 7)


@test("Tỉ lệ mở hộp đúng như công bố (40.000 lượt) và bảo hiểm 10 / 50 hộp luôn đúng")
def _(ctx):
    db = Database(":memory:", random.Random(7))
    raw = Counter(C.BALLS[db._roll({"pity_epic": 0, "pity_legend": 0})]["rarity"] for _ in range(40000))
    for r, spec in C.RARITY.items():
        p = spec["box"] / 100
        assert abs(raw[r] / 40000 - p) < 4 * math.sqrt(p * (1 - p) / 40000), (r, raw[r])
    ctx["rates"] = {C.RARITY[r]["name"]: f"{raw[r] / 400:.2f}%" for r in C.RARITIES}
    u, epic, legend = {"pity_epic": 0, "pity_legend": 0}, 0, 0
    for _ in range(20000):
        i = C.RARITIES.index(C.BALLS[db._roll(u)]["rarity"])
        epic, legend = (0 if i >= 2 else epic + 1), (0 if i >= 3 else legend + 1)
        assert epic < C.PITY["epic"] and legend < C.PITY["legend"]


@test("Mua cùng lúc từ 8 luồng cũng không tiêu quá số xu đang có")
def _(ctx):
    db = Database(":memory:")
    uid = db.register("Đương", "matkhau1")
    ok = []

    def buy():
        for _ in range(5):
            try:
                ok.append(db.open_boxes(uid, 1))
            except GameError:
                pass
    ts = [threading.Thread(target=buy) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    refund = sum(g[0]["refund"] for g in ok)
    assert len(ok) == C.START_COINS // C.BOX_PRICE and db.profile(uid)["coins"] == C.START_COINS - len(ok) * C.BOX_PRICE + refund


@test("Điểm danh, nhiệm vụ, quà online: nhận một lần, chưa xong thì chưa được nhận, sang ngày thì làm mới")
def _(ctx):
    db = Database(":memory:")
    uid = db.register("Đương", "matkhau1")
    day = ["2026-12-22"]
    db.today = lambda: day[0]
    assert db.claim(uid, "daily")["coins"] == C.DAILY[0] and raises(db.claim, uid, "daily")
    assert raises(db.claim, uid, "win") and raises(db.claim, uid, "gift")
    for _ in range(3):
        db.finish_match("1v1", 3, [(uid, "Đương")], [(None, "Máy")], 1, False, True)
    assert db.claim(uid, "win")["coins"] == 100 and raises(db.claim, uid, "win")
    db.add_online(uid, 301)
    assert db.claim(uid, "gift")["coins"] == 50 and raises(db.claim, uid, "gift")
    day[0] = "2026-12-23"
    assert db.claim(uid, "daily")["coins"] == C.DAILY[1] and raises(db.claim, uid, "win")
    day[0] = "2026-12-26"                                # bỏ lỡ vài ngày: chuỗi điểm danh bắt đầu lại
    assert db.claim(uid, "daily")["coins"] == C.DAILY[0]


@test("Kết quả trận: thắng 100 xu, thua 20 xu, đủ kinh nghiệm thì lên cấp và được tặng hộp")
def _(ctx):
    db = Database(":memory:")
    a, b = db.register("Đương", "matkhau1"), db.register("Phúc", "matkhau1")
    for _ in range(3):
        r = db.finish_match("1v1", 4, [(a, "Đương")], [(b, "Phúc")], 2, True, True)
    pa, pb = db.profile(a), db.profile(b)
    assert r[a]["coins"] == 100 and r[b]["coins"] == 20 and pa["level"] == 2 and pa["free_boxes"] == 2 and pa["trophies"] == 75
    assert pb["trophies"] == 0 and pa["quests"]["friend"][0] == 1 and db.leaderboard()[0]["name"] == "Đương"


# ===================================================================== MẠNG
@test("Đăng ký, đăng nhập lại bằng mã ghi nhớ; chưa đăng nhập thì không làm gì được")
def _(ctx):
    a = Bot(ctx["port"], "Đương")
    x = Bot(ctx["port"])
    x.send(type="open", count=1)
    assert "chưa đăng nhập" in x.wait("error")["text"]
    x.send(type="auth", ver=C.VERSION, how="resume", session="bịa")
    x.wait("auth_failed")
    x.send(type="auth", ver=C.VERSION, how="resume", session=a.session)
    assert x.wait("auth_ok")["name"] == "Đương"
    a.wait("kicked")
    ctx["a"] = x
    a.close()


@test("Bản game cũ không vào được máy chủ mới, có lời báo rõ ràng")
def _(ctx):
    x = Bot(ctx["port"])
    x.send(type="auth", ver="1.0", how="register", name="Bản Cũ", password="matkhau1")
    assert "bản mới" in x.wait("error")["text"]
    x.close()


@test("Dò mật khẩu: sai 5 lần thì bị khóa 1 phút, kể cả lần thứ 6 đúng")
def _(ctx):
    Bot(ctx["port"], "Nạn Nhân").close()
    x = Bot(ctx["port"])
    for _ in range(5):
        x.send(type="auth", ver=C.VERSION, how="login", name="Nạn Nhân", password="sai-roi")
        x.wait("auth_failed")
    x.send(type="auth", ver=C.VERSION, how="login", name="Nạn Nhân", password="matkhau1")
    assert "quá nhiều" in x.wait("error")["text"]
    x.close()


@test("Phòng bạn bè: vào bằng mã, sai mã báo lỗi, chỉ chủ phòng được bắt đầu")
def _(ctx):
    a, b = ctx["a"], Bot(ctx["port"], "Phúc", udp=False)
    ctx["b"] = b
    a.send(type="create", mode="1v1")
    rid = a.wait("room")["id"]
    a.send(type="start")
    assert "Cần đủ người" in a.wait("error")["text"]
    b.send(type="join", id=1)
    b.wait("error")
    b.send(type="join", id=rid)
    b.wait("room", lambda p: len(p["players"]) == 2)
    b.send(type="start")
    time.sleep(0.1)
    a.send(type="start")
    a.wait("room", lambda p: p["phase"] == "pick")


@test("Chọn bi: 3 bi lấy từ kho của mình, không chọn được bi mình không có, không lộ bi cho đối thủ")
def _(ctx):
    a, b = ctx["a"], ctx["b"]
    offer = a.wait("offer")["balls"]
    assert len(set(offer)) == 3 and set(offer) <= set(C.STARTERS)
    a.send(type="pick", ball="phuonghoang")
    a.send(type="reroll")
    offer = a.wait("offer", lambda p: p["rerolled"])["balls"]
    a.send(type="reroll")                                 # lần thứ hai trong hiệp bị bỏ qua
    a.send(type="pick", ball=offer[0])
    st = b.wait("room", lambda p: a.pid in p["ready"])
    assert "pick" not in str(st["players"])
    a.send(type="profile")
    assert a.wait("profile", lambda p: True)["gems"] == C.START_GEMS - C.REROLL_GEMS
    b.send(type="pick", ball=b.wait("offer")["balls"][0]) if any(p["type"] == "offer" for p in b.inbox) else b.send(type="pick", ball="sat")
    ctx["pick"] = offer[0]


@test("Ngắm rồi khóa: cả hai khóa xong là vào đấu, góc lăn đúng, đổi góc sau khi khóa vô hiệu")
def _(ctx):
    a, b = ctx["a"], ctx["b"]
    rv = a.wait("reveal")["balls"]
    assert {f["owner"] for f in rv} == {a.pid, b.pid} and next(f for f in rv if f["owner"] == a.pid)["kind"] == ctx["pick"]
    a.send(type="aim", a=0.8, lock=True)
    a.send(type="aim", a=3.0, lock=True)
    b.send(type="aim", a=2.5, lock=True)
    a.wait("room", lambda p: p["phase"] == "fight", 8)
    time.sleep(0.45)
    path = [s["balls"] for s in a.snaps if 0.05 < s["t"] < 0.4]
    mine = [next(q for q in s.values() if q["owner"] == a.pid) for s in path]
    ang = math.atan2(mine[-1]["y"] - mine[0]["y"], mine[-1]["x"] - mine[0]["x"])
    assert abs(ang - 0.8) < 0.06, ang


@test("Ảnh chụp: máy dùng UDP và máy chỉ dùng TCP nhìn thấy trận đấu giống hệt nhau")
def _(ctx):
    a, b = ctx["a"], ctx["b"]
    time.sleep(1.0)
    x, y = {s["tick"]: s for s in a.snaps if s["t"] > 0}, {s["tick"]: s for s in b.snaps if s["t"] > 0}
    same = set(x) & set(y)
    assert len(same) > 25 and all(x[t] == y[t] for t in same), len(same)
    ctx["bytes"] = max(len(P._HEAD.pack(1, 1)) + 8 + 18 * len(s["balls"]) + 10 * len(s["things"]) for s in a.snaps)


@test("Bỏ trận giữa chừng: người còn lại được xử thắng và nhận thưởng")
def _(ctx):
    a, b = ctx["a"], ctx["b"]
    b.close()
    r = a.wait("result")
    me = next(q for q in r["rows"] if q["pid"] == a.pid)
    assert me["won"] and me["reward"]["coins"] == C.COINS_WIN and r["quit"] == "Phúc"
    a.send(type="leave")
    a.wait("left")


@test("Ghép trận nhanh: hai người bấm tìm trận là gặp nhau, bấm hủy thì ra khỏi hàng chờ")
def _(ctx):
    c, d, e = Bot(ctx["port"], "Cường"), Bot(ctx["port"], "Dũng"), Bot(ctx["port"], "Emmy")
    e.send(type="queue", mode="1v1")
    e.wait("queued")
    e.send(type="unqueue")
    e.wait("unqueued")
    c.send(type="queue", mode="1v1")
    d.send(type="queue", mode="1v1")
    r = c.wait("room", lambda p: p["phase"] == "pick")
    assert {p["name"] for p in r["players"]} == {"Cường", "Dũng"} and r["quick"]
    for x in (c, d, e):
        x.close()


@test("Đánh trọn trận 2v2 với máy qua đường tên miền (WebSocket), 3 tim, có thưởng cuối trận")
def _(ctx):
    old = (C.PICK_TIME, C.AIM_TIME, C.COUNTDOWN, C.ROUND_END_TIME, C.DT)
    C.PICK_TIME = C.AIM_TIME = 0.3
    C.COUNTDOWN = C.ROUND_END_TIME = 0.1
    w = Bot(ctx["port"], "Web", ws=True)
    ctx["server"].turbo = True
    w.send(type="practice", mode="2v2")
    r = w.wait("result", t=240)
    assert min(r["hearts"]) == 0 and len(r["rows"]) == 4 and w.snaps
    me = next(q for q in r["rows"] if q["pid"] == w.pid)
    assert me["reward"]["coins"] == (C.COINS_WIN if me["won"] else C.COINS_LOSE)
    C.PICK_TIME, C.AIM_TIME, C.COUNTDOWN, C.ROUND_END_TIME, C.DT = old
    ctx["server"].turbo = False
    w.close()


@test("Giải đấu 4 người: hai bán kết, người thua được xem chung kết, có vô địch và tiền thưởng")
def _(ctx):
    old = (C.PICK_TIME, C.AIM_TIME, C.COUNTDOWN, C.ROUND_END_TIME, C.CUP_WAIT, C.CUP_RESULT)
    C.PICK_TIME = C.AIM_TIME = 0.3
    C.COUNTDOWN = C.ROUND_END_TIME = C.CUP_RESULT = 0.1
    C.CUP_WAIT = 0.5
    a, b = Bot(ctx["port"], "Hoa"), Bot(ctx["port"], "Lan", ws=True)
    a.send(type="create", mode="cup")
    rid = a.wait("room")["id"]
    a.send(type="start")
    assert "4 người" in a.wait("error")["text"]
    b.send(type="join", id=rid)
    b.wait("room", lambda p: len(p["players"]) == 2)
    for _ in range(2):
        a.send(type="bot", add=True)
    a.wait("room", lambda p: len(p["players"]) == 4)
    before = {x.pid: ctx["server"].db.profile(ctx["server"].clients[x.pid].uid) for x in (a, b)}
    ctx["server"].turbo = True
    a.send(type="start")
    first = a.wait("room", lambda p: p["phase"] == "bracket")
    assert len(first["ties"]) == 2 and len({t[k] for t in first["ties"] for k in "ab"}) == 4
    final = a.wait("room", lambda p: p["phase"] == "bracket" and p["stage"] == 1, t=300)
    pair = {final["ties"][2]["a"], final["ties"][2]["b"]}
    assert pair == {t["win"] for t in final["ties"][:2]} and all(min(t["score"]) == 0 for t in final["ties"][:2])
    for x in (a, b):                                      # đấu hay ngồi xem thì cũng nhận được trận chung kết
        live = x.wait("room", lambda p: (p.get("cup") or {}).get("name") == "Chung kết" and p["phase"] == "fight", t=60)
        assert {p["pid"] for p in live["players"]} == pair
    end = a.wait("room", lambda p: p["phase"] == "podium", t=300)
    assert end["champion"] in pair
    ctx["server"].turbo = False
    for x in (a, b):
        prize = end["prizes"].get(str(x.pid))
        assert (prize is not None) == (x.pid in pair)
        h = ctx["server"].db.history(ctx["server"].clients[x.pid].uid)
        assert len(h["rows"]) == (2 if x.pid in pair else 1) and h["rows"][0]["mode"] == "cup"
        if prize and prize["place"] == 1:
            now = ctx["server"].db.profile(ctx["server"].clients[x.pid].uid)
            assert prize == {"place": 1, "coins": 200, "boxes": 1} and now["coins"] >= before[x.pid]["coins"] + 400 and h["cups"] == 1
    a.send(type="again")
    a.wait("room", lambda p: p["phase"] == "lobby")
    C.PICK_TIME, C.AIM_TIME, C.COUNTDOWN, C.ROUND_END_TIME, C.CUP_WAIT, C.CUP_RESULT = old
    ctx["hoa"], ctx["lan"] = a, b


@test("Bỏ giải giữa chừng: đối thủ đi tiếp, người còn lại không bị kẹt")
def _(ctx):
    a, b = ctx["hoa"], ctx["lan"]
    old, C.CUP_WAIT, C.CUP_RESULT = (C.CUP_WAIT, C.CUP_RESULT), 0.3, 0.2
    a.send(type="start")
    a.wait("room", lambda p: p["phase"] == "pick")
    b.close()
    cup = next(r for r in ctx["server"].rooms.values() if r.mode == "cup")
    time.sleep(0.5)
    assert b.pid not in cup.players and cup.host == a.pid
    a.send(type="leave")
    a.wait("left")
    time.sleep(0.2)
    assert cup.id not in ctx["server"].rooms and not cup.humans
    C.CUP_WAIT, C.CUP_RESULT = old
    a.close()


@test("Lịch sử đấu: ghi đúng đối thủ, tỉ số tim, bi đã dùng; chỉ giữ số trận gần nhất")
def _(ctx):
    db = Database(":memory:")
    a, b = db.register("Đương", "matkhau1"), db.register("Phúc", "matkhau1")
    note = lambda foe, x, y: {"foes": foe, "mates": "", "mine": x, "theirs": y, "balls": ["sat", "gai", "sat"], "dealt": 210, "quit": False}      # noqa: E731
    for i in range(C.HISTORY_KEEP + 3):
        db.finish_match("1v1", 4, [(a, "Đương")], [(b, "Phúc")], 2, True, True, {a: note("Phúc", 2, 0), b: note("Đương", 0, 2)})
    ha, hb = db.history(a), db.history(b)
    r = ha["rows"][0]
    assert len(ha["rows"]) == C.HISTORY_KEEP and r["won"] and r["foes"] == "Phúc" and (r["mine"], r["theirs"]) == (2, 0) and r["coins"] == 100
    assert ha["streak"] == C.HISTORY_KEEP and ha["top"] == "sat" and not hb["rows"][0]["won"] and hb["streak"] == 0


@test("Giọng nói: chỉ người cùng phòng bạn bè nghe được, không nghe lại chính mình, gửi dồn dập thì bị bỏ bớt")
def _(ctx):
    from client.voice import decode, encode
    a, b, c = Bot(ctx["port"], "Mai"), Bot(ctx["port"], "Khoa", ws=True), Bot(ctx["port"], "Vy Vy")
    a.send(type="create", mode="1v1")
    b.send(type="join", id=a.wait("room")["id"])
    b.wait("room", lambda p: len(p["players"]) == 2)
    wave = [round(9000 * math.sin(i / 6)) for i in range(C.VOICE_CHUNK)]
    sound = encode(wave)
    assert len(sound) == C.VOICE_CHUNK and max(abs(x - y) for x, y in zip(wave, decode(sound))) < 420
    for x in (a, b, c):
        x.snaps.clear()
    a.conn.send(P.pack_voice(sound))
    c.conn.send(P.pack_voice(sound))                      # người ngoài phòng
    a.conn.send(b"\xb1\x04rac")
    time.sleep(0.3)
    heard = [s for s in b.snaps if "sound" in s]
    assert [(s["pid"], s["sound"]) for s in heard] == [(a.pid, sound)] and not a.snaps and not c.snaps
    for _ in range(300):
        a.conn.send(P.pack_voice(sound))
    time.sleep(0.5)
    assert len(b.snaps) < 100
    c.send(type="practice", mode="1v1")
    c.wait("room")
    for x in (a, b, c):
        x.close()


@test("Gói rác, gói UDP giả mạo không làm sập máy chủ")
def _(ctx):
    s = socket.create_connection(("127.0.0.1", ctx["port"]), 2)
    s.sendall(b"\x7f\xff\xff\xff rac")
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for junk in (b"", b"x", os.urandom(40), P.pack_hello(b"giamao!!")):
        u.sendto(junk, ("127.0.0.1", ctx["port"]))
    a = ctx["a"]
    for bad in ({"type": "open"}, {"type": "open", "count": "nhiều"}, {"type": "join", "id": None}, {"type": "queue", "mode": 5}, {"type": "???"}):
        a.send(**bad)
    a.inbox.clear()
    a.send(type="board")
    assert a.wait("board")["rows"]


def main():
    server = GameServer("127.0.0.1", 0, os.path.join(tempfile.mkdtemp(), "t.db"), discovery=False, log=lambda s: None)
    server.start()
    ctx, bad = {"port": server.port, "server": server}, 0
    for i, (name, fn) in enumerate(TESTS, 1):
        try:
            fn(ctx)
            print(f"[ĐẠT ] {i:2}. {name}", flush=True)
        except Exception:
            bad += 1
            print(f"[HỎNG] {i:2}. {name}", flush=True)
            traceback.print_exc()
    server.stop()
    if "rates" in ctx:
        print("       Tỉ lệ đo được:", ", ".join(f"{k} {v}" for k, v in ctx["rates"].items()))
    err = os.path.exists(C.data("server_errors.log"))
    print(f"\nKết quả: {len(TESTS) - bad}/{len(TESTS)} đạt" + ("  (có lỗi trong BallRumble_DuLieu/server_errors.log)" if err else ""))
    return bad


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
