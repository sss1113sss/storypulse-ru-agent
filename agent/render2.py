"""Версия 2: живой мультик.

* жесты по эмоции реплики (машет, показывает, хватается за голову, поднимает руки…);
* слушатели смотрят на говорящего, герои «вбегают» в кадр в начале сцены;
* монтаж: общий план / средний / крупный план говорящего, жёсткие склейки;
* значки эмоций над головой (!, ?, пот, злость, слеза, искры);
* атмосфера: пылинки, дождь ночью на улице, мигающая лампа.
"""
import math
import random
import subprocess

from PIL import Image, ImageDraw

import art
from render import (BOX_Y, FPS, H, W, YELLOW, draw_centered, font, make_base, positions,
                    subtitle_chunks, subtitle_image)
from tts import loudness

FEET_Y = 596
OUTDOOR = {"street", "park"}
import winter_fx  # noqa: E402
WINTER = winter_fx.active()          # январь 2027: снег на улице во всех сериях (season.json)
FLICKER = {"garage", "basement"}

GESTURES = {
    "angry": ["point", "fists"],
    "scared": ["hands_up", "cover"],
    "surprised": ["head", "hands_up"],
    "happy": ["wave", "shrug"],
    "sad": ["cover", "down"],
    "neutral": ["point", "shrug", "chin", "down"],
}
MARKS = {"surprised": "!", "scared": "sweat", "angry": "anger", "happy": "sparkle", "sad": "tear"}


def ease_out(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def plan_lines(part, lines, hero, rnd):
    """Для каждой реплики выбирает план камеры, жест и значок."""
    scene_count = {}
    for i, ln in enumerate(lines):
        sc = part["scenes"][ln["scene"]]
        ids = sc["characters"]
        actor = hero if ln["speaker"] == "narrator" else ln["speaker"]
        if actor not in ids:
            actor = ids[0]
        k = scene_count.get(ln["scene"], 0)
        scene_count[ln["scene"]] = k + 1
        emo = ln.get("emotion", "neutral")
        if i == 0:
            shot = "close"
        elif k == 0:
            shot = "wide"
        elif emo in ("scared", "surprised", "angry"):
            shot = "close"
        elif len(ids) >= 2:
            shot = ["medium", "close", "wide", "close"][k % 4]
        else:
            shot = ["medium", "close"][k % 2]
        g = rnd.choice(GESTURES.get(emo, GESTURES["neutral"]))
        mark = MARKS.get(emo)
        if ln["text"].rstrip("*»\" ").endswith("?") and emo in ("neutral", "surprised"):
            mark = "?"
        if emo == "surprised" and rnd.random() < 0.3:
            mark = "!!"
        if emo == "neutral" and rnd.random() < 0.6:
            mark = None
        ln["actor"], ln["shot"], ln["gesture"], ln["mark"] = actor, shot, g, mark


def gesture_pose(g, actor_x, others_x, f):
    if g == "wave":
        return "wave1" if (f // 6) % 2 == 0 else "wave2"
    if g == "point":
        if not others_x:
            return "point_r"
        nearest = min(others_x, key=lambda x: abs(x - actor_x))
        return "point_r" if nearest > actor_x else "point_l"
    return g


class Particles:
    def __init__(self, rnd, kind):
        self.kind = kind
        self.p = []
        n = 70 if kind == "rain" else 60 if kind == "snow" else 26
        for _ in range(n):
            self.p.append([rnd.uniform(0, art.SW), rnd.uniform(0, art.SH), rnd.uniform(0.5, 1.5)])

    def draw(self, img, f):
        d = ImageDraw.Draw(img)
        for x, y, s in self.p:
            if self.kind == "rain":
                yy = (y + f * 26 * s) % (art.SH + 40) - 40
                xx = (x - f * 4 * s) % art.SW
                d.line((xx, yy, xx - 6, yy + 26 * s), fill=(170, 190, 230), width=2)
            elif self.kind == "snow":
                yy = (y + f * 3 * s) % (art.SH + 20) - 10
                xx = x + math.sin(f / 25 + y) * 10
                r = 2 + 2 * s
                d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(250, 252, 255))
            else:
                yy = (y - f * 0.35 * s) % art.SH
                xx = x + math.sin(f / 40 + y) * 12
                r = 2 + s
                d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(255, 240, 200))


