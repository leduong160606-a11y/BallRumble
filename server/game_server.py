"""Máy chủ: nhận kết nối (TCP, WebSocket), đăng nhập, ghép trận, chạy mọi phòng 30 nhịp/giây và gửi ảnh chụp qua UDP."""

from __future__ import annotations

import os
import queue
import random
import secrets
import socket
import threading
import time
import traceback
from typing import Dict, List, Optional

from common import config as C
from common import protocol as P
from server.database import Database, GameError
from server.cup import Cup
from server.room import Player, Room


class Client(threading.Thread):
    """Mỗi người chơi có một luồng đọc và một luồng ghi riêng, nên máy yếu của người này không làm chậm người khác."""

    def __init__(self, server: "GameServer", sock, addr, pid: int):
        super().__init__(daemon=True, name=f"Client-{pid}")
        self.server, self.sock, self.addr, self.pid = server, sock, addr, pid
        self.conn: Optional[P.TcpConn] = None
        self.token = secrets.token_bytes(P.TOKEN_LEN)
        self.udp_addr = None
        self.uid: Optional[int] = None                   # None = chưa đăng nhập
        self.name_ = ""
        self.session = ""
        self.room: Optional[Room] = None
        self.queued: Optional[str] = None
        self.queued_at = 0.0
        self.out: "queue.Queue" = queue.Queue(maxsize=800)
        self.closed = False
        self.chat_t = 0.0
        self.voice_t, self.voice_left = time.time(), float(C.VOICE_PER_SEC)
        self.online_t = time.time()

    def send(self, packet):
        try:
            self.out.put_nowait(packet)
        except queue.Full:                               # client không nhận nổi nữa: ngắt
            self.close()

    def send_fast(self, data: bytes):
        """Ảnh chụp: qua UDP nếu được, không thì nhờ kênh tin cậy (bỏ bớt khi đang nghẽn)."""
        if self.udp_addr:
            self.server.udp_send(data, self.udp_addr)
        elif self.out.qsize() < 6:
            self.send(data)

    def _writer(self):
        while True:
            packet = self.out.get()
            if packet is None:
                return
            try:
                self.conn.send(packet)
            except (OSError, ValueError):
                self.close()
                return

    def close(self):
        self.closed = True
        for fn in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                fn()
            except OSError:
                pass

    def run(self):
        try:
            self.sock.settimeout(C.IDLE_TIMEOUT)
            self.conn = P.accept_conn(self.sock)
            threading.Thread(target=self._writer, daemon=True).start()
            self.server.tokens[self.token] = self
            self.send({"type": "welcome", "pid": self.pid, "token": self.token.hex(), "server": self.server.name,
                       "udp": not self.conn.websocket})
            while not self.closed:
                packet = self.conn.recv()
                if isinstance(packet, bytes):
                    self.server.on_voice(self, packet)
                    continue
                try:
                    self.server.on_packet(self, packet)
                except GameError as exc:
                    self.send({"type": "error", "text": str(exc)})
                except (KeyError, TypeError, ValueError):
                    self.send({"type": "error", "text": "Yêu cầu không hợp lệ"})
        except (ConnectionError, OSError, P.ProtocolError):
            pass
        except Exception:
            self.server.log_error()
        finally:
            self.server.on_leave(self)
            self.out.put(None) if not self.out.full() else None
            self.close()


