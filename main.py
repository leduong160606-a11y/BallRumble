"""Ball Rumble.   Mở game: python main.py      Mở máy chủ: python main.py server"""

import glob
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

from common import config as C                      # noqa: E402


def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
        ips.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


def open_tunnel():
    """Mở đường hầm Cloudflare để bạn bè ở mạng khác vào được qua tên miền."""
    spots = [shutil.which("cloudflared")]
    for var, tail in (("ProgramFiles", "cloudflared/cloudflared.exe"), ("ProgramFiles(x86)", "cloudflared/cloudflared.exe"),
                      ("LOCALAPPDATA", "Microsoft/WinGet/Packages/Cloudflare.cloudflared*/cloudflared.exe")):
        if os.environ.get(var):
            spots += glob.glob(os.path.join(os.environ[var], tail))
    exe = next((s for s in spots if s), None)
    if not exe:
        print("Chưa có cloudflared nên chỉ chơi được cùng Wi-Fi", flush=True)
        return None
    return subprocess.Popen([exe, "tunnel", "--loglevel", "warn", "run", "--url", f"http://127.0.0.1:{C.PORT}", C.TUNNEL],
                            stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def run_server(child: bool) -> int:
    from server.game_server import GameServer
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    def log(text):
        print(time.strftime("[%H:%M:%S] ") + text, flush=True)
    server = GameServer(log=log)
    try:
        server.start()
    except OSError as exc:
        log(f"Không mở được cổng {C.PORT}: {exc}. Có thể một máy chủ khác đang chạy.")
        return 1
    tunnel = open_tunnel() if child and os.path.exists(C.data(C.HOST_MARK)) else None
    for ip in lan_ips():
        log(f"Máy cùng Wi-Fi nhập: {ip}:{C.PORT}")
    try:
        if child:                                    # game đóng thì đường ống stdin đóng theo, máy chủ tự tắt
            sys.stdin.read()
        else:
            log("Nhấn Ctrl + C để tắt máy chủ")
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    if tunnel:
        tunnel.terminate()
    server.stop()
    log("Đã tắt máy chủ")
    return 0


def desktop_shortcut():
    """Lần đầu mở game thì đặt biểu tượng Ball Rumble ra màn hình nền, lần sau nhấp vào đó là chơi."""
    mark = C.data("da_tao_bieu_tuong")
    if os.name != "nt" or os.path.exists(mark):
        return
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    env = dict(os.environ, BR_EXE=exe if os.path.exists(exe) else sys.executable, BR_MAIN=os.path.join(ROOT, "main.py"), BR_DIR=ROOT, BR_ICON=os.path.join(ROOT, "logo.ico"))
    script = ("$p = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ball Rumble.lnk';"
              "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p);"
              "$s.TargetPath = $env:BR_EXE; $s.Arguments = [char]34 + $env:BR_MAIN + [char]34;"
              "$s.WorkingDirectory = $env:BR_DIR; $s.IconLocation = $env:BR_ICON; $s.Save()")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, creationflags=subprocess.CREATE_NO_WINDOW, timeout=20)
        if done.returncode == 0:
            open(mark, "w").close()
    except (OSError, subprocess.SubprocessError):
        pass                                         # không tạo được thì vẫn mở game bình thường


def fail(title, text):
    """Hiện lỗi bằng cửa sổ, vì game được mở không kèm cửa sổ lệnh."""
    with open(C.data("client_errors.log"), "a", encoding="utf-8") as fh:
        fh.write(time.strftime("==== %d/%m/%Y %H:%M:%S\n") + traceback.format_exc() + "\n")
    try:
        import tkinter
        from tkinter import messagebox
        tkinter.Tk().withdraw()
        messagebox.showerror(title, text)
    except Exception:
        print(title, "-", text)


def run_client() -> int:
    try:
        import pygame                                # noqa: F401
    except ImportError:
        fail("Thiếu thư viện", "Hãy mở game bằng 1_choi_game.bat để tự cài thư viện.")
        return 1
    try:
        threading.Thread(target=desktop_shortcut, daemon=True).start()
        from client.app import main
        main()
    except Exception as exc:
        fail("Game gặp lỗi", f"{exc}\n\nChi tiết trong BallRumble_DuLieu/client_errors.log")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run_server("--child" in sys.argv) if "server" in sys.argv else run_client())