def render_part(series, part_idx, wav, mix_wav, lines, duration, out_path):
    part = series["parts"][part_idx]
    n_parts = len(series["parts"])
    by_id = {c["id"]: c for c in series["characters"]}
    hero = series["hero"]
    level = loudness(wav, FPS)
    n_frames = int(duration * FPS)
    rnd = random.Random(part_idx * 7 + 3)
    plan_lines(part, lines, hero, rnd)

    scenes = part["scenes"]
    scene_start = {}
    for ln in lines:
        scene_start.setdefault(ln["scene"], ln["start"])
    bounds = []
    for si in range(len(scenes)):
        s = 0.0 if si == 0 else scene_start.get(si, duration)
        e = scene_start.get(si + 1, duration) if si + 1 < len(scenes) else duration
        bounds.append((s, e))

    bgs, bases, fx = {}, {}, {}
    for si, sc in enumerate(scenes):
        bgs[si] = art.background(sc["location"], sc["night"])
        if WINTER and sc["location"] in OUTDOOR:                 # январь 2027: трава под снегом
            bgs[si] = winter_fx.winterize(bgs[si])
        bases[si] = make_base(bgs[si], part_idx + 1, n_parts, part["title"], brand=True,
                              label=series.get("badge"))
        if (series.get("snow") or WINTER) and sc["location"] in OUTDOOR:
            fx[si] = Particles(rnd, "snow")                    # зимний спецвыпуск: снег вместо дождя
        elif sc["night"] and sc["location"] in OUTDOOR:
            fx[si] = Particles(rnd, "rain")
        else:
            fx[si] = Particles(rnd, "dust")

    subs = [c for ln in lines for c in subtitle_chunks(ln)]
    if subs:                      # крючок на экране уже с первого кадра (лента Shorts решает за 1–2 секунды)
        subs[0] = (0.0,) + tuple(subs[0][1:])
    blink = {cid: (rnd.randint(70, 130), rnd.randint(0, 100)) for cid in by_id}
    mood = {}
    flicker_off = set()
    for f in range(n_frames):
        if rnd.random() < 0.012:
            flicker_off.update(range(f, f + rnd.randint(2, 5)))

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", mix_wav,
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    li = 0
    for f in range(n_frames):
        t = f / FPS
        si = next(i for i, (s, e) in enumerate(bounds) if t < e or i == len(bounds) - 1)
        sc = scenes[si]
        s0, s1 = bounds[si]
        while li + 1 < len(lines) and t >= lines[li + 1]["start"]:
            li += 1
        ln = lines[li] if lines[li]["scene"] == si and t >= lines[li]["start"] - 0.05 else None
        speaking_line = ln if ln and t <= ln["end"] + 0.1 else None
        actor = ln["actor"] if ln else None
        if ln:
            mood[actor] = ln.get("emotion", "neutral")

        ids = sc["characters"]
        xs = {cid: positions(len(ids))[k] * art.SW for k, cid in enumerate(ids)}

        # --- сцена с персонажами
        scene = bgs[si].copy()
        if sc["location"] in FLICKER and f in flicker_off:
            scene = Image.blend(scene, Image.new("RGB", scene.size), 0.35)
        fx[si].draw(scene, f)
        heads = {}
        for k, cid in enumerate(ids):
            ch = by_id[cid]
            per, ph = blink[cid]
            is_actor = cid == actor and ln is not None
            talking = is_actor and speaking_line and ln["speaker"] != "narrator"
            amp = level[min(f, len(level) - 1)] if talking else 0
            mouth = bool(talking and amp > 0.18 and (f // 2) % 3 != 2)
            others = [xs[o] for o in ids if o != cid]
            if is_actor:
                pose = gesture_pose(ln["gesture"], xs[cid], others, f)
                gaze = 0
                if others:
                    nearest = min(others, key=lambda x: abs(x - xs[cid]))
                    gaze = 1 if nearest > xs[cid] else -1
            else:
                pose = "down"
                gaze = (1 if xs[actor] > xs[cid] else -1) if actor in xs and actor != cid else 0
            emo = mood.get(cid, "neutral")
            spr = art.character_sprite(ch, emo, mouth, (f + ph) % per < 4, pose=pose, gaze=gaze, v2=True)
            # вход в кадр
            dx = 0
            if si > 0 and t - s0 < 0.5:
                side = -1 if xs[cid] < art.SW / 2 else 1
                dx = side * (1 - ease_out((t - s0) / 0.5)) * 650
            # подпрыгивание при жесте и при речи
            bob = math.sin(t * 2 + k) * 1.5
            if is_actor and ln:
                age = t - ln["start"]
                if 0 <= age < 0.25:
                    bob -= math.sin(age / 0.25 * math.pi) * 16
                if talking:
                    bob -= abs(math.sin(t * 2 * math.pi * 1.7)) * 6
            x = int(xs[cid] - spr.width / 2 + dx)
            y = int(FEET_Y - spr.height + bob)
            scene.paste(spr, (x, y), spr)
            hx, hy, hr = spr.info["head"]
            heads[cid] = (x + hx, y + hy, hr)

        # значок эмоции над головой говорящего
        if ln and ln.get("mark") and actor in heads:
            age = t - ln["start"]
            if 0 <= age < 1.6:
                hx, hy, hr = heads[actor]
                m = art.emotion_mark(ln["mark"], 80)
                k = min(1.0, age / 0.15) * (1 + 0.15 * math.sin(min(age, 0.3) / 0.3 * math.pi))
                if k > 0.05:
                    mm = m.resize((max(1, int(m.width * k)), max(1, int(m.height * k))), Image.BILINEAR)
                    off = hr * 0.9
                    mx = int(hx + off - mm.width / 2)
                    my = int(hy - hr * 1.25 - mm.height / 2 - age * 10)
                    scene.paste(mm, (mx, my), mm)

        # --- камера
        shot = ln["shot"] if ln else "wide"
        if si == 0 and t < (lines[0]["end"] if lines else 1.5):
            shot = "close"
        z, fxp, fyp = 1.0, art.SW / 2, art.SH * 0.55
        if shot != "wide" and actor in heads:
            hx, hy, hr = heads[actor]
            if shot == "close":
                z, fxp, fyp = 1.75, hx, hy + hr * 0.75
            else:
                z, fxp, fyp = 1.35, hx, hy + hr * 2.2
        if ln:
            z += 0.05 * min(1.0, max(0.0, (t - ln["start"]) / 3.0))      # медленный наезд
        if si == 0 and t < 0.6:
            z += 0.4 * (1 - ease_out(t / 0.6))                          # удар-наезд в начале
        cw, chh = art.SW / z, art.SH / z
        cx0 = min(max(fxp - cw / 2, 0), art.SW - cw)
        cy0 = min(max(fyp - chh / 2, 0), art.SH - chh)
        view = scene.resize((art.SW, art.SH), Image.BILINEAR, box=(cx0, cy0, cx0 + cw, cy0 + chh))

        shake = 0.0
        if t < 0.45:
            shake = 14 * (1 - t / 0.45)
        elif ln and ln.get("emotion") in ("scared", "angry", "surprised") and 0 <= t - ln["start"] < 0.35:
            shake = 10 * (1 - (t - ln["start"]) / 0.35)
        sx = int(rnd.uniform(-shake, shake)) if shake else 0
        sy = int(rnd.uniform(-shake, shake)) if shake else 0

        frame = bases[si].copy()
        frame.paste(view, (sx, BOX_Y + sy))
        d = ImageDraw.Draw(frame)
        if sc["caption"] and t - s0 < 2.5:
            draw_centered(d, BOX_Y + 28, sc["caption"], font(56), YELLOW, 6)

        sub = next((c for c in subs if c[0] <= t < c[1]), None)
        if sub:
            im = subtitle_image(sub[2])
            age = t - sub[0]
            if age < 0.12:
                k = 1.18 - 0.18 * age / 0.12
                big = im.resize((int(im.width * k), int(im.height * k)), Image.BILINEAR)
                frame.paste(big, ((W - big.width) // 2, BOX_Y + art.SH + 70 - (big.height - im.height) // 2), big)
            else:
                frame.paste(im, (0, BOX_Y + art.SH + 70), im)

        if t > duration - 1.2:
            final = part_idx + 1 == n_parts
            draw_centered(d, BOX_Y + art.SH + 60, "КОНЕЦ" if final else "ПРОДОЛЖЕНИЕ СЛЕДУЕТ...",
                          font(70), YELLOW, 7)
            draw_centered(d, BOX_Y + art.SH + 160,
                          "ПОДПИШИСЬ НА НОВЫЕ ИСТОРИИ" if final else "ПОДПИШИСЬ, ЧТОБЫ НЕ ПРОПУСТИТЬ",
                          font(44, "ExtraBold"), (255, 255, 255), 5)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg упал")
    return out_path
