"""Tạo toàn bộ âm thanh của game bằng công thức (không dùng file của người khác):  python tools/make_sounds.py"""
import os
import wave

import numpy as np

R = 22050
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sounds")
rng = np.random.default_rng(4)


def t(d):
    return np.arange(int(R * d)) / R


def noise(d, smooth=1):
    n = rng.uniform(-1, 1, int(R * d) + smooth)
    return np.convolve(n, np.ones(smooth) / smooth, "valid")[:int(R * d)] * smooth ** 0.5


def sweep(d, a, b, shape=np.sin):
    f = np.linspace(a, b, int(R * d))
    return shape(2 * np.pi * np.cumsum(f) / R)


def saw(x):
    return 2 * ((x / (2 * np.pi)) % 1) - 1


def env(x, attack=0.004, decay=5.0):
    n = len(x)
    e = np.exp(-decay * np.arange(n) / n)
    a = max(1, int(R * attack))
    e[:a] *= np.linspace(0, 1, a)
    e[-64:] *= np.linspace(1, 0, 64)
    return x * e


def mix(*parts):
    n = max(int(R * s) + len(x) for s, x in parts)
    out = np.zeros(n)
    for s, x in parts:
        i = int(R * s)
        out[i:i + len(x)] += x
    return out


def loop(x, fade=0.08):
    """Trộn đầu và cuối để phát lặp không bị giật."""
    k = int(R * fade)
    w = np.linspace(0, 1, k)
    y = x[:-k].copy()
    y[:k] = x[:k] * w + x[-k:] * (1 - w)
    return y


def save(name, x, vol=0.8):
    x = np.asarray(x, float)
    x = x / (np.abs(x).max() or 1) * vol
    os.makedirs(OUT, exist_ok=True)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(R)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def clang(d=0.5, base=310, decay=7):
    return env(sum(np.sin(2 * np.pi * base * k * t(d)) / (i + 1) for i, k in enumerate((1, 1.51, 2.76, 4.07, 5.4))), decay=decay)


def bell(f, d=0.9, decay=5):
    x = t(d)
    return env(np.sin(2 * np.pi * f * x) + 0.45 * np.sin(2 * np.pi * f * 2.01 * x) + 0.2 * np.sin(2 * np.pi * f * 3.98 * x), decay=decay)


def music(bpm, prog, bars, drums=True):
    """Nhạc nền vui tươi: hợp âm rải, bè trầm, tiếng gõ nhẹ."""
    beat = 60 / bpm
    n = int(R * beat * 4 * bars)
    out = np.zeros(n + 2 * R)

    def put(at, x, v):
        i = int(R * at * beat)
        out[i:i + len(x)] += x[:len(out) - i] * v
    kick, hat = env(sweep(0.2, 120, 45), decay=7), env(noise(0.04), decay=7)
    clap = env(noise(0.12), decay=8)
    for bar in range(bars):
        root, kind = prog[bar % len(prog)]
        ch = [root * 2 ** (s / 12) for s in ((0, 4, 7, 12) if kind == "M" else (0, 3, 7, 12))]
        b = bar * 4
        for i, k in enumerate((0, 1, 2, 3, 2, 1, 2, 3)):
            put(b + i * 0.5, bell(ch[k] * 4, 0.5, 6), 0.13)
        for i in (0, 1.5, 2, 3.5):
            put(b + i, env(np.tanh(1.6 * np.sin(2 * np.pi * root * t(beat * 0.5))), decay=3), 0.42)
        pad = sum(np.sin(2 * np.pi * f * 2 * t(beat * 4)) for f in ch[:3])
        put(b, pad * np.sin(np.linspace(0, np.pi, len(pad))) ** 0.5, 0.05)
        if drums:
            for i in range(4):
                put(b + i, kick, 0.6 if i % 2 == 0 else 0.35)
                put(b + i + 0.5, hat, 0.12)
            for i in (1, 3):
                put(b + i, clap, 0.16)
        mel = ((3, 2, 3, None), (2, None, 1, 2), (3, 3, 2, 1), (0, None, 2, None))[bar % 4]
        for i, k in enumerate(mel):
            if k is not None:
                put(b + i, bell(ch[k] * 8, 0.8, 5), 0.10)
    y = out[:n]
    y[:2 * R] += out[n:n + 2 * R]
    return y


