"""Сборка вертикального видео 1080x1920 в стиле «анимированная история»."""
import glob
import math
import os
import random
import re
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import art
from tts import loudness

W, H, FPS = 1080, 1920, 30
BOX_Y = 560                     # верх сцены 16:9
YELLOW = (240, 201, 58)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "Montserrat.ttf")
FEET_Y = 594                    # где стоят ноги персонажей внутри сцены


_fonts = {}


def font(size, weight="Black"):
    key = (size, weight)
    if key not in _fonts:
        f = ImageFont.truetype(FONT_PATH, size)
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        _fonts[key] = f
    return _fonts[key]


def wrap(text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if fnt.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def draw_centered(d, y, text, fnt, fill, stroke=6):
    x = (W - fnt.getlength(text)) / 2
    d.text((x, y), text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))


# --------------------------------------------------------------------------- субтитры

def subtitle_chunks(line):
    """Режет реплику на кусочки по 1–3 слова с временем пропорционально длине."""
    words = line["text"].split()
    chunks, cur = [], []
    for w_ in words:
        cur.append(w_)
        plain = " ".join(cur).replace("*", "")
        if len(cur) >= 3 or len(plain) >= 18 or re.search(r"[.!?…,:]$", w_):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    total = sum(len(" ".join(c).replace("*", "")) + 3 for c in chunks)
    t, dur = line["start"], line["end"] - line["start"]
    out = []
    for c in chunks:
        d = dur * (len(" ".join(c).replace("*", "")) + 3) / total
        out.append((t, t + d, c))
        t += d
    return out


_sub_cache = {}


