"""Hai người chơi thật sự đấu với nhau qua tên miền:  python tests/test_internet.py
Chạy trên máy đang mở máy chủ (2_mo_may_chu.bat). Dùng mã phiên tạo từ CSDL nên không cần gõ mật khẩu."""
import os
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from client.net import NetClient                                  # noqa: E402
from common import config as C                                    # noqa: E402
from server.database import Database                              # noqa: E402

LOG = open(C.data("internet.log"), "w", encoding="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def say(text):
    for out in (sys.stdout, LOG):
        print(time.strftime("[%H:%M:%S] ") + text, file=out, flush=True)


class Player:
    def __init__(self, name, session):
        self.name, self.net, self.box, self.snaps, self.room = name, NetClient(), [], [], None
        for _ in range(150):                                      # tên miền mới tạo có khi nửa tiếng sau mạng nhà mới nhận ra
            self.net.connect(C.PUBLIC_SERVER, 443)
            p = self.wait(("welcome", "connect_failed", "disconnected"), 15)
            if p and p["type"] == "welcome":
                break
            say(f"{name}: chưa vào được ({p and p['text']}), thử lại")
            if os.name == "nt":
                subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
            time.sleep(12)
        else:
            raise SystemExit("Không nối được tên miền")
        self.net.send(type="auth", ver=C.VERSION, how="resume", session=session)
        p = self.wait(("auth_ok", "auth_failed"), 15)
        if not p or p["type"] != "auth_ok":
            raise SystemExit(f"{name} không đăng nhập được: {p}. Máy chủ đang chạy có phải ở thư mục này không?")
        say(f"{name}: đã đăng nhập qua {C.PUBLIC_SERVER}, đường truyền {self.net.via}")

    def pump(self):
        while not self.net.events.empty():
            p = self.net.events.get()
            if p["type"] == "snap":
                self.snaps.append(p["at"])
            else:
                if p["type"] == "room":
                    self.room = p
                self.box.append(p)

    def wait(self, kinds, sec):
        end = time.time() + sec
        while time.time() < end:
            self.pump()
            for i, p in enumerate(self.box):
                if p["type"] in kinds:
                    del self.box[:i + 1]
                    return p
            time.sleep(0.005)
        return None


def main():
    db = Database(C.data("ballrumble.db"))
    users = db.db.execute("SELECT id, name FROM users WHERE name IN ('Duong', 'Phuc') ORDER BY name").fetchall()
    a, b = (Player(u["name"], db.new_session(u["id"])) for u in users)
    a.net.send(type="create", mode="1v1")
    rid = a.wait(("room",), 10)["id"]
    b.net.send(type="join", id=rid)
    b.wait(("room",), 10)
    say(f"Hai người đã vào chung phòng {rid}")
    time.sleep(1)
    a.net.send(type="start")
    pings, result, end = [], None, time.time() + 420
    acted = {}
    while time.time() < end and not result:
        for p in (a, b):
            p.pump()
            for q in p.box:
                if q["type"] == "offer":
                    p.net.send(type="pick", ball=q["balls"][0])
                elif q["type"] == "round_end" and p is a:
                    say(f"Hết một hiệp, tim còn {q['hearts'][0]} – {q['hearts'][1]}")
                elif q["type"] == "result" and p is b:
                    result = q
            p.box.clear()
            r = p.room
            if r and r["phase"] == "aim" and acted.get(p.name) != r["round"]:
                acted[p.name] = r["round"]
                p.net.send(type="aim", a=0.6 if p is a else 2.4, lock=True)
        if a.net.ping_ms:
            pings.append(a.net.ping_ms)
        time.sleep(0.01)
    if not result:
        raise SystemExit("Trận không kết thúc đúng hạn")
    gaps = [y - x for x, y in zip(b.snaps, b.snaps[1:]) if y - x < 1]
    say("Kết quả: " + ", ".join(f"{r['name']} {'thắng' if r['won'] else 'thua'}" for r in result["rows"]))
    say(f"Độ trễ khứ hồi: giữa {statistics.median(pings):.0f} ms, cao nhất {max(pings):.0f} ms")
    say(f"Ảnh chụp trận đấu: {len(b.snaps)} gói, trung bình {1 / statistics.mean(gaps):.1f} gói/giây, khựng lâu nhất {max(gaps) * 1000:.0f} ms")
    say("ĐẠT: chơi trọn một trận qua Internet")
    for p in (a, b):
        p.net.send(type="leave")
    time.sleep(0.5)
    a.net.close()
    b.net.close()


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        say(f"HỎNG: {exc}")
    except Exception as exc:
        say(f"HỎNG: {type(exc).__name__}: {exc}")
