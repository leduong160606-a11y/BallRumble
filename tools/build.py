"""Vẽ lại toàn bộ hình, tạo âm thanh, nén nhỏ (WebP, OGG) rồi đóng thành assets.zip:  python tools/build.py
Cần thêm: pip install pillow numpy cairocffi opencv-python-headless, và chương trình ffmpeg"""
import os
import shutil
import subprocess
import sys
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
with zipfile.ZipFile("assets.zip") as z:                   # lấy phông chữ có sẵn
    z.extractall("assets", [n for n in z.namelist() if n.startswith("fonts/")])
os.makedirs("assets/art", exist_ok=True)
os.makedirs("assets/sounds", exist_ok=True)
for name in ("people", "balls", "scene", "logo", "sounds"):
    subprocess.run([sys.executable, f"tools/make_{name}.py"], check=True)
for folder, _, files in os.walk("assets"):
    for f in files:
        path, new = os.path.join(folder, f), os.path.join(folder, os.path.splitext(f)[0])
        if f.endswith(".png"):
            Image.open(path).convert("RGBA").save(new + ".webp", quality=85, method=4)
            os.remove(path)
        elif f.endswith(".wav"):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", path, "-c:a", "libvorbis", "-q:a", "3", new + ".ogg"], check=True)
            os.remove(path)
with zipfile.ZipFile("assets.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for folder, _, files in os.walk("assets"):
        for f in sorted(files):
            path = os.path.join(folder, f)
            z.write(path, os.path.relpath(path, "assets").replace(os.sep, "/"))
shutil.rmtree("assets")
print("Xong assets.zip")
