"""Phần mạng của client: tìm máy chủ, kết nối, nhận ảnh chụp trận đấu và làm mượt chuyển động của bi."""

from __future__ import annotations

import queue
import socket
import threading
import time
from collections import deque
from typing import Dict, List, Optional

from common import config as C
from common import protocol as P


def discover(timeout: float = 1.5) -> List[dict]:
    """Hỏi cả mạng LAN xem máy nào đang chạy máy chủ Ball Rumble."""
    addrs = {"0.0.0.0"}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        addrs.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        addrs.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    socks, found = [], {}
    for ip in addrs:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((ip, 0))
            s.setblocking(False)
            targets = {"255.255.255.255", "127.0.0.1"}
            if ip != "0.0.0.0":
                a, b, c, d = map(int, ip.split("."))
                targets.add(f"{a}.{b}.{c}.255")
                targets.add(f"{a}.{b}.{c}.{d | 15}")       # điểm phát iPhone chia mạng /28
            for t in targets:
                try:
                    s.sendto(C.DISCOVERY_MAGIC, (t, C.DISCOVERY_PORT))
                except OSError:
                    pass
            socks.append(s)
        except OSError:
            continue
    end = time.time() + timeout
    while time.time() < end:
        for s in socks:
            try:
                data, addr = s.recvfrom(512)
                magic, port, online, name = data.decode("utf-8", "replace").split("|", 3)
                if magic.encode() == C.DISCOVERY_MAGIC:
                    found.setdefault(name, {"host": addr[0], "port": int(port), "online": int(online), "name": name})
            except (OSError, ValueError):
                continue
        time.sleep(0.03)
    for s in socks:
        s.close()
    return list(found.values())


