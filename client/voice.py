"""Trò chuyện bằng giọng nói: thu micro, nén, gửi đi; nhận, giải nén, trộn rồi phát ra loa.

Mỗi giây có khoảng 31 mẩu, mỗi mẩu 512 mẫu (32 ms). Mỗi mẫu 16 bit được nén còn 8 bit theo luật mu (như điện thoại bàn),
nên một người nói chỉ tốn khoảng 16 KB mỗi giây. Lúc im lặng thì không gửi gì."""

from __future__ import annotations

import ctypes
import glob
import math
import os
import threading
import time
from array import array
from collections import deque
from typing import Dict

from common import config as C

MU = 255.0
_DEC = array("h", (round(math.copysign(((1 + MU) ** (abs(i - 128) / 127) - 1) / MU, i - 128) * 32767) if i else -32767 for i in range(256)))
_ENC = bytearray(65536)
for _s in range(-32768, 32768):
    _ENC[_s & 0xFFFF] = 128 + round(math.copysign(math.log1p(MU * min(1.0, abs(_s) / 32767)) / math.log1p(MU), _s) * 127)
GATE = 420                                                 # nhỏ hơn mức này coi như im lặng
HOLD = 0.45                                                # nói xong vẫn gửi thêm một chút để không cụt chữ
READY = 3                                                  # gom đủ 3 mẩu (96 ms) mới phát, để mạng giật không bị rè
MOST = 10
AHEAD = 3                                                  # loa luôn được đệm trước 3 mẩu


def encode(samples) -> bytes:
    return bytes(_ENC[s & 0xFFFF] for s in samples)


def decode(sound: bytes) -> array:
    return array("h", (_DEC[b] for b in sound))


class _Spec(ctypes.Structure):
    _fields_ = [("freq", ctypes.c_int), ("format", ctypes.c_uint16), ("channels", ctypes.c_uint8), ("silence", ctypes.c_uint8), ("samples", ctypes.c_uint16),
                ("padding", ctypes.c_uint16), ("size", ctypes.c_uint32), ("callback", ctypes.c_void_p), ("userdata", ctypes.c_void_p)]


class Device:
    """Thiết bị thu hoặc phát của SDL, dùng kiểu hàng đợi.

    pygame cũng mở được micro nhưng bắt buộc dùng hàm gọi ngược: đóng micro đúng lúc hàm đó đang chờ Python thì game treo cứng.
    Gọi thẳng thư viện SDL đi kèm pygame thì không có hàm gọi ngược nên không thể treo."""
    _sdl = None

    @classmethod
    def sdl(cls):
        if cls._sdl is None:
            import pygame
            here = os.path.dirname(pygame.__file__)
            found = glob.glob(os.path.join(here, "SDL2.dll")) + glob.glob(os.path.join(here, "..", "pygame_ce.libs", "libSDL2-2*"))
            lib = ctypes.CDLL(os.path.abspath(found[0]))
            lib.SDL_OpenAudioDevice.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(_Spec), ctypes.POINTER(_Spec), ctypes.c_int]
            lib.SDL_OpenAudioDevice.restype = ctypes.c_uint32
            lib.SDL_CloseAudioDevice.argtypes = [ctypes.c_uint32]
            lib.SDL_PauseAudioDevice.argtypes = [ctypes.c_uint32, ctypes.c_int]
            lib.SDL_GetQueuedAudioSize.argtypes = [ctypes.c_uint32]
            lib.SDL_GetQueuedAudioSize.restype = ctypes.c_uint32
            lib.SDL_QueueAudio.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
            lib.SDL_DequeueAudio.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
            lib.SDL_DequeueAudio.restype = ctypes.c_uint32
            lib.SDL_InitSubSystem(0x10)
            cls._sdl = lib
        return cls._sdl

    def __init__(self, capture: bool):
        lib = self.sdl()
        want = _Spec(freq=C.VOICE_RATE, format=0x8010, channels=1, samples=C.VOICE_CHUNK)       # 0x8010: số nguyên 16 bit có dấu
        self.id = lib.SDL_OpenAudioDevice(None, int(capture), ctypes.byref(want), ctypes.byref(_Spec()), 0)
        if not self.id:
            raise OSError("không mở được thiết bị âm thanh")
        lib.SDL_PauseAudioDevice(self.id, 0)

    def waiting(self) -> int:
        """Số byte đang nằm trong hàng đợi."""
        return self._sdl.SDL_GetQueuedAudioSize(self.id)

    def read(self, n: int) -> bytes:
        buf = ctypes.create_string_buffer(n)
        got = self._sdl.SDL_DequeueAudio(self.id, buf, n)
        return buf.raw[:got]

    def write(self, data: bytes):
        self._sdl.SDL_QueueAudio(self.id, data, len(data))

    def close(self):
        self._sdl.SDL_CloseAudioDevice(self.id)


