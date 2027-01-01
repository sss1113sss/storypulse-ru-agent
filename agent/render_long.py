"""Горизонтальный кадр 1920x1080 для длинных историй: сцена на весь экран, субтитры поверх.

Та же живая анимация, что в render2 (жесты, взгляды, планы камеры, значки эмоций, частицы),
но без вертикальной рамки Shorts. Пишет только картинку: звук длинной истории сводится
целиком в конце (одна музыка на всё видео), см. longstory.assemble.
"""
import math
import random
import subprocess

from PIL import Image, ImageDraw

import art
from render import FPS, YELLOW, font, positions, subtitle_chunks, subtitle_image
import winter_fx  # noqa: E402
from render2 import WINTER, FEET_Y, FLICKER, OUTDOOR, Particles, ease_out, gesture_pose, plan_lines
from tts import loudness

OW, OH = 1920, 1080
K = OW / art.SW                    # во сколько раз сцена больше, чем в Shorts
WHITE = (255, 255, 255)


def _centered(d, y, text, fnt, fill, stroke=6):
    d.text(((OW - fnt.getlength(text)) / 2, y), text, font=fnt, fill=fill, stroke_width=stroke,
           stroke_fill=(0, 0, 0))


def render_unit(series, part_idx, wav, lines, duration, out_path, chapter=None, final=False):
    """chapter = (номер, название) — показать карточку главы в начале куска; final — концовка."""
    part = series["parts"][part_idx]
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

    bgs, fx = {}, {}
    for si, sc in enumerate(scenes):
        bgs[si] = art.background(sc["location"], sc["night"])
        if WINTER and sc["location"] in OUTDOOR:                 # январь 2027: трава под снегом
            bgs[si] = winter_fx.winterize(bgs[si])
        if (series.get("snow") or WINTER) and sc["location"] in OUTDOOR:
            fx[si] = Particles(rnd, "snow")
        elif sc["night"] and sc["location"] in OUTDOOR:
            fx[si] = Particles(rnd, "rain")
        else:
            fx[si] = Particles(rnd, "dust")

    subs = [c for ln in lines for c in subtitle_chunks(ln)]
    if subs:
        subs[0] = (0.0,) + tuple(subs[0][1:])
    blink = {cid: (rnd.randint(70, 130), rnd.randint(0, 100)) for cid in by_id}
    mood = {}
    flicker_off = set()
    for f in range(n_frames):
        if rnd.random() < 0.012:
            flicker_off.update(range(f, f + rnd.randint(2, 5)))

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    badge_f, chap_f, cap_f = font(34), font(64), font(64)

    li = 0
    for f in range(n_frames):
        t = f / FPS
        si = next(i for i, (s, e) in enumerate(bounds) if t < e or i == len(bounds) - 1)
        sc = scenes[si]
        s0, _ = bounds[si]
        while li + 1 < len(lines) and t >= lines[li + 1]["start"]:
            li += 1
        ln = lines[li] if lines[li]["scene"] == si and t >= lines[li]["start"] - 0.05 else None
        speaking_line = ln if ln and t <= ln["end"] + 0.1 else None
        actor = ln["actor"] if ln else None
        if ln:
            mood[actor] = ln.get("emotion", "neutral")

        ids = sc["characters"]
        xs = {cid: positions(len(ids))[k] * art.SW for k, cid in enumerate(ids)}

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
            dx = 0
            if si > 0 and t - s0 < 0.5:
                side = -1 if xs[cid] < art.SW / 2 else 1
                dx = side * (1 - ease_out((t - s0) / 0.5)) * 650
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

        if ln and ln.get("mark") and actor in heads:
            age = t - ln["start"]
            if 0 <= age < 1.6:
                hx, hy, hr = heads[actor]
                m = art.emotion_mark(ln["mark"], 80)
                kk = min(1.0, age / 0.15) * (1 + 0.15 * math.sin(min(age, 0.3) / 0.3 * math.pi))
                if kk > 0.05:
                    mm = m.resize((max(1, int(m.width * kk)), max(1, int(m.height * kk))), Image.BILINEAR)
                    off = hr * 0.9
                    scene.paste(mm, (int(hx + off - mm.width / 2), int(hy - hr * 1.25 - mm.height / 2 - age * 10)), mm)

        # --- камера: тот же монтаж планов, что в Shorts, но кадр сразу 1920x1080
        shot = ln["shot"] if ln else "wide"
        if part_idx == 0 and si == 0 and t < (lines[0]["end"] if lines else 1.5):
            shot = "close"
        if chapter and t < 2.8:                      # пока видна карточка главы — общий план
            shot = "wide"
        z, fxp, fyp = 1.0, art.SW / 2, art.SH * 0.55
        if shot != "wide" and actor in heads:
            hx, hy, hr = heads[actor]
            if shot == "close":
                z, fxp, fyp = 1.6, hx, hy + hr * 0.9
            else:
                z, fxp, fyp = 1.3, hx, hy + hr * 2.2
        if ln:
            z += 0.05 * min(1.0, max(0.0, (t - ln["start"]) / 3.0))
        if part_idx == 0 and si == 0 and t < 0.6:
            z += 0.4 * (1 - ease_out(t / 0.6))
        shake = 0.0
        if part_idx == 0 and t < 0.45:
            shake = 14 * (1 - t / 0.45)
        elif ln and ln.get("emotion") in ("scared", "angry", "surprised") and 0 <= t - ln["start"] < 0.35:
            shake = 10 * (1 - (t - ln["start"]) / 0.35)
        cw, chh = art.SW / z, art.SH / z
        cx0 = min(max(fxp - cw / 2, 0), art.SW - cw)
        cy0 = min(max(fyp - chh / 2, 0), art.SH - chh)
        if shake:                                   # тряска — сдвиг окна камеры внутри сцены
            z2 = 1.03
            cw2, ch2 = cw / z2, chh / z2
            cx0 += (cw - cw2) / 2 + rnd.uniform(-shake, shake) / K
            cy0 += (chh - ch2) / 2 + rnd.uniform(-shake, shake) / K
            cx0 = min(max(cx0, 0), art.SW - cw2)
            cy0 = min(max(cy0, 0), art.SH - ch2)
            cw, chh = cw2, ch2
        frame = scene.resize((OW, OH), Image.BILINEAR, box=(cx0, cy0, cx0 + cw, cy0 + chh))
        d = ImageDraw.Draw(frame)

        # подпись места/времени сцены
        if sc["caption"] and t - s0 < 2.5:
            _centered(d, 40, sc["caption"], cap_f, YELLOW, 7)

        # карточка главы в начале
        if chapter and t < 2.8:
            a = min(1.0, t / 0.25, (2.8 - t) / 0.3)
            if a > 0.05:
                num, title = chapter
                lab = f"ГЛАВА {num}"
                tw = max(badge_f.getlength(lab), chap_f.getlength(title.upper())) + 90
                x0 = int(60 - (1 - a) * 80)
                box = Image.new("RGBA", (int(tw), 140), (20, 14, 44, int(215 * a)))
                frame.paste(box, (x0, 740), box)
                d.rectangle((x0, 740, x0 + 10, 880), fill=YELLOW)
                d.text((x0 + 40, 752), lab, font=badge_f, fill=YELLOW)
                d.text((x0 + 40, 792), title.upper(), font=chap_f, fill=WHITE, stroke_width=5,
                       stroke_fill=(0, 0, 0))

        # маленький знак канала
        d.rounded_rectangle((OW - 250, 30, OW - 36, 84), radius=26, fill=(38, 26, 70), outline=YELLOW, width=3)
        d.text((OW - 232, 38), "ЧТО ЕСЛИ", font=badge_f, fill=WHITE)
        d.text((OW - 232 + badge_f.getlength("ЧТО ЕСЛИ") + 4, 32), "?", font=font(40), fill=YELLOW)

        # субтитры внизу, поверх сцены
        sub = next((c for c in subs if c[0] <= t < c[1]), None)
        if sub:
            im = subtitle_image(sub[2])
            age = t - sub[0]
            k = 1.12 - 0.12 * age / 0.12 if age < 0.12 else 1.0
            im2 = im.resize((int(im.width * k), int(im.height * k)), Image.BILINEAR) if k != 1.0 else im
            y = OH - 60 - im.height - (im2.height - im.height) // 2
            frame.paste(im2, ((OW - im2.width) // 2, y), im2)

        if final and t > duration - 3.0:
            _centered(d, OH // 2 - 120, "КОНЕЦ", font(120), YELLOW, 9)
            _centered(d, OH // 2 + 20, "ПОДПИШИСЬ НА НОВЫЕ ИСТОРИИ", font(64, "ExtraBold"), WHITE, 6)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg упал")
    return out_path