if __name__ == "__main__":
    C, G, A, F, D, E = 65.41, 49.0, 55.0, 43.65, 73.42, 82.41
    save("click", env(sweep(0.05, 700, 1000)), 0.3)
    save("clash", mix((0, env(sweep(0.16, 260, 90), decay=6)), (0, clang(0.22, 520, 10) * 0.35), (0, env(noise(0.05), decay=6) * 0.6)), 0.8)
    save("wall", env(sweep(0.08, 210, 130), decay=6), 0.35)
    save("shot", env(noise(0.12, 3) + sweep(0.12, 900, 300), decay=6), 0.4)
    save("boom", mix((0, env(noise(1.0, 9), decay=6)), (0, env(sweep(0.8, 120, 30), decay=5) * 1.3)), 0.95)
    save("bolt", mix((0, env(noise(0.35), decay=7)), (0, env(sweep(0.3, 1800, 200, saw), decay=6) * 0.5)), 0.7)
    save("laser", env(sweep(1.5, 620, 540, saw) * (0.7 + 0.3 * np.sin(2 * np.pi * 30 * t(1.5))), attack=0.05, decay=1.2), 0.35)
    save("ice", mix(*[(i * 0.05, bell(1400 + 330 * i, 0.5, 7)) for i in range(5)]), 0.5)
    save("heal", mix(*[(i * 0.07, bell(f, 0.4, 6)) for i, f in enumerate((660, 880, 1100))]), 0.4)
    save("shield", env(sweep(0.4, 300, 760) + 0.4 * sweep(0.4, 602, 1522), attack=0.03, decay=4), 0.45)
    save("magnet", env(sweep(1.1, 110, 82, saw) * (0.6 + 0.4 * np.sin(2 * np.pi * 14 * t(1.1))), attack=0.05, decay=2), 0.4)
    save("whoosh", env(noise(0.45, 6), attack=0.15, decay=3), 0.5)
    save("hole", env(sweep(1.6, 60, 38) + 0.3 * noise(1.6, 30), attack=0.2, decay=1.5), 0.6)
    save("die", mix((0, clang(0.6, 300, 6)), (0, env(noise(0.5, 4), decay=6)), (0, env(sweep(0.6, 300, 60), decay=5))), 0.9)
    save("beep", env(sweep(0.16, 620, 620), decay=3), 0.45)
    save("go", env(sweep(0.5, 930, 930) + 0.5 * sweep(0.5, 1395, 1395), decay=3), 0.5)
    save("pick", mix((0, bell(784, 0.4, 6)), (0.08, bell(1175, 0.5, 6))), 0.45)
    save("lock", mix((0, env(sweep(0.07, 300, 200), decay=5)), (0.06, clang(0.2, 700, 9) * 0.6)), 0.6)
    save("coin", mix((0, bell(1319, 0.3, 7)), (0.07, bell(1760, 0.6, 6))), 0.45)
    save("roll", mix(*[(i * 0.085 + rng.uniform(0, 0.02), env(sweep(0.05, rng.uniform(300, 700), 200), decay=6)) for i in range(14)]), 0.6)
    save("reveal", mix(*[(i * 0.09, bell(f, 0.9, 4)) for i, f in enumerate((523, 659, 784, 1047))]), 0.55)
    save("reveal2", mix(*[(i * 0.08, bell(f, 1.6, 3.5)) for i, f in enumerate((523, 659, 784, 1047, 1319, 1568, 2093))], (0, env(noise(1.2, 3), attack=0.5, decay=2) * 0.15)), 0.7)
    save("win", mix(*[(i * 0.13, bell(f, 1.0, 4)) for i, f in enumerate((523, 659, 784, 1047, 784, 1047, 1319))]), 0.6)
    save("lose", mix(*[(i * 0.22, env(sweep(0.5, f, f * 0.97), decay=3)) for i, f in enumerate((440, 370, 311, 262))]), 0.45)
    save("ouch", env(sweep(0.35, 420, 180, saw), decay=4), 0.4)
    save("music_lobby", music(100, [(C, "M"), (A, "m"), (F, "M"), (G, "M")], 8), 0.5)
    save("music_fight", music(136, [(A, "m"), (F, "M"), (C, "M"), (G, "M")], 8), 0.55)
    print(len(os.listdir(OUT)), "file âm thanh")
