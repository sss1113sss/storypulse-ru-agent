"""Обложка 1280x720 для длинного видео (полного сериала).

Рисуется кодом из тех же героев и локаций, что и сам мультик, поэтому бесплатно и в стиле канала:
  * крупный главный герой с яркой эмоцией справа, соперник злится за его спиной;
  * лучи контрастного цвета за головой героя, затемнённая локация сериала;
  * 1–3 слова огромным шрифтом слева (одно слово жёлтое), маленький знак «ЧТО ЕСЛИ?».

  python agent/thumb.py cast.json "ТЕКСТ ОБЛОЖКИ" out.jpg     # проверка руками
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import art  # noqa: E402
from render import YELLOW, font  # noqa: E402

TW, TH = 1280, 720
RED = (226, 40, 46)
WHITE = (255, 255, 255)
HERO_EMO = ("surprised", "head")         # эмоция и поза героя
RIVAL_EMO = ("angry", "point_l")


# --------------------------------------------------------------------------- данные о сериале

def cast_from_series(s):
    """Что нужно сохранить о сериале, чтобы потом нарисовать обложку."""
    hero = s["hero"]
    counts, locs = {}, {}
    for p in s["parts"]:
        for sc in p["scenes"]:
            key = (sc["location"], bool(sc.get("night")))
            locs[key] = locs.get(key, 0) + 1
            for cid in sc["characters"]:
                if cid != hero:
                    counts[cid] = counts.get(cid, 0) + 1
            for ln in sc.get("lines", []):         # соперник — тот, кто чаще всех злится
                if ln.get("speaker") in counts and ln.get("emotion") == "angry":
                    counts[ln["speaker"]] += 3
    rival = max(counts, key=counts.get) if counts else None
    (loc, night), _ = max(locs.items(), key=lambda kv: kv[1]) if locs else (("home_room", False), 0)
    return {"characters": s["characters"], "hero": hero, "rival": rival, "location": loc, "night": night}


def fallback_text(title):
    """Без Gemini: 2–3 ключевых слова из названия сериала."""
    t = title.replace("?", " ").replace("!", " ").replace("«", " ").replace("»", " ")
    words = [w for w in t.split() if w.isalpha() or "-" in w]
    low = [w.lower() for w in words]
    if low[:2] == ["что", "если"]:
        words = words[2:]
    stop = {"твой", "твоя", "твоё", "твое", "твои", "твоим", "твою", "тебя", "тебе", "ты", "за", "в", "на",
            "из", "и", "с", "у", "к", "по", "от", "тайно", "станет", "стал", "был", "была", "это"}
    key = [w for w in words if w.lower() not in stop] or words
    return " ".join(key[:3]).upper()


# --------------------------------------------------------------------------- рисование

def _cover(img, w, h):
    k = max(w / img.width, h / img.height)
    big = img.resize((math.ceil(img.width * k), math.ceil(img.height * k)), Image.LANCZOS)
    x0, y0 = (big.width - w) // 2, (big.height - h) // 2
    return big.crop((x0, y0, x0 + w, y0 + h))


def _rays(size, center, col, n=18, alpha=150):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center
    R = max(size) * 1.5
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n * 0.9
        d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)),
                   (cx + R * math.cos(a1), cy + R * math.sin(a1))], fill=col + (alpha,))
    # мягкое пятно света в центре
    glow = Image.new("L", size, 0)
    ImageDraw.Draw(glow).ellipse((cx - 330, cy - 330, cx + 330, cy + 330), fill=170)
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    layer = Image.alpha_composite(layer, Image.merge("RGBA", [Image.new("L", size, 255)] * 3 + [glow]))
    return layer


def _sprite(spec, emo, pose, gaze, head_r_px):
    """Персонаж такого размера, чтобы радиус головы был head_r_px."""
    probe = art.character_sprite(spec, emo, True, False, pose=pose, gaze=gaze, v2=True)
    r = probe.info["head"][2]
    spr = art.character_sprite(spec, emo, True, False, pose=pose, gaze=gaze, v2=True, scale=head_r_px / r)
    return spr, spr.info["head"]


def _outline(spr, px, col=(255, 255, 255, 255)):
    """Белая обводка вокруг силуэта — герой «отклеивается» от фона."""
    a = spr.split()[-1].filter(ImageFilter.MaxFilter(px * 2 + 1))
    out = Image.new("RGBA", spr.size, col)
    out.putalpha(a)
    out.alpha_composite(spr)
    return out


def _join(words):
    return "".join(w + ("" if w.endswith("-") else " ") for w in words).strip()


def _tokens(text):
    """Слова; длинное слово через дефис можно перенести («ДЕД-» / «МИЛЛИАРДЕР»)."""
    out = []
    for w in text.upper().replace("«", "").replace("»", "").split()[:3]:
        if "-" in w.strip("-") and len(w) > 9:
            a, b = w.split("-", 1)
            out += [a + "-", b]
        else:
            out.append(w)
    return out


def _fit_text(words, max_w, max_h):
    """Подбирает размер шрифта и разбивку на строки (до 3), чтобы текст был как можно крупнее."""
    best = None
    n = len(words)
    splits = [[words]]
    if n >= 2:
        splits += [[words[:k], words[k:]] for k in range(1, n)]
    if n >= 3:
        splits += [[words[:i], words[i:j], words[j:]] for i in range(1, n - 1) for j in range(i + 1, n)]
    for lines in splits:
        texts = [_join(l) for l in lines]
        for size in range(230, 60, -6):
            f = font(size)
            lh = size * 1.0
            if max(f.getlength(t) for t in texts) <= max_w and lh * len(texts) <= max_h:
                if not best or size > best[0]:
                    best = (size, lines)
                break
    return best or (60, [words])


def make_thumbnail(cast, text, out_path):
    by_id = {c["id"]: c for c in cast["characters"]}
    hero = by_id.get(cast["hero"]) or cast["characters"][0]
    rival = by_id.get(cast.get("rival")) if cast.get("rival") else None

    # 1. фон: локация сериала, темнее и чуть размытая, лучи за героем
    bg = art.background(cast.get("location", "home_room"), bool(cast.get("night")))
    base = _cover(bg, TW, TH).filter(ImageFilter.GaussianBlur(3))
    base = ImageEnhance.Brightness(base).enhance(0.55).convert("RGBA")
    head_c = (930, 300)
    base = Image.alpha_composite(base, _rays((TW, TH), head_c, YELLOW, alpha=70))
    vign = Image.new("L", (TW, TH), 0)
    ImageDraw.Draw(vign).rectangle((0, 0, 640, TH), fill=150)
    vign = vign.filter(ImageFilter.GaussianBlur(160))
    base = Image.composite(Image.new("RGBA", (TW, TH), (10, 8, 20, 255)), base, vign)

    # 2. соперник — за спиной героя, злой, чуть темнее
    if rival:
        rc = (1185, 175)
        spr, (hx, hy, hr) = _sprite(rival, *RIVAL_EMO, gaze=-1, head_r_px=95)
        spr = ImageEnhance.Brightness(spr).enhance(0.75)
        spr = _outline(spr, 5, (20, 20, 20, 255))
        base.alpha_composite(spr, (int(rc[0] - hx), int(rc[1] - hy)))
        mark = art.emotion_mark("anger", 80)
        base.alpha_composite(mark, (int(rc[0] - hr * 1.6), int(rc[1] - hr * 1.7)))

    # 3. главный герой — крупно, голова в правой трети, тело уходит за нижний край
    spr, (hx, hy, hr) = _sprite(hero, *HERO_EMO, gaze=0, head_r_px=175)
    spr = _outline(spr, 8)
    x, y = int(head_c[0] - hx), int(head_c[1] - hy)
    base.alpha_composite(spr, (x, y))
    mark = art.emotion_mark("!", 150)
    base.alpha_composite(mark, (int(head_c[0] - hr * 1.75), int(head_c[1] - hr * 1.9)))

    # 4. текст: до 3 слов, огромный, белый с чёрной обводкой, последнее слово жёлтое
    words = _tokens(text) or ["ЧТО", "ЕСЛИ?"]
    size, lines = _fit_text(words, 640, 470)
    f = font(size)
    lh = int(size * 1.0)
    total = lh * len(lines)
    y = int(150 + (500 - total) / 2)
    d = ImageDraw.Draw(base)
    sh = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    for k, ln in enumerate(lines):
        t = _join(ln)
        ds.text((52 + 8, y + k * lh + 10), t, font=f, fill=(0, 0, 0, 200),
                stroke_width=max(6, size // 14), stroke_fill=(0, 0, 0, 200))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    for k, ln in enumerate(lines):
        xx = 52
        for wi, w in enumerate(ln):
            last = (k == len(lines) - 1 and wi == len(ln) - 1)
            col = YELLOW if last else WHITE
            d.text((xx, y + k * lh), w, font=f, fill=col, stroke_width=max(6, size // 14), stroke_fill=(0, 0, 0))
            xx += f.getlength(w if w.endswith("-") else w + " ")

    # 5. знак канала
    bf = font(40)
    label = "ЧТО ЕСЛИ"
    bw = bf.getlength(label) + 38
    d.rounded_rectangle((36, 34, 36 + bw + 36, 100), radius=32, fill=(38, 26, 70), outline=YELLOW, width=4)
    d.text((56, 42), label, font=bf, fill=WHITE)
    d.text((56 + bf.getlength(label) + 6, 36), "?", font=font(48), fill=YELLOW)

    base.convert("RGB").save(out_path, "JPEG", quality=90, optimize=True)
    return out_path


# --------------------------------------------------------------------------- обложка длинной истории

CYAN = (40, 225, 255)        # цвет «силы» маскота: своё свечение канала


def _glow(spr, col, grow=16, blur=22, alpha=230):
    """Цветное свечение вокруг силуэта — видно, что у героя есть сила."""
    a = spr.split()[-1].filter(ImageFilter.MaxFilter(grow * 2 + 1)).filter(ImageFilter.GaussianBlur(blur))
    a = a.point(lambda v: min(255, int(v * alpha / 255 * 1.4)))
    layer = Image.new("RGBA", spr.size, col + (255,))
    layer.putalpha(a)
    return layer


def _sparkles(base, center, rad, col, n=9, seed=3):
    import random as _r
    rnd = _r.Random(seed)
    d = ImageDraw.Draw(base)
    cx, cy = center
    for _ in range(n):
        a = rnd.uniform(0, 2 * math.pi)
        r = rnd.uniform(rad * 0.9, rad * 1.5)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        s = rnd.uniform(8, 18)
        d.polygon([(x, y - s), (x + s * 0.3, y - s * 0.3), (x + s, y), (x + s * 0.3, y + s * 0.3),
                   (x, y + s), (x - s * 0.3, y + s * 0.3), (x - s, y), (x - s * 0.3, y - s * 0.3)],
                  fill=(255, 255, 255, 235))


def _quote_layout(quote, max_w, max_h):
    """«реплика» в 1–2 строки, как можно крупнее. Последние 1–2 слова — жёлтые."""
    words = ["«" + w if i == 0 else w for i, w in enumerate(quote.split()[:5])]
    words[-1] = words[-1] + "»"
    best = None
    splits = [[words]] + [[words[:k], words[k:]] for k in range(1, len(words))]
    for lines in splits:
        texts = [_join(l) for l in lines]
        for size in range(170, 50, -4):
            f = font(size)
            widths = [f.getlength(t) for t in texts]
            if max(widths) <= max_w and size * 1.02 * len(lines) <= max_h:
                spread = max(widths) - min(widths)          # при равном размере — ровнее строки
                if (not best or size > best[0]
                        or (size == best[0] and (len(lines), spread) < (len(best[1]), best[2]))):
                    best = (size, lines, spread)
                break
    return (best[0], best[1]) if best else (50, [words])


def make_quote_thumbnail(cast, quote, out_path):
    """Обложка в стиле длинных what-if-историй, но со своим маскотом и цветом.

    cast: {"characters", "hero", "reactors": [id, id], "location", "night"}
      * сверху — реплика в кавычках (2–4 слова), белая, последние слова жёлтые;
      * слева — маскот с голубым свечением силы и искрами, уверенный;
      * справа — 1–2 персонажа в шоке смотрят на него;
      * тёмная локация сцены, контрастная подсветка.
    """
    by_id = {c["id"]: c for c in cast["characters"]}
    hero = by_id.get(cast["hero"]) or cast["characters"][0]
    reactors = [by_id[r] for r in cast.get("reactors", []) if r in by_id][:2]

    bg = art.background(cast.get("location", "home_room"), bool(cast.get("night")))
    base = _cover(bg, TW, TH).filter(ImageFilter.GaussianBlur(2))
    base = ImageEnhance.Brightness(base).enhance(0.5).convert("RGBA")
    # верхняя тёмная полоса под текст и голубой свет за героем
    top = Image.new("L", (TW, TH), 0)
    ImageDraw.Draw(top).rectangle((0, 0, TW, 230), fill=200)
    top = top.filter(ImageFilter.GaussianBlur(60))
    base = Image.composite(Image.new("RGBA", (TW, TH), (8, 6, 18, 255)), base, top)
    hero_c = (360, 450)
    light = Image.new("L", (TW, TH), 0)
    ImageDraw.Draw(light).ellipse((hero_c[0] - 320, hero_c[1] - 300, hero_c[0] + 320, hero_c[1] + 340), fill=120)
    light = light.filter(ImageFilter.GaussianBlur(110))
    base = Image.composite(Image.new("RGBA", (TW, TH), CYAN + (255,)), base, light)

    # реагирующие персонажи справа (дальний — меньше и темнее)
    spots = [((1110, 455), 112, "scared", "hands_up", "sweat"), ((850, 490), 128, "surprised", "head", "!!")]
    for (pos, r, emo, pose, mark), ch in zip(spots[-len(reactors):] if reactors else [], reactors):
        spr, (hx, hy, hr) = _sprite(ch, emo, pose, gaze=-1, head_r_px=r)
        if r < 120:
            spr = ImageEnhance.Brightness(spr).enhance(0.82)
        spr = _outline(spr, 5, (15, 15, 25, 255))
        base.alpha_composite(spr, (int(pos[0] - hx), int(pos[1] - hy)))
        m = art.emotion_mark(mark, 70)
        base.alpha_composite(m, (int(pos[0] + hr * 0.6), int(pos[1] - hr * 1.65)))

    # маскот со свечением
    probe = art.character_sprite(hero, "happy", False, False, pose="shrug", gaze=1, v2=True)
    spr = art.character_sprite(hero, "happy", False, False, pose="shrug", gaze=1, v2=True,
                               scale=158 / probe.info["head"][2])          # спокойная улыбка, рот закрыт
    hx, hy, hr = spr.info["head"]
    spr = _outline(spr, 7)
    x, y = int(hero_c[0] - hx), int(hero_c[1] - hy)
    base.alpha_composite(_glow(spr, CYAN), (x, y))
    base.alpha_composite(spr, (x, y))
    _sparkles(base, hero_c, hr * 1.4, CYAN)

    # реплика в кавычках
    size, lines = _quote_layout(quote, TW - 90, 215)
    f = font(size)
    lh = int(size * 1.02)
    total = lh * len(lines)
    y0 = int(max(8, (225 - total) / 2) - size * 0.08)
    n_words = sum(len(l) for l in lines)
    yellow_from = n_words - (2 if n_words >= 4 else 1)
    sh = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    d = ImageDraw.Draw(base)
    sw = max(6, size // 13)
    k = 0
    for li, ln in enumerate(lines):
        t = _join(ln)
        xx = (TW - f.getlength(t)) / 2
        ds.text((xx + 6, y0 + li * lh + 9), t, font=f, fill=(0, 0, 0, 210), stroke_width=sw, stroke_fill=(0, 0, 0, 210))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    for li, ln in enumerate(lines):
        t = _join(ln)
        xx = (TW - f.getlength(t)) / 2
        for w in ln:
            col = YELLOW if k >= yellow_from else WHITE
            d.text((xx, y0 + li * lh), w, font=f, fill=col, stroke_width=sw, stroke_fill=(0, 0, 0))
            xx += f.getlength(w + " ")
            k += 1

    # маленький знак канала внизу слева
    bf = font(30)
    label = "ЧТО ЕСЛИ"
    bw = bf.getlength(label) + 28
    d.rounded_rectangle((26, TH - 72, 26 + bw + 26, TH - 22), radius=24, fill=(38, 26, 70), outline=YELLOW, width=3)
    d.text((42, TH - 68), label, font=bf, fill=WHITE)
    d.text((42 + bf.getlength(label) + 4, TH - 72), "?", font=font(36), fill=YELLOW)

    base.convert("RGB").save(out_path, "JPEG", quality=90, optimize=True)
    return out_path


# --------------------------------------------------------------------------- загрузка

def set_thumbnail(video_id, path):
    """Ставит обложку через YouTube API (нужен подтверждённый по телефону канал)."""
    from googleapiclient.http import MediaFileUpload
    from upload import youtube
    youtube().thumbnails().set(videoId=video_id, media_body=MediaFileUpload(path, mimetype="image/jpeg")).execute()


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        c = json.load(fh)
    c = c.get("cast", c) if "characters" not in c else c
    print(make_thumbnail(c, sys.argv[2], sys.argv[3]))