class Voice:
    def __init__(self, send, volume=0.9):
        self.send, self.volume = send, volume
        self.on = False                                    # mic đang mở
        self.muted = False                                 # không nghe người khác
        self.loop = False                                  # thử mic: nghe lại chính mình
        self.level = 0.0                                   # độ to của giọng mình, 0 tới 1
        self.talk: Dict[int, float] = {}                   # ai nói, lần cuối lúc nào
        self.mic = self.speaker = None
        self.lines: Dict[int, deque] = {}
        self.live: set = set()
        self.lock = threading.Lock()
        self.last_loud = 0.0
        self.dev_lock = threading.Lock()                   # giữ khi mở, đóng hoặc đọc ghi thiết bị
        threading.Thread(target=self._pump, daemon=True).start()

    # ------------------------------------------------------------ mở, đóng thiết bị
    def open_mic(self) -> str:
        """Trả về chuỗi rỗng nếu mở được, không thì là lời giải thích cho người chơi."""
        with self.dev_lock:
            if self.mic is None:
                try:
                    self.mic = Device(True)
                except Exception:
                    return "Không mở được micro. Cắm micro hoặc bật quyền trong Settings, Privacy, Microphone"
            self.on = True
        return ""

    def close_mic(self):
        """Đóng hẳn thiết bị thu, nên khi mic tắt thì game không nghe gì cả."""
        with self.dev_lock:
            self.on = self.loop = False
            self.level = 0.0
            mic, self.mic = self.mic, None
            if mic:
                mic.close()

    def open_speaker(self):
        with self.dev_lock:
            if self.speaker is None:
                try:
                    self.speaker = Device(False)
                except Exception:
                    self.speaker = False                   # máy không có loa: bỏ qua, không thử lại liên tục

    def close(self):
        self.close_mic()
        with self.dev_lock:
            dev, self.speaker = self.speaker, None
            if dev:
                dev.close()
        with self.lock:
            self.lines.clear()
            self.live.clear()
        self.talk.clear()

    # ------------------------------------------------------------ thu và gửi
    def _pump(self):
        """Luồng riêng: lấy tiếng từ micro đem gửi, và giữ cho loa luôn có đủ tiếng để phát."""
        size = C.VOICE_CHUNK * 2
        while True:
            sounds = []
            with self.dev_lock:
                while self.mic and self.mic.waiting() >= size:
                    sound = self._heard_me(self.mic.read(size))
                    if sound:
                        sounds.append(sound)
                while self.speaker and self.speaker.waiting() < AHEAD * size:
                    self.speaker.write(self.mix(C.VOICE_CHUNK).tobytes())
                busy, loop = bool(self.mic or self.speaker), self.loop
            for sound in sounds[-MOST:]:                   # gửi ở ngoài khóa: mạng chậm cũng không làm kẹt nút tắt mic
                if loop:
                    self.hear(0, sound)
                else:
                    self.talk[-1] = time.perf_counter()    # -1 là chính mình
                    self.send(sound)
            time.sleep(0.008 if busy else 0.1)

    def _heard_me(self, raw: bytes) -> bytes:
        """Đo độ to, trả về mẩu đã nén; im lặng thì trả về rỗng."""
        part = array("h")
        part.frombytes(raw)
        peak = max(max(part), -min(part))
        self.level += (min(1.0, peak / 14000) - self.level) * 0.4
        now = time.perf_counter()
        if peak > GATE:
            self.last_loud = now
        return encode(part) if now - self.last_loud < HOLD else b""

    # ------------------------------------------------------------ nhận và phát
    def hear(self, pid: int, sound: bytes):
        if self.muted and not self.loop:
            return
        self.talk[pid] = time.perf_counter()
        with self.lock:
            line = self.lines.setdefault(pid, deque(maxlen=MOST))
            line.append(decode(sound))
            if len(line) >= READY:
                self.live.add(pid)

    def mix(self, n: int) -> array:
        """Trộn giọng của mọi người thành n mẫu."""
        parts = []
        with self.lock:
            for pid in list(self.live):
                line, out = self.lines[pid], array("h")
                while line and len(out) < n:
                    part = line.popleft()
                    need = n - len(out)
                    if len(part) > need:
                        line.appendleft(part[need:])
                        part = part[:need]
                    out.extend(part)
                if not line:
                    self.live.discard(pid)                 # hết tiếng: chờ gom lại đủ rồi mới phát tiếp
                parts.append(out)
        if not parts:
            return array("h", bytes(2 * n))
        v, total = self.volume, [0] * n
        for p in parts:
            for i, s in enumerate(p):
                total[i] += s
        return array("h", (max(-32767, min(32767, int(s * v))) for s in total))

    def talking(self, pid: int) -> bool:
        return time.perf_counter() - self.talk.get(pid, -9) < 0.35
