"""Звуковые эффекты и фоновая музыка, синтезированные кодом (без авторских прав)."""
import glob
import os
import random
import subprocess

import numpy as np

RATE = 44100


def _env(n, attack, release):
    e = np.ones(n)
    a, r = int(attack * RATE), int(release * RATE)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r) ** 2
    return e


def boom(rnd):
    """Удар в начале: низкий «бум» с призвуком."""
    d = 1.4
    t = np.arange(int(RATE * d)) / RATE
    f = 70 * np.exp(-t * 2.2) + 38
    body = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 3.0)
    click = rnd.standard_normal(len(t)) * np.exp(-t * 60) * 0.5
    return (body + click) * 0.9


def whoosh(rnd):
    """«Вжух» при смене сцены: шум с нарастающей и спадающей громкостью."""
    d = 0.55
    n = int(RATE * d)
    noise = rnd.standard_normal(n)
    # сдвигаем «яркость» шума: сначала глухо, потом звонко
    lo = np.convolve(noise, np.ones(18) / 18, mode="same")
    mix = np.linspace(0, 1, n)
    x = lo * (1 - mix) + (noise - lo) * mix * 0.6
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return x * env * 0.35


def riser(rnd, d=2.2):
    """Нарастание перед клиффхэнгером."""
    n = int(RATE * d)
    t = np.arange(n) / RATE
    f = 180 + 520 * (t / d) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / RATE) * 0.25
    noise = rnd.standard_normal(n) * 0.15
    env = (t / d) ** 2
    return (tone + noise) * env * 0.6


def hit(rnd):
    """Короткий акцент (тревожная реплика)."""
    d = 0.6
    t = np.arange(int(RATE * d)) / RATE
    x = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 6) + rnd.standard_normal(len(t)) * np.exp(-t * 25) * 0.3
    return x * 0.6


NOTE = {"A2": 110.0, "C3": 130.81, "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.0,
        "A3": 220.0, "B3": 246.94, "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23,
        "G4": 392.0, "A4": 440.0, "G#3": 207.65, "G#4": 415.3}

PROGRESSIONS = [
    [("A2", "A3", "C4", "E4"), ("F3", "A3", "C4", "F4"), ("D3", "A3", "D4", "F4"), ("E3", "G#3", "B3", "E4")],
    [("A2", "A3", "C4", "E4"), ("G3", "B3", "D4", "G4"), ("F3", "A3", "C4", "F4"), ("E3", "G#3", "B3", "E4")],
    [("D3", "A3", "D4", "F4"), ("A2", "A3", "C4", "E4"), ("F3", "A3", "C4", "F4"), ("E3", "G#3", "B3", "E4")],
]


def synth_music(duration, rnd):
    """Тихая напряжённая подложка: аккорды-пэды, пульс и мерцающие ноты."""
    n = int(RATE * duration)
    out = np.zeros(n)
    prog = PROGRESSIONS[rnd.integers(len(PROGRESSIONS))]
    bar = 2.4
    t_bar = np.arange(int(RATE * bar)) / RATE
    i = 0
    pos = 0
    while pos < n:
        chord = prog[i % len(prog)]
        seg = np.zeros(len(t_bar))
        for k, name in enumerate(chord):
            f = NOTE[name]
            # мягкий пэд из пары расстроенных синусов
            seg += (np.sin(2 * np.pi * f * t_bar) + 0.6 * np.sin(2 * np.pi * f * 1.003 * t_bar)
                    + 0.25 * np.sin(2 * np.pi * f * 2 * t_bar)) * (0.5 if k == 0 else 0.28)
        seg *= _env(len(t_bar), 0.5, 0.7)
        # пульс («сердцебиение») на долях
        for beat in (0.0, 0.6, 1.2, 1.8):
            b0 = int(beat * RATE)
            bl = int(0.22 * RATE)
            tt = np.arange(bl) / RATE
            seg[b0:b0 + bl] += np.sin(2 * np.pi * 55 * tt) * np.exp(-tt * 18) * (0.9 if beat in (0.0, 1.2) else 0.5)
        # мерцающая нота сверху
        f = NOTE[chord[-1]] * 2
        tt = np.arange(int(0.5 * RATE)) / RATE
        s0 = int(rnd.uniform(0.3, 1.6) * RATE)
        pluck = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 7) * 0.25
        seg[s0:s0 + len(pluck)] += pluck[: len(seg) - s0]
        take = min(len(seg), n - pos)
        out[pos:pos + take] += seg[:take]
        pos += len(seg)
        i += 1
    out /= np.max(np.abs(out)) + 1e-9
    return out


def load_music(duration, rnd, root):
    """Своя музыка из assets/music/*.mp3, если есть, иначе синтезированная."""
    files = sorted(glob.glob(os.path.join(root, "assets", "music", "*.mp3")))
    if files:
        path = files[rnd.integers(len(files))]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-i", path, "-t", str(duration),
                              "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                             check=True, capture_output=True).stdout
        x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
        return x / (np.max(np.abs(x)) + 1e-9)
    return synth_music(duration, rnd)


def place(track, clip, at):
    s = int(at * RATE)
    if s >= len(track):
        return
    e = min(len(track), s + len(clip))
    track[s:e] += clip[: e - s]


def mix(voice, lines, duration, seed, root):
    """voice: int16 массив голоса. Возвращает итоговый int16 микс."""
    rnd = np.random.default_rng(seed)
    v = voice.astype(np.float32) / 32768
    n = len(v)
    # огибающая голоса для «приглушения» музыки, когда кто-то говорит
    win = int(0.25 * RATE)
    env = np.sqrt(np.convolve(v ** 2, np.ones(win) / win, mode="same"))
    env = np.clip(env / (env.max() + 1e-9) * 3, 0, 1)
    music = load_music(duration, rnd, root)[:n]
    if len(music) < n:
        music = np.pad(music, (0, n - len(music)))
    music *= 0.16 - 0.10 * env
    music *= _env(n, 0.05, 1.2)

    fx = np.zeros(n)
    place(fx, boom(rnd), 0.0)
    prev_scene = None
    for ln in lines:
        if prev_scene is not None and ln["scene"] != prev_scene:
            place(fx, whoosh(rnd), max(0, ln["start"] - 0.3))
        if ln.get("emotion") in ("scared", "angry", "surprised"):
            place(fx, hit(rnd) * 0.5, ln["start"])
        prev_scene = ln["scene"]
    if lines:
        last = lines[-1]
        place(fx, riser(rnd), max(0, last["end"] - 2.0))
        place(fx, boom(rnd) * 0.6, last["end"] + 0.1)
    out = v + music + fx * 0.5
    peak = np.max(np.abs(out))
    if peak > 0.98:
        out *= 0.98 / peak
    return (out * 32767).astype(np.int16)