class GameServer:
    def __init__(self, host="0.0.0.0", port=C.PORT, db_path=C.data("ballrumble.db"), name="", discovery=True, log=print):
        self.host, self.port, self.log = host, port, log
        self.name = name or f"Ball Rumble @ {socket.gethostname()}"
        self.db = Database(db_path)
        self.lock = threading.RLock()
        self.clients: Dict[int, Client] = {}
        self.tokens: Dict[bytes, Client] = {}
        self.rooms: Dict[int, Room] = {}
        self.fails: Dict[str, List[float]] = {}          # chống dò mật khẩu
        self.running = False
        self.discovery = discovery
        self.rng = random.Random()
        self.turbo = False                               # chỉ dùng khi kiểm thử: chạy nhanh hết cỡ

    # ------------------------------------------------------------ bật / tắt
    def start(self):
        self.tcp = socket.socket()
        if os.name != "nt":
            self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp.bind((self.host, self.port))
        self.port = self.tcp.getsockname()[1]
        self.tcp.listen(32)
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind((self.host, self.port))
        self.running = True
        jobs = [self._accept_loop, self._udp_loop, self._game_loop]
        if self.discovery:
            jobs.append(self._discovery_loop)
        for job in jobs:
            threading.Thread(target=job, daemon=True, name=job.__name__).start()
        self.log(f"Máy chủ {C.GAME_NAME} đang chạy ở cổng {self.port} (TCP + UDP)")

    def stop(self):
        self.running = False
        for s in (self.tcp, self.udp):
            s.close()
        for c in list(self.clients.values()):
            c.close()
        time.sleep(0.1)
        self.db.close()

    def log_error(self):
        with open(C.data("server_errors.log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("==== %d/%m/%Y %H:%M:%S\n") + traceback.format_exc() + "\n")
        self.log("Có lỗi, xem BallRumble_DuLieu/server_errors.log")

    def _accept_loop(self):
        while self.running:
            try:
                sock, addr = self.tcp.accept()
            except OSError:
                if self.running:
                    continue
                return
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with self.lock:
                pid = next((i for i in range(1, 200) if i not in self.clients), None)
                if pid is None:
                    sock.close()
                    continue
                client = self.clients[pid] = Client(self, sock, addr, pid)
            client.start()

    # ------------------------------------------------------------ UDP
    def udp_send(self, data: bytes, addr):
        try:
            self.udp.sendto(data, addr)
        except OSError:
            pass

    def _udp_loop(self):
        while self.running:
            try:
                data, addr = self.udp.recvfrom(256)
                client = self.tokens.get(P.unpack_hello(data))
            except P.ProtocolError:
                continue
            except OSError:                              # Windows báo lỗi khi client vừa tắt; bỏ qua
                if self.running:
                    time.sleep(0.002)
                    continue
                return
            if client:                                   # mã lạ thì có thể là gói giả mạo: không trả lời
                client.udp_addr = addr
                self.udp_send(P.pack_hello_ok(), addr)

    def _discovery_loop(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("", C.DISCOVERY_PORT))
        except OSError:
            self.log("Không mở được cổng tìm máy chủ, người chơi cần nhập IP bằng tay")
            return
        s.settimeout(1.0)
        while self.running:
            try:
                data, addr = s.recvfrom(256)
                if data == C.DISCOVERY_MAGIC:
                    s.sendto(C.DISCOVERY_MAGIC + f"|{self.port}|{len(self.clients)}|{self.name}".encode(), addr)
            except OSError:
                continue
        s.close()

    # ------------------------------------------------------------ vòng lặp chính
    def _game_loop(self):
        nxt, beat = time.perf_counter(), 0
        while self.running:
            nxt += C.DT
            with self.lock:
                try:
                    self._match_queue()
                    beat += 1
                    if beat % 30 == 0:
                        self._send_crowd()
                except Exception:
                    self.log_error()
                for room in list(self.rooms.values()):
                    try:
                        room.update()
                        for snap, pids in room.feeds():
                            for pid in pids:
                                if pid in self.clients:
                                    self.clients[pid].send_fast(snap)
                        if room.closed:
                            self._close_room(room)
                    except Exception:
                        self.log_error()
                        self._close_room(room)
            now = time.perf_counter()
            if self.turbo:
                time.sleep(0.0005)
                nxt = now
            elif nxt > now:
                time.sleep(nxt - now)
            elif now - nxt > 0.5:                        # máy khựng lâu: không chạy bù
                nxt = now

    def _send_crowd(self):
        """Mỗi giây báo cho người ngoài sảnh biết có bao nhiêu người online và đang chờ trận."""
        here = [c for c in self.clients.values() if c.uid is not None and c.room is None]
        packet = {"type": "crowd", "online": sum(c.uid is not None for c in self.clients.values()),
                  "queue": {m: sum(c.queued == m for c in here) for m in ("1v1", "2v2")}}
        for c in here:
            c.send(packet)

    def _match_queue(self):
        """Ghép người đang chờ; chờ quá lâu thì lấp chỗ trống bằng máy."""
        for mode, size in (("1v1", 2), ("2v2", 4)):
            line = sorted((c for c in self.clients.values() if c.queued == mode), key=lambda c: c.queued_at)
            while line and (len(line) >= size or time.time() - line[0].queued_at > C.QUEUE_BOT_AFTER):
                group, line = line[:size], line[size:]
                room = self._new_room(mode, quick=True)
                for c in group:
                    c.queued = None
                    self._join(c, room)
                while len(room.players) < size:
                    room.add_bot()
                room.start()

    # ------------------------------------------------------------ phòng
    def _new_room(self, mode: str, quick=False) -> Room:
        if len(self.rooms) >= C.MAX_ROOMS:
            raise GameError("Máy chủ đã đủ phòng, thử lại sau ít phút")
        rid = next(i for i in iter(lambda: self.rng.randint(1000, 9999), None) if i not in self.rooms)
        if mode == "cup":
            room = Cup(rid, self._send_to, self._on_finish, quick)
            room.prize = self._cup_prize
        else:
            room = Room(rid, mode, self._send_to, self._on_finish, quick)
        self.rooms[rid] = room
        room.spend_gems = self._spend_gems
        return room

    def _spend_gems(self, uid: int, n: int):
        self.db.spend_gems(uid, n)
        for c in self.clients.values():
            if c.uid == uid:
                self._profile(c)

    def _join(self, c: Client, room: Room):
        u = self.db.profile(c.uid)
        if not room.add(Player(c.pid, u["name"], c.uid, u["balls"], u["level"], u["finisher"], u["favorite"], u["look"])):
            raise GameError("Phòng đã đầy hoặc đang đấu")
        c.room, c.queued = room, None
        room.sync()

    def _leave(self, c: Client):
        room, c.room = c.room, None
        if room:
            room.remove(c.pid)
            if room.closed:
                self._close_room(room)

    def _close_room(self, room: Room):
        self.rooms.pop(room.id, None)
        for c in self.clients.values():
            if c.room is room:
                c.room = None
                c.send({"type": "left"})
                self._profile(c)

    def _on_finish(self, room: Room, win: int, players: list) -> dict:
        side = lambda t: [(p.uid, p.name) for p in players if p.team == t]          # noqa: E731
        humans = sum(not p.bot for p in players)
        names = lambda t, me=None: ", ".join(p.name for p in players if p.team == t and p is not me)     # noqa: E731
        notes = {p.uid: {"foes": names(1 - p.team), "mates": names(p.team, p), "mine": room.hearts[p.team], "theirs": room.hearts[1 - p.team],
                         "balls": p.used, "dealt": round(p.dealt / C.HP_SHOW), "quit": p.pid not in room.players} for p in players if p.uid}
        out = self.db.finish_match(room.label, room.round, side(win), side(1 - win), humans, humans > 1 and not room.quick, room.quick, notes)
        for p in players:
            c = self.clients.get(p.pid)
            if c and p.uid:
                self._profile(c)
                p.balls = self.db.inventory(p.uid)
        return out

    def _cup_prize(self, uid: int, place: int, full: bool) -> dict:
        got = self.db.cup_prize(uid, place, full)
        for c in self.clients.values():
            if c.uid == uid:
                self._profile(c)
        return got

    def on_voice(self, c: Client, data: bytes):
        """Chuyển giọng nói cho những người khác trong phòng bạn bè. Máy chủ không lưu lại gì."""
        try:
            sound = P.unpack_voice(data)
        except P.ProtocolError:
            return
        now = time.time()
        c.voice_left = min(float(C.VOICE_PER_SEC), c.voice_left + (now - c.voice_t) * C.VOICE_PER_SEC)
        c.voice_t = now
        if c.voice_left < 1:
            return
        c.voice_left -= 1
        with self.lock:
            room = c.room
            if room is None or room.quick:               # ghép ngẫu nhiên với người lạ thì không mở mic
                return
            packet = P.pack_voice(sound, c.pid)
            for p in room.players.values():
                o = self.clients.get(p.pid)
                if o and o is not c and not p.bot:
                    if o.udp_addr:
                        self.udp_send(packet, o.udp_addr)
                    elif o.out.qsize() < 30:
                        o.send(packet)

    # ------------------------------------------------------------ xử lý gói tin
    def _send_to(self, pid: int, packet: dict):
        c = self.clients.get(pid)
        if c:
            c.send(packet)

    def _profile(self, c: Client):
        if c.uid is None:
            return
        now = time.time()
        self.db.add_online(c.uid, int(now - c.online_t))
        c.online_t += int(now - c.online_t)
        c.send({"type": "profile", **self.db.profile(c.uid)})

    def _auth(self, c: Client, p: dict):
        """Đăng ký, đăng nhập bằng mật khẩu, hoặc vào lại bằng mã ghi nhớ."""
        if p.get("ver") != C.VERSION:                    # bản khác nhau thì gói tin khác nhau, vào chỉ gây lỗi khó hiểu
            raise GameError("Bản game khác với máy chủ, hãy lấy bản mới nhất")
        how, key = p["how"], f"{c.addr[0]}|{str(p.get('name', '')).casefold()}"
        recent = [t for t in self.fails.get(key, []) if time.time() - t < 60]
        if len(recent) >= 5:
            raise GameError("Sai quá nhiều lần, hãy thử lại sau 1 phút")
        try:
            if how == "register":
                uid = self.db.register(p["name"], p["password"])
            elif how == "login":
                uid = self.db.login(p["name"], p["password"])
            elif how == "resume":
                uid = self.db.resume(p["session"])
            else:
                raise GameError("Yêu cầu không hợp lệ")
        except GameError as exc:
            if how == "login":
                self.fails[key] = recent + [time.time()]
            return c.send({"type": "auth_failed", "how": how, "text": str(exc)})
        self.fails.pop(key, None)
        c.session = p["session"] if how == "resume" else self.db.new_session(uid)
        with self.lock:
            for o in list(self.clients.values()):        # một tài khoản chỉ ở một nơi
                if o is not c and o.uid == uid:
                    o.send({"type": "kicked", "text": "Tài khoản vừa đăng nhập ở nơi khác"})
                    self._leave(o)
                    o.uid, o.queued = None, None
            c.uid, c.online_t = uid, time.time()
            c.name_ = self.db.profile(uid)["name"]
            c.send({"type": "auth_ok", "session": c.session, "name": c.name_})
            self._profile(c)
        self.log(f"{c.name_} đã vào ({c.addr[0]}{', qua tên miền' if c.conn.websocket else ''})")

    def on_packet(self, c: Client, p: dict):
        kind = p["type"]
        if kind == "ping":
            return c.send({"type": "pong", "t": p.get("t")})
        if kind == "hello":                              # gói mở đầu, để server biết client dùng TCP hay WebSocket
            return None
        if kind == "auth" and c.uid is None:
            return self._auth(c, p)                      # băm mật khẩu tốn thời gian nên để ngoài khóa
        if c.uid is None:
            return c.send({"type": "error", "text": "Bạn chưa đăng nhập"})
        with self.lock:
            room = c.room
            if kind == "logout":
                self._leave(c)
                self.db.end_session(c.session)
                c.uid = c.queued = None
                c.send({"type": "logged_out"})
            elif kind == "profile":
                self._profile(c)
            elif kind == "open":
                got = self.db.open_boxes(c.uid, p["count"], bool(p.get("free")))
                c.send({"type": "opened", "balls": got})
                self._profile(c)
            elif kind == "claim":
                c.send({"type": "claimed", **self.db.claim(c.uid, p["what"])})
                self._profile(c)
            elif kind == "favorite":
                self.db.set_favorite(c.uid, p["ball"])
                self._profile(c)
            elif kind == "look":
                self.db.set_look(c.uid, p["look"])
                self._profile(c)
            elif kind == "finisher":
                self.db.finisher(c.uid, p["item"])
                self._profile(c)
            elif kind == "history":
                c.send({"type": "history", **self.db.history(c.uid)})
            elif kind == "board":
                c.send({"type": "board", "rows": self.db.leaderboard()})
            elif kind == "rooms":
                c.send({"type": "rooms", "rows": [r.summary() for r in self.rooms.values() if not r.quick and r.phase == "lobby"],
                        "online": sum(o.uid is not None for o in self.clients.values())})
            elif room is None:
                self._outside(c, kind, p)
            else:
                self._inside(c, room, kind, p)

    def _outside(self, c: Client, kind: str, p: dict):
        if kind == "queue" and p["mode"] in ("1v1", "2v2"):
            c.queued, c.queued_at = p["mode"], time.time()
            c.send({"type": "queued", "mode": c.queued})
        elif kind == "unqueue":
            c.queued = None
            c.send({"type": "unqueued"})
        elif kind == "practice" and p["mode"] in C.MODES:
            room = self._new_room(p["mode"], quick=True)
            self._join(c, room)
            while len(room.players) < room.size:
                room.add_bot()
            room.start()
        elif kind == "create" and p["mode"] in C.MODES:
            self._join(c, self._new_room(p["mode"]))
        elif kind == "join":
            room = self.rooms.get(int(p["id"]))
            if room is None or room.quick:
                raise GameError("Không có phòng mang mã này")
            self._join(c, room)

    def _inside(self, c: Client, room: Room, kind: str, p: dict):
        host = room.host == c.pid
        if kind == "leave":
            self._leave(c)
            c.send({"type": "left"})
            self._profile(c)
        elif kind == "pick":
            room.choose(c.pid, p["ball"])
        elif kind == "reroll":
            room.reroll(c.pid)
        elif kind == "aim":
            room.set_aim(c.pid, p["a"], bool(p.get("lock")))
        elif kind == "swap":
            room.swap_team(c.pid)
        elif kind == "bot" and host and room.phase == "lobby":
            room.add_bot() if p.get("add") else room.remove_bot()
        elif kind == "start" and host:
            why = room.start()
            if why:
                raise GameError(why)
        elif kind == "again" and host:
            room.again(c.pid)
        elif kind == "chat":
            text = " ".join(str(p.get("text", "")).split())[:C.CHAT_MAX]
            if text and time.time() - c.chat_t > 0.5:
                c.chat_t = time.time()
                room.broadcast({"type": "chat", "pid": c.pid, "name": c.name_, "text": text})

    def on_leave(self, c: Client):
        with self.lock:
            self._leave(c)
            self.clients.pop(c.pid, None)
            self.tokens.pop(c.token, None)
            if c.uid is not None and self.running:
                try:
                    self.db.add_online(c.uid, int(time.time() - c.online_t))
                except Exception:
                    pass
        if c.name_ and self.running:
            self.log(f"{c.name_} đã thoát")