class NetClient:
    """Chạy kết nối ở luồng phụ; giao diện lấy sự kiện từ hàng đợi `events` mỗi khung hình."""

    def __init__(self):
        self.events: "queue.Queue" = queue.Queue()
        self.conn: Optional[P.TcpConn] = None
        self.udp: Optional[socket.socket] = None
        self.udp_ready = False
        self.pid = 0
        self.token = b""
        self.gen = 0
        self.ping_ms = 0.0
        self.via = ""
        self.on_voice = lambda pid, sound: None          # gọi thẳng từ luồng mạng để giọng nói không phải chờ khung hình

    @property
    def connected(self) -> bool:
        return self.conn is not None

    def connect(self, host: str, port: int, retry: float = 0.0):
        """retry: số giây thử lại, dùng khi máy chủ trên chính máy này vừa được bật và chưa kịp sẵn sàng."""
        self.close()
        self.gen += 1
        threading.Thread(target=self._run, args=(host, port, self.gen, retry), daemon=True).start()

    def _run(self, host, port, gen, retry):
        end = time.time() + retry
        while time.time() < end:
            try:
                socket.create_connection((host, port), 0.3).close()
                break
            except OSError:
                time.sleep(0.2)
        try:
            conn = P.open_conn(host, port)
        except (OSError, P.ProtocolError) as exc:
            if gen == self.gen:
                self.events.put({"type": "connect_failed", "text": self._explain(exc, port)})
            return
        if gen != self.gen:
            conn.close()
            return
        self.conn = conn
        self.via = "Internet" if conn.websocket else "LAN"
        reason = "Mất kết nối với máy chủ"
        try:
            conn.send({"type": "hello"})
            while True:
                p = conn.recv()
                if isinstance(p, bytes):
                    self._fast(p)
                    continue
                if p["type"] == "welcome":
                    self.pid, self.token = p["pid"], bytes.fromhex(p["token"])
                    if p["udp"]:
                        threading.Thread(target=self._udp_loop, args=(host, port, gen), daemon=True).start()
                    threading.Thread(target=self._ping_loop, args=(gen,), daemon=True).start()
                elif p["type"] == "pong":
                    ms = (time.perf_counter() - p.get("t", 0)) * 1000
                    self.ping_ms = ms if not self.ping_ms else self.ping_ms * 0.7 + ms * 0.3
                    continue
                self.events.put(p)
        except P.ProtocolError as exc:
            reason = str(exc)
        except (OSError, ValueError):
            pass
        if gen == self.gen:
            self.conn = None
            self.events.put({"type": "disconnected", "text": reason})

    @staticmethod
    def _explain(exc, port) -> str:
        if isinstance(exc, socket.gaierror):
            return "Không tìm thấy địa chỉ này. Kiểm tra lại tên miền hoặc mạng Internet"
        if isinstance(exc, (socket.timeout, TimeoutError)):
            return "Máy chủ không trả lời. Kiểm tra cùng Wi-Fi và tường lửa của máy chủ"
        if isinstance(exc, ConnectionRefusedError):
            return "Máy này chưa chạy máy chủ, hoặc sai cổng"
        if port == 443:
            return "Máy chủ đang tắt. Nhờ chủ máy chủ mở game lên rồi thử lại"
        return f"Không kết nối được: {exc}"

    def _udp_loop(self, host, port, gen):
        """Xin mở đường UDP; 5 lần không được thì dùng tạm kênh TCP."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.3)
        try:
            s.connect((host, port))
            for _ in range(5):
                s.send(P.pack_hello(self.token))
                try:
                    if P.unpack_server(s.recv(2048))[0] == P.U_HELLO_OK:
                        break
                except (OSError, P.ProtocolError):
                    continue
            else:
                s.close()
                return
            self.udp, self.udp_ready = s, True
            s.settimeout(1.0)
            while gen == self.gen:
                try:
                    self._fast(s.recv(2048))
                except OSError:
                    continue
        except OSError:
            pass

    def _fast(self, data: bytes):
        try:
            kind, snap = P.unpack_server(data)
        except P.ProtocolError:
            return
        if kind == P.U_VOICE:
            self.on_voice(snap["pid"], snap["sound"])
        elif kind == P.U_SNAP:
            snap["at"] = time.perf_counter()
            self.events.put(snap)

    def _ping_loop(self, gen):
        while gen == self.gen and self.conn:
            self.send(type="ping", t=time.perf_counter())
            time.sleep(1.0)

    def send_voice(self, sound: bytes):
        conn = self.conn
        if conn:
            try:
                conn.send(P.pack_voice(sound))
            except OSError:
                pass

    def send(self, **packet):
        conn = self.conn
        if conn:
            try:
                conn.send(packet)
            except OSError:
                pass

    def close(self):
        self.gen += 1
        self.udp_ready = False
        conn, self.conn = self.conn, None
        if conn:
            conn.close()
        if self.udp:
            self.udp.close()
            self.udp = None
        self.ping_ms = 0.0


class Timeline:
    """Dòng thời gian của trận: vẽ trễ 100 ms rồi NỘI SUY giữa hai ảnh chụp nên bi lăn mượt dù mạng giật."""

    def __init__(self):
        self.snaps: deque = deque(maxlen=60)
        self.offset = None                               # lệch giờ giữa đồng hồ máy mình và nhịp của server
        self.last = -1
        self.t = 0.0                                     # đang vẽ tới giây thứ mấy của hiệp

    def push(self, s: dict):
        if s["tick"] <= self.last:                       # gói UDP đến trễ hơn gói mới thì bỏ
            return
        self.last = s["tick"]
        st = s["tick"] * C.DT
        off = s["at"] - st
        if self.offset is None or off < self.offset or off > self.offset + 0.5:
            self.offset = off
        else:
            self.offset += (off - self.offset) * 0.01
        self.snaps.append((st, s))

    def view(self, now: float):
        """-> (các viên bi, các vật thể) tại thời điểm cần vẽ."""
        if not self.snaps:
            return {}, {}
        want = now - self.offset - C.INTERP_DELAY
        a = b = self.snaps[-1]
        for i in range(len(self.snaps) - 1, 0, -1):
            if self.snaps[i - 1][0] <= want:
                a, b = self.snaps[i - 1], self.snaps[i]
                break
        else:
            if want < self.snaps[0][0]:
                a = b = self.snaps[0]
        k = 0.0 if a is b else min(1.0, max(0.0, (want - a[0]) / (b[0] - a[0])))
        self.t = a[1]["t"] + (b[1]["t"] - a[1]["t"]) * k

        def blend(old, new, wrap=False):
            out = {}
            for uid, q in new.items():
                p = old.get(uid, q)
                if abs(p["x"] - q["x"]) + abs(p["y"] - q["y"]) > 4:       # dịch chuyển tức thời thì không kéo lê
                    p = q
                r = dict(q)
                r["x"], r["y"] = p["x"] + (q["x"] - p["x"]) * k, p["y"] + (q["y"] - p["y"]) * k
                if wrap:
                    d = (q["ang"] - p["ang"] + 3.14159265) % 6.2831853 - 3.14159265
                    r["ang"] = p["ang"] + d * k
                elif "age" in q:
                    r["age"] = p["age"] + (q["age"] - p["age"]) * k
                out[uid] = r
            return out
        return blend(a[1]["balls"], b[1]["balls"], True), blend(a[1]["things"], b[1]["things"])