def subtitle_image(words):
    key = tuple(words)
    if key in _sub_cache:
        return _sub_cache[key]
    fnt = font(82)
    # отмечаем слова между *звёздочками*
    toks, hl = [], False
    for w_ in words:
        start = w_.startswith("*")
        end = w_.rstrip(".,!?…:;»\"").endswith("*")
        if start:
            hl = True
        toks.append((w_.replace("*", ""), hl))
        if end:
            hl = False
    space = fnt.getlength(" ")
    rows, row, rw = [], [], 0
    for t, h in toks:
        tw = fnt.getlength(t)
        if row and rw + space + tw > W - 90:
            rows.append(row)
            row, rw = [], 0
        row.append((t, h, tw))
        rw += (space if len(row) > 1 else 0) + tw
    rows.append(row)
    lh = 100
    img = Image.new("RGBA", (W, lh * len(rows) + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for ri, r in enumerate(rows):
        total = sum(x[2] for x in r) + space * (len(r) - 1)
        x = (W - total) / 2
        for t, h, tw in r:
            d.text((x, 8 + ri * lh), t, font=fnt, fill=YELLOW if h else (255, 255, 255),
                   stroke_width=7, stroke_fill=(0, 0, 0))
            x += tw + space
    _sub_cache[key] = img
    return img


# --------------------------------------------------------------------------- кадры

def make_base(bg, part_no, parts_total, title, brand=False, label=None):
    """Фон всего кадра: размытая сцена, заголовок, жёлтые линии."""
    small = bg.resize((bg.width // 4, bg.height // 4))
    scale = H / small.height
    big = small.resize((int(small.width * scale), H))
    x0 = (big.width - W) // 2
    back = big.crop((x0, 0, x0 + W, H)).filter(ImageFilter.GaussianBlur(14))
    back = Image.eval(back, lambda v: int(v * 0.33))
    d = ImageDraw.Draw(back)
    label = label or ("ФИНАЛ" if part_no == parts_total else f"ЧАСТЬ {part_no}/{parts_total}")
    tf = font(76)
    tlines = wrap(title.upper(), tf, W - 100)[:2]
    y = BOX_Y - 40 - 92 * len(tlines) - 80
    draw_centered(d, y, label, font(62), YELLOW, 5)
    y += 80
    for ln in tlines:
        draw_centered(d, y, ln, tf, (255, 255, 255), 6)
        y += 92
    for yy in (BOX_Y - 6, BOX_Y + art.SH):
        d.rectangle((0, yy, W, yy + 5), fill=YELLOW)
    if not brand:
        return back
    # навык 5: фирменный знак канала — узнаваемый стиль во всех роликах
    bf = font(40)
    label_b = "ЧТО ЕСЛИ"
    bw = bf.getlength(label_b) + 50
    bx, by = (W - bw) / 2, y_brand(len(tlines))
    d.rounded_rectangle((bx - 18, by - 10, bx + bw + 18, by + 54), radius=30, fill=(38, 26, 70), outline=YELLOW, width=3)
    d.text((bx, by), label_b, font=bf, fill=(255, 255, 255))
    d.text((bx + bf.getlength(label_b) + 8, by - 4), "?", font=font(48), fill=YELLOW)
    return back


def y_brand(n_title_lines):
    """Знак ставим над блоком «ЧАСТЬ … / название»."""
    return BOX_Y - 40 - 92 * n_title_lines - 80 - 95


def positions(n):
    return {1: [0.5], 2: [0.3, 0.7], 3: [0.2, 0.5, 0.8], 4: [0.14, 0.38, 0.62, 0.86]}[n]


def render_part(series, part_idx, wav, mix_wav, lines, duration, out_path):
    part = series["parts"][part_idx]
    n_parts = len(series["parts"])
    by_id = {c["id"]: c for c in series["characters"]}
    hero = series["hero"]
    level = loudness(wav, FPS)
    n_frames = int(duration * FPS)

    scenes = part["scenes"]
    scene_start = {}
    for ln in lines:
        scene_start.setdefault(ln["scene"], ln["start"])
    scene_bounds = []
    for si in range(len(scenes)):
        s = 0.0 if si == 0 else scene_start.get(si, duration)
        e = scene_start.get(si + 1, duration) if si + 1 < len(scenes) else duration
        scene_bounds.append((s, e))

    bases, bgs = {}, {}
    for si, sc in enumerate(scenes):
        bgs[si] = art.background(sc["location"], sc["night"])
        bases[si] = make_base(bgs[si], part_idx + 1, n_parts, part["title"])

    subs = [c for ln in lines for c in subtitle_chunks(ln)]
    rnd = random.Random(part_idx)
    blink_phase = {cid: (rnd.randint(70, 130), rnd.randint(0, 100)) for cid in by_id}
    mood = {}

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", mix_wav]
    cmd += ["-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    li = 0
    for f in range(n_frames):
        t = f / FPS
        si = next(i for i, (s, e) in enumerate(scene_bounds) if t < e or i == len(scene_bounds) - 1)
        sc = scenes[si]
        s0, s1 = scene_bounds[si]
        while li + 1 < len(lines) and t >= lines[li + 1]["start"]:
            li += 1
        cur = lines[li] if lines[li]["start"] <= t <= lines[li]["end"] + 0.15 else None
        talking = None
        if cur and cur["scene"] == si:
            talking = hero if cur["speaker"] == "narrator" else cur["speaker"]
            mood[talking] = cur.get("emotion", "neutral")

        # --- сцена
        scene = bgs[si].copy()
        ids = sc["characters"]
        for k, cid in enumerate(ids):
            ch = by_id[cid]
            per, ph = blink_phase[cid]
            blink = (f + ph) % per < 4
            speaking = (cid == talking and cur and cur["speaker"] != "narrator")
            amp = level[min(f, len(level) - 1)] if speaking else 0
            mouth = speaking and amp > 0.18 and (f // 2) % 3 != 2
            spr = art.character_sprite(ch, mood.get(cid, "neutral"), mouth, blink)
            bob = -abs(math.sin(t * 2 * math.pi * 1.6)) * 7 if speaking else math.sin(t * 2 + k) * 1.5
            x = int(positions(len(ids))[k] * art.SW - spr.width / 2)
            y = int(FEET_Y - spr.height + bob)
            scene.paste(spr, (x, y), spr)
        # --- камера: резкий наезд в начале, медленный наезд по сцене, «удар» на эмоциях
        prog = (t - s0) / max(0.1, s1 - s0)
        z = 1.0 + 0.06 * prog
        fx, fy = art.SW / 2, art.SH * 0.6
        if si == 0 and t < 1.2:
            z += 0.5 * math.exp(-t * 3.0)             # стартуем крупным планом и отъезжаем
            if ids:
                hx = positions(len(ids))[ids.index(hero)] if hero in ids else 0.5
                fx = art.SW * (0.5 + (hx - 0.5) * math.exp(-t * 2))
                fy = art.SH * (0.36 + 0.24 * (1 - math.exp(-t * 2)))
        emo = cur.get("emotion") if cur else None
        if cur and emo in ("scared", "surprised", "angry"):
            age = t - cur["start"]
            z += 0.07 * min(1, age / 0.15)
        cw, ch_ = art.SW / z, art.SH / z
        cx0 = min(max(fx - cw / 2, 0), art.SW - cw)
        cy0 = min(max(fy - ch_ * 0.6, 0), art.SH - ch_)
        scene = scene.resize((art.SW, art.SH), Image.BILINEAR, box=(cx0, cy0, cx0 + cw, cy0 + ch_))
        if t - s0 < 0.18 and si > 0:
            scene = Image.blend(Image.new("RGB", scene.size), scene, (t - s0) / 0.18)
        if t < 0.1:                                     # вспышка в первом кадре
            scene = Image.blend(Image.new("RGB", scene.size, (255, 255, 255)), scene, t / 0.1)
        # тряска: в начале и на страшных/злых репликах
        shake = 0.0
        if t < 0.45:
            shake = 14 * (1 - t / 0.45)
        elif cur and emo in ("scared", "angry", "surprised") and t - cur["start"] < 0.35:
            shake = 9 * (1 - (t - cur["start"]) / 0.35)
        sx = int(rnd.uniform(-shake, shake)) if shake else 0
        sy = int(rnd.uniform(-shake, shake)) if shake else 0

        frame = bases[si].copy()
        frame.paste(scene, (sx, BOX_Y + sy))
        d = ImageDraw.Draw(frame)
        if sc["caption"]:
            draw_centered(d, BOX_Y + 28, sc["caption"], font(56), YELLOW, 6)

        sub = next((c for c in subs if c[0] <= t < c[1]), None)
        if sub:
            im = subtitle_image(sub[2])
            age = t - sub[0]
            if age < 0.12:                              # субтитр «выпрыгивает»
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
