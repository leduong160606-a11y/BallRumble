"""
Giao thức mạng của Ball Rumble.

Kênh TIN CẬY (TCP, hoặc WebSocket khi chơi qua tên miền): đăng nhập, mở hộp, phòng, chọn bi, sự kiện trong trận, chat.
    khung TCP = [4 byte: bit cao nhất = nhị phân?, 31 bit còn lại = độ dài][nội dung]
Kênh NHANH (UDP): ảnh chụp vị trí các viên bi 30 lần/giây. Mất một gói thì gói sau bù ngay, không cần gửi lại.
    UDP bị chặn hoặc đang đi qua tên miền thì ảnh chụp được gửi nhờ kênh tin cậy dưới dạng nhị phân.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import socket
import ssl
import struct
import urllib.request
import threading
from typing import Tuple, Union

from . import config as C


class ProtocolError(Exception):
    pass


def recv_exact(sock, size: int) -> bytes:
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise ConnectionError("Kết nối đã đóng")
        buf.extend(chunk)
    return bytes(buf)


def _decode(body: bytes) -> dict:
    try:
        packet = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProtocolError("Gói tin không phải JSON") from exc
    if not isinstance(packet, dict) or not isinstance(packet.get("type"), str):
        raise ProtocolError("Gói tin thiếu trường 'type'")
    return packet


class TcpConn:
    """Kênh tin cậy trên TCP thường. recv() trả về dict (JSON) hoặc bytes (gói nhanh gửi nhờ)."""
    websocket = False
    HEAD = struct.Struct("!I")

    def __init__(self, sock):
        self.sock = sock
        self.lock = threading.Lock()

    def send(self, data: Union[dict, bytes]):
        binary = isinstance(data, (bytes, bytearray))
        body = data if binary else json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with self.lock:
            self.sock.sendall(self.HEAD.pack(len(body) | (0x80000000 if binary else 0)) + body)

    def recv(self) -> Union[dict, bytes]:
        (head,) = self.HEAD.unpack(recv_exact(self.sock, 4))
        size = head & 0x7FFFFFFF
        if not 0 < size <= C.MAX_PACKET:
            raise ProtocolError(f"Độ dài gói không hợp lệ: {size}")
        body = recv_exact(self.sock, size)
        return body if head & 0x80000000 else _decode(body)

    def close(self):
        for fn in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                fn()
            except OSError:
                pass


class WsConn(TcpConn):
    """Kênh tin cậy bọc trong WebSocket (RFC 6455) để đi qua được Cloudflare Tunnel."""
    websocket = True
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, sock, is_client: bool):
        super().__init__(sock)
        self.is_client = is_client

    @classmethod
    def accept_key(cls, key: str) -> str:
        return base64.b64encode(hashlib.sha1((key + cls.GUID).encode()).digest()).decode()

    @staticmethod
    def read_head(sock) -> Tuple[str, dict]:
        """Đọc phần đầu HTTP từng byte để không đọc lấn sang khung WebSocket đầu tiên."""
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            head += recv_exact(sock, 1)
            if len(head) > 16384:
                raise ProtocolError("Phần đầu HTTP quá dài")
        lines = head.decode("latin-1").split("\r\n")
        pairs = (ln.partition(":") for ln in lines[1:] if ":" in ln)
        return lines[0], {k.strip().lower(): v.strip() for k, _, v in pairs}

    @classmethod
    def connect(cls, sock, host: str) -> "WsConn":
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall((f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nUser-Agent: BallRumble\r\n\r\n").encode())
        status, headers = cls.read_head(sock)
        if " 101" not in status:
            raise ConnectionError(f"Máy chủ chưa mở tên miền ({status.strip()})")
        if headers.get("sec-websocket-accept") != cls.accept_key(key):
            raise ProtocolError("Bắt tay WebSocket sai")
        return cls(sock, True)

    @classmethod
    def accept(cls, sock) -> "WsConn":
        status, headers = cls.read_head(sock)
        key = headers.get("sec-websocket-key")
        if not key or not status.startswith("GET "):
            body = "Máy chủ Ball Rumble đang chạy. Hãy mở game trên máy tính để vào chơi.".encode()
            sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n"
                         b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
            raise ConnectionError("Yêu cầu HTTP thường")
        sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {cls.accept_key(key)}\r\n\r\n").encode())
        return cls(sock, False)

    @staticmethod
    def _xor(data: bytes, mask: bytes) -> bytes:
        n = len(data)
        key = (mask * (n // 4 + 1))[:n]
        return (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(n, "big")

    def _frame(self, op: int, body: bytes):
        n, m = len(body), 0x80 if self.is_client else 0
        head = (struct.pack("!BB", 0x80 | op, m | n) if n < 126 else
                struct.pack("!BBH", 0x80 | op, m | 126, n) if n < 65536 else struct.pack("!BBQ", 0x80 | op, m | 127, n))
        if m:                                       # client bắt buộc che mặt nạ dữ liệu
            mask = os.urandom(4)
            head, body = head + mask, self._xor(body, mask) if n else b""
        with self.lock:
            self.sock.sendall(head + body)

    def send(self, data):
        if isinstance(data, (bytes, bytearray)):
            self._frame(2, bytes(data))
        else:
            self._frame(1, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def recv(self):
        body, kind = b"", None
        while True:
            b1, b2 = recv_exact(self.sock, 2)
            op, size = b1 & 15, b2 & 127
            if size == 126:
                (size,) = struct.unpack("!H", recv_exact(self.sock, 2))
            elif size == 127:
                (size,) = struct.unpack("!Q", recv_exact(self.sock, 8))
            if size + len(body) > C.MAX_PACKET:
                raise ProtocolError("Khung WebSocket quá lớn")
            mask = recv_exact(self.sock, 4) if b2 & 0x80 else None
            data = recv_exact(self.sock, size) if size else b""
            if mask and data:
                data = self._xor(data, mask)
            if op == 8:
                raise ConnectionError("Kết nối đã đóng")
            if op == 9:
                self._frame(10, data)
            if op in (9, 10):
                continue
            kind = op or kind
            body += data
            if b1 & 0x80:
                return body if kind == 2 else _decode(body)


def _ask_cloudflare(host: str) -> str:
    """Tên miền vừa tạo thì mạng nhà có thể chưa biết; hỏi thẳng máy chủ tên miền 1.1.1.1 qua HTTPS."""
    ask = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A", headers={"Accept": "application/dns-json"})
    with urllib.request.urlopen(ask, timeout=6) as r:
        found = [a["data"] for a in json.load(r).get("Answer", []) if a["type"] == 1]
    if not found:
        raise socket.gaierror("Không tìm thấy tên miền")
    return found[0]


def open_conn(host: str, port: int, timeout: float = 6.0) -> TcpConn:
    """Cổng 443 -> WebSocket bảo mật qua tên miền; cổng khác -> TCP thường trong LAN."""
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except socket.gaierror:
        if port != 443:
            raise
        sock = socket.create_connection((_ask_cloudflare(host), port), timeout=timeout)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if port == 443:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        conn = WsConn.connect(sock, host)
    else:
        conn = TcpConn(sock)
    sock.settimeout(None)
    return conn


def accept_conn(sock) -> TcpConn:
    """Server nhìn 4 byte đầu để biết client dùng TCP thường hay WebSocket, nên chỉ cần một cổng."""
    first = sock.recv(4, socket.MSG_PEEK)
    if not first:
        raise ConnectionError("Kết nối đã đóng")
    return WsConn.accept(sock) if first in (b"GET ", b"HEAD") else TcpConn(sock)


# ===================================================================== GÓI NHANH
MAGIC = 0xB1
U_HELLO, U_HELLO_OK, U_SNAP, U_VOICE = 1, 2, 3, 4
TOKEN_LEN = 8
_HEAD = struct.Struct("!BB")
_SNAP = struct.Struct("!IHBB")               # nhịp, thời gian của hiệp (0,01 s), số bi, số vật thể
_BALL = struct.Struct("!HBBHhhHHH")          # số hiệu, chủ, loại bi, cờ, x, y (cm), máu, máu tối đa, góc (laser / vệ tinh)
_THING = struct.Struct("!HBBhhBB")           # số hiệu, loại, đội, x, y (cm), bán kính (5 cm), tuổi hoặc thời gian còn lại của thiên thạch (0,05 s)
F_MAIN = 1 << 12


def pack_hello(token: bytes) -> bytes:
    return _HEAD.pack(MAGIC, U_HELLO) + token


def pack_hello_ok() -> bytes:
    return _HEAD.pack(MAGIC, U_HELLO_OK)


def unpack_hello(data: bytes) -> bytes:
    """Trả về mã phiên trong gói xin mở đường UDP."""
    if len(data) != 2 + TOKEN_LEN or data[0] != MAGIC or data[1] != U_HELLO:
        raise ProtocolError("Gói nhanh lạ")
    return data[2:]


def pack_voice(sound: bytes, pid: int = 0) -> bytes:
    """Một mẩu giọng nói 32 ms đã nén. Client gửi pid = 0, server điền đúng số của người nói rồi chuyển tiếp."""
    return _HEAD.pack(MAGIC, U_VOICE) + bytes((pid,)) + sound


def unpack_voice(data: bytes) -> bytes:
    if len(data) != 3 + C.VOICE_CHUNK or data[0] != MAGIC or data[1] != U_VOICE:
        raise ProtocolError("Gói giọng nói lạ")
    return data[3:]


def _cm(v):
    return max(-32768, min(32767, round(v * 100)))


def pack_snapshot(tick: int, battle) -> bytes:
    balls = [b for b in battle.balls.values() if b.alive or b.main][:24]
    things = list(battle.things.values())[:50]
    out = [_HEAD.pack(MAGIC, U_SNAP), _SNAP.pack(tick & 0xFFFFFFFF, min(65535, round(battle.t * 100)), len(balls), len(things))]
    for b in balls:
        ang = b.laser_a if b.laser > 0 else b.orbit_a
        out.append(_BALL.pack(b.uid, b.owner, C.BALL_IDS.index(b.kind), b.flags() | (F_MAIN if b.main else 0), _cm(b.x), _cm(b.y),
                              math.ceil(b.hp / C.HP_SHOW), math.ceil(b.max_hp / C.HP_SHOW), round(ang / (2 * math.pi) * 65536) & 0xFFFF))
    for t in things:
        out.append(_THING.pack(t.uid, t.kind, t.team & 255, _cm(t.x), _cm(t.y), min(255, round(t.r * 20)), min(255, round((t.life if t.kind == 7 else t.t) * 20))))
    return b"".join(out)


def unpack_server(data: bytes) -> Tuple[int, dict]:
    try:
        magic, kind = _HEAD.unpack_from(data)
        if magic != MAGIC or kind not in (U_HELLO_OK, U_SNAP, U_VOICE):
            raise ProtocolError("Gói nhanh lạ")
        if kind == U_HELLO_OK:
            return kind, {}
        if kind == U_VOICE:
            return kind, {"pid": data[2], "sound": unpack_voice(data)}
        tick, t, nb, nt = _SNAP.unpack_from(data, 2)
        off = 2 + _SNAP.size
        snap = {"type": "snap", "tick": tick, "t": t / 100, "balls": {}, "things": {}}
        for _ in range(nb):
            uid, owner, k, flags, x, y, hp, mx, ang = _BALL.unpack_from(data, off)
            off += _BALL.size
            snap["balls"][uid] = dict(owner=owner, kind=C.BALL_IDS[k], flags=flags, x=x / 100, y=y / 100, hp=hp, max=mx,
                                      ang=ang / 65536 * 2 * math.pi)
        for _ in range(nt):
            uid, k, team, x, y, r, age = _THING.unpack_from(data, off)
            off += _THING.size
            snap["things"][uid] = dict(kind=k, team=team, x=x / 100, y=y / 100, r=r / 20, age=age / 20)
        return kind, snap
    except (struct.error, IndexError) as exc:
        raise ProtocolError("Gói nhanh hỏng") from exc
