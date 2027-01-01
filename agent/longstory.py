"""Длинная история «Что если ты…» на 8–12 минут — отдельно от коротких сериалов.

Одна цельная история от второго лица («Ты просыпаешься и понимаешь…»), как у больших
what-if-каналов: холодный старт, радость от силы, слава, обратная сторона, кульминация,
тёплый финал и вопрос зрителю. Главный герой — постоянный маскот канала (config.json → "mascot").

Сериалы Shorts этот файл не трогает: свой state не меняет, номер части не двигает.

  python agent/longstory.py --new                          # новая история (озвучка — в ночное окно)
  python agent/longstory.py                                # продолжить незаконченную
  python agent/longstory.py --new --topic "..."            # своя тема
  python agent/longstory.py --script my.json               # готовый сценарий, без Gemini
  python agent/longstory.py --publish                      # выложить проверенный ролик и поставить обложку
"""
import argparse
import json
import os
import random
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import story  # noqa: E402
from art import LOCATIONS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state.json")

NARRATOR_ID = "n0"          # невидимый рассказчик: свой голос, в кадре не появляется
NARRATOR = {"id": NARRATOR_ID, "name": "Рассказчик", "gender": "male", "age": "adult", "skin": "light",
            "hair_style": "short", "hair_color": "brown", "outfit": "suit", "shirt_color": "navy",
            "pants_color": "charcoal", "glasses": False, "beard": False}

DEFAULT_MASCOT = {"id": "c1", "name": "Ты", "gender": "male", "age": "teen", "skin": "fair",
                  "hair_style": "spiky", "hair_color": "ginger", "outfit": "hoodie", "shirt_color": "teal",
                  "pants_color": "denim", "glasses": False, "beard": False}

MIN_WORDS, MAX_WORDS = 900, 1900       # ≈ 7–12 минут речи (вместе с паузами)

# Схемы завязок (своими словами, не чужие сюжеты): одна понятная сила + число или неожиданное место.
PREMISE_PATTERNS = [
    "у тебя одна сверхспособность, понятная за секунду, и она ломает обычную жизнь (школа, семья, город)",
    "у тебя способность с ЧИСЛОМ: «+1 уровень каждый раз, когда…», «100 рублей за каждое…», «в 1000 раз…»",
    "ты тайно кто-то очень важный, а все вокруг считают тебя никем",
    "ты проснулся в другом времени или в другом теле, но помнишь всё",
    "у тебя бесконечный ум / удача / харизма, но ты в самом неудобном месте (вечная зима, тонущий корабль, бункер)",
    "все вокруг вдруг начали слышать / видеть то, что раньше было твоей тайной",
]

PROMPT = """Ты сценарист русскоязычного YouTube-канала «Что если…» с длинными мультяшными историями.
Напиши ОДНУ цельную историю на 8–12 минут: {min_w}–{max_w} слов во всех репликах вместе.
{topic}
Главный герой — «ты» (персонаж c1, маскот канала, у него нет имени; другие зовут его «ты» или прозвищем,
которое появится в истории). Внешность c1 уже задана — не описывай и не меняй её.
Не повторяй уже вышедшие истории: {history}.
Действие может быть в вымышленном городе {city} или где угодно ещё.

ГОЛОС: рассказчик (speaker "narrator") говорит со зрителем на «ты», в настоящем времени, короткими
живыми фразами: «Ты стоишь в очереди за шаурмой, и вдруг понимаешь, о чём думает продавец.»
Реплики персонажей — короткие, разговорные, 3–14 слов. Реплики c1 — от первого лица («Я пошутил!»).
Рассказчик примерно 65% текста, остальное — реплики персонажей.

СТРУКТУРА (5 глав, в каждой 6–10 сцен, в сцене 2–6 реплик):
1. Холодный старт: первые 15 секунд — смешная или шокирующая сцена, где сила уже работает. Без вступлений,
   без «привет», «однажды», «представь». Первая реплика — до 10 слов.
2. Радость от силы: короткие сценки по 15–20 секунд, у каждой свой смешной или неожиданный финал.
   Масштаб растёт: дом → школа/работа → город.
3. Слава и большие ставки: о тебе узнают все, деньги, ТВ, интернет, важные люди.
4. Обратная сторона: сила начинает рушить жизнь — друзья отдаляются, семья обижается, ты ошибаешься.
   Это самая сильная глава: настоящие чувства, а не злодей с пистолетом.
5. Кульминация и тёплый финал: большое публичное событие, ты выбираешь людей, а не славу.
   Последняя сцена повторяет шутку или фразу из начала, а последняя реплика рассказчика —
   вопрос зрителю («Ну а ты бы хотел…?»).

ПРАВИЛА:
- Одна сквозная шутка или деталь, которая возвращается 3–4 раза за историю.
- Конкретика: имена второстепенных героев, бытовые мелочи, места. Это делает историю живой.
- 2–3 настоящих интересных факта по теме, вплетённых в рассказ одной фразой (без цифр, в которых не уверен).
- Каждые 10–20 секунд что-то меняется: новая сцена, поворот, шутка, эмоция.
- Без мата, жестокости, пошлости, реальных людей, брендов и чужих персонажей (аниме, фильмы, игры).
  Любовная линия — только светлая и между ровесниками.
- В каждой реплике выдели ОДНО ключевое слово звёздочками: *слово*.
- caption — 1–3 слова ЗАГЛАВНЫМИ (место или время), только у первой сцены места: "НА СЛЕДУЮЩИЙ ДЕНЬ".
- location строго из списка: {locations}. night: true/false.
- emotion строго из: neutral, happy, sad, angry, scared, surprised.
- Второстепенных персонажей 3–5 (c2, c3, …), в одной сцене не больше 4 персонажей вместе с c1.
  Внешность: age: kid|teen|adult|old; gender: male|female; skin: light|fair|tan|olive|brown|dark;
  hair_style: short|spiky|curly|long|curly_long|ponytail|bun|bald; outfit: hoodie|tshirt|suit|dress|coat|uniform;
  hair_color/shirt_color/pants_color — из: black, dark_brown, brown, blonde, ginger, gray, white, blue, navy,
  light_blue, green, dark_green, olive, purple, pink, yellow, beige, maroon, teal, khaki, denim, charcoal, red, orange;
  glasses/beard: true/false. Персонажи должны легко различаться.

НАЗВАНИЕ (title): «Что если ты…?» или «Что если у тебя…?», 35–70 знаков. Одна сила + число или неожиданное
место/поворот. Не пересказывает сюжет. Например по форме: «Что если ты слышишь мысли всех учителей?»,
«Что если у тебя +1 к удаче за каждое доброе дело?».
ОБЛОЖКА:
- thumb_quote — реплика кого-то из персонажей прямо из ключевой сцены, 2–4 слова, с ?! или .. в конце
  («ты прочитал это?!», «он гений..»). Без кавычек.
- thumb_reactors — 1–2 id персонажей, которые на обложке в шоке смотрят на героя.
- thumb_location, thumb_night — где происходит эта сцена.

Верни ТОЛЬКО JSON такого вида (пример формы, не сюжета):
{{
  "title": "Что если ты …?",
  "premise": "одна фраза: в чём сила",
  "description": "2 предложения для описания под видео, без спойлеров финала",
  "thumb_quote": "ты прочитал это?!",
  "thumb_reactors": ["c2", "c3"],
  "thumb_location": "classroom",
  "thumb_night": false,
  "characters": [
    {{"id": "c2", "name": "Лена", "gender": "female", "age": "teen", "skin": "light", "hair_style": "ponytail",
      "hair_color": "brown", "outfit": "hoodie", "shirt_color": "purple", "pants_color": "denim",
      "glasses": true, "beard": false}}
  ],
  "chapters": [
    {{"title": "Название главы до 30 символов",
      "scenes": [
        {{"location": "classroom", "night": false, "caption": "ПЕРВЫЙ УРОК", "characters": ["c1", "c2"],
          "lines": [{{"speaker": "narrator", "emotion": "surprised", "text": "Ты открываешь глаза и *слышишь* мысли учителя."}},
                    {{"speaker": "c2", "emotion": "angry", "text": "Ты чего *улыбаешься*?"}}]}}
      ]}}
  ]
}}"""


# --------------------------------------------------------------------------- сценарий

def load_cfg():
    from competitors import load_config
    return load_config()


def mascot(cfg):
    m = dict(DEFAULT_MASCOT)
    m.update(cfg.get("mascot") or {})
    m["id"] = "c1"
    return m


def words(s):
    return sum(len(ln["text"].replace("*", "").split())
               for ch in s["parts"] for sc in ch["scenes"] for ln in sc["lines"])


def normalize(raw, cfg):
    """JSON от Gemini → формат сериала (главы = части), герой c1 = маскот."""
    chars = [c for c in raw.get("characters", []) if c.get("id") not in ("c1", NARRATOR_ID, "narrator")]
    s = {"series_title": str(raw.get("title", "")).strip(), "hero": "c1",
         "characters": [mascot(cfg)] + chars[:5], "parts": raw.get("chapters") or raw.get("parts") or []}
    s = story.validate(s)
    for k in ("premise", "description", "thumb_quote", "thumb_reactors", "thumb_location", "thumb_night"):
        s[k] = raw.get(k)
    if not s["series_title"].lower().startswith("что если"):
        raise ValueError("название не в формате «Что если…»")
    return s


def generate(history, topic, cfg):
    t = (f"Тема владельца канала: {topic}. Держись её." if topic else
         "Придумай завязку сам, по одной из схем (выбери ту, что даст самую сильную историю):\n- "
         + "\n- ".join(random.sample(PREMISE_PATTERNS, len(PREMISE_PATTERNS))))
    import winter_fx
    if winter_fx.active() and not topic:           # январь 2027: зимняя история (season.json)
        t += "\n" + story.WINTER_BRIEF + "."
    prompt = PROMPT.format(min_w=1300, max_w=1700, topic=t,
                           history=", ".join(history[-40:]) or "пока нет",
                           city=cfg.get("universe_city", "Тихоморск"), locations=", ".join(LOCATIONS))
    last, best = None, None
    for attempt in range(3):
        try:
            raw = story._gen(prompt, as_json=True, temperature=1.0)
            s = normalize(raw, cfg)
            n = words(s)
            print(f"Сценарий: «{s['series_title']}», {len(s['parts'])} глав, {n} слов")
            if not best or n > words(best):
                best = s
            if n >= 1200:
                return s
        except Exception as e:
            last = e
            print("Сценарий: повтор из-за", repr(e)[:200])
    if best and words(best) >= MIN_WORDS:          # лучший из вариантов, если он не слишком короткий
        return best
    raise RuntimeError(f"Не удалось написать длинную историю: {last or 'все варианты короче ' + str(MIN_WORDS) + ' слов'}")


# --------------------------------------------------------------------------- озвучка и сборка

def synth_chapter(chapter, characters, workdir, seed):
    """Озвучка главы: рассказчик — своим голосом (невидимый персонаж n0), реплики героев — своими."""
    import tts
    from tts import synth_part
    if not getattr(tts, "_long_order", False):
        # Главная модель озвучки — у сериалов Shorts. Длинная история берёт сначала запасные модели
        # и главную не трогает, чтобы не съесть её дневной лимит.
        base = tts._gemini_models

        def long_models(client):
            names = base(client)
            rest = [n for n in names if n != names[0]]
            return list(reversed(rest)) or names
        tts._gemini_models = long_models
        tts._long_order = True
    voiced = json.loads(json.dumps(chapter))
    for sc in voiced["scenes"]:
        for ln in sc["lines"]:
            if ln["speaker"] == "narrator":
                ln["speaker"] = NARRATOR_ID
    chars = [NARRATOR] + characters           # рассказчик первым — получает «взрослый» голос
    wav, mix_wav, lines, dur = synth_part(voiced, chars, NARRATOR_ID, workdir, seed=seed)
    for ln in lines:                          # для картинки рассказчик снова «narrator»: рот героя не двигается
        if ln["speaker"] == NARRATOR_ID:
            ln["speaker"] = "narrator"
    return wav, mix_wav, lines, dur


RETRIES, RETRY_WAIT = 3, 75   # лимит Gemini в минуту: подождать и повторить, прежде чем ставить паузу
MAX_LINES_PER_VOICE = 12   # столько фраз одного голоса за один запрос озвучки — дальше паузы режутся хуже


def units(s, max_lines=None):
    """Режет главы на куски по несколько сцен: каждый озвучивается и рисуется как обычная серия."""
    out = []
    for ci, ch in enumerate(s["parts"]):
        cur, count = [], {}
        for sc in ch["scenes"]:
            add = {}
            for ln in sc["lines"]:
                add[ln["speaker"]] = add.get(ln["speaker"], 0) + 1
            if cur and any(count.get(k, 0) + v > (max_lines or MAX_LINES_PER_VOICE) for k, v in add.items()):
                out.append((ci, {"title": ch["title"], "scenes": cur}))
                cur, count = [], {}
            cur.append(sc)
            for k, v in add.items():
                count[k] = count.get(k, 0) + v
        if cur:
            out.append((ci, {"title": ch["title"], "scenes": cur}))
    return out


FORMAT = 2                  # 2 — кадр 1920x1080 и одна музыка на всё видео
TAIL = 0.35                 # пауза после последней реплики куска (между кусками)


def _wav_read(path):
    import wave
    import numpy as np
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def _wav_write(path, pcm):
    import wave
    from tts import RATE
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def _fx_track(lines, n, seed):
    """Эффекты куска без музыки: «вжух» на смене сцены и удары на сильных эмоциях."""
    import numpy as np
    from sfx import hit, place, whoosh
    rnd = np.random.default_rng(seed)
    fx = np.zeros(n)
    prev = None
    for ln in lines:
        if prev is not None and ln["scene"] != prev:
            place(fx, whoosh(rnd), max(0, ln["start"] - 0.3))
        if ln.get("emotion") in ("scared", "angry", "surprised"):
            place(fx, hit(rnd) * 0.5, ln["start"])
        prev = ln["scene"]
    return fx


def render_unit(r, i, ci, u, characters, wt, tmp, chapter=None, final=False):
    """Озвучка и картинка одного куска. В ветку кладём видео без звука, голос, эффекты и тайминги:
    музыку потом сводим одну на всё видео."""
    import numpy as np
    import render_long
    from tts import RATE
    shutil.rmtree(tmp, ignore_errors=True)
    wav, _mix, lines, dur = synth_chapter(u, characters, tmp, seed=ci)
    voice = _wav_read(wav)
    if not final:                                  # хвост куска короче, чем у серии Shorts
        dur = min(dur, lines[-1]["end"] + TAIL)
        voice = voice[: int(dur * RATE)]
    else:                                          # место под «КОНЕЦ» после вопроса зрителю
        voice = np.concatenate([voice, np.zeros(int(2.5 * RATE), np.int16)])
    n = len(voice)
    dur = n / RATE
    fx = _fx_track(lines, n, seed=1000 + i)
    _wav_write(os.path.join(wt, f"u{i + 1}_voice.wav"), voice)
    _wav_write(os.path.join(wt, f"u{i + 1}_fx.wav"), (np.clip(fx, -1, 1) * 32767).astype(np.int16))
    _write(os.path.join(wt, f"u{i + 1}.json"), {"dur": dur, "lines": [
        {k: ln[k] for k in ("speaker", "text", "start", "end", "scene")} for ln in lines]})
    tmp_wav = os.path.join(tmp, "voice_cut.wav")
    _wav_write(tmp_wav, voice)
    render_long.render_unit(r, i, tmp_wav, lines, dur, os.path.join(wt, f"u{i + 1}.mp4"),
                            chapter=chapter, final=final)
    shutil.rmtree(tmp, ignore_errors=True)
    return dur


def assemble(s, folder, video, max_lines=None):
    """Склеивает куски: картинка подряд, голос и эффекты подряд, поверх — одна музыка на всё видео.
    Возвращает метки глав для описания."""
    import subprocess
    import numpy as np
    from sfx import _env, boom, load_music, place, riser
    from tts import RATE
    pieces = units(s, max_lines)
    voices, fxs, marks, t = [], [], [], 0.0
    seen = set()
    for i, (ci, u) in enumerate(pieces):
        v = _wav_read(os.path.join(folder, f"u{i + 1}_voice.wav"))
        fx = _wav_read(os.path.join(folder, f"u{i + 1}_fx.wav"))
        if ci not in seen:
            seen.add(ci)
            m, sec = divmod(int(t), 60)
            marks.append(f"{m}:{sec:02d} {u['title']}")
        voices.append(v)
        fxs.append(fx[: len(v)])
        t += len(v) / RATE
    voice = np.concatenate(voices).astype(np.float32) / 32768
    fx = np.concatenate(fxs).astype(np.float32) / 32768
    n = len(voice)
    rnd = np.random.default_rng(len(s["series_title"]))
    win = int(0.25 * RATE)                          # музыка тише, когда говорят
    env = np.sqrt(np.convolve(voice ** 2, np.ones(win) / win, mode="same"))
    env = np.clip(env / (env.max() + 1e-9) * 3, 0, 1)
    music = load_music(n / RATE, rnd, ROOT)[:n]
    if len(music) < n:
        music = np.pad(music, (0, n - len(music)))
    music = music * (0.14 - 0.09 * env) * _env(n, 1.5, 3.0)
    place(fx, boom(rnd), 0.0)
    place(fx, riser(rnd) * 0.8, max(0, n / RATE - 5.0))
    out = voice + music + fx * 0.5
    out *= 0.98 / max(0.98, np.max(np.abs(out)))
    work = os.path.join(os.path.dirname(video) or ".", "assemble_work")
    os.makedirs(work, exist_ok=True)
    audio = os.path.join(work, "audio.wav")
    _wav_write(audio, (out * 32767).astype(np.int16))
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for i in range(len(pieces)):
            f.write(f"file '{os.path.abspath(os.path.join(folder, f'u{i + 1}.mp4'))}'\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", video], check=True)
    shutil.rmtree(work, ignore_errors=True)
    return "\n".join(marks)


# --------------------------------------------------------------------------- работа частями по ночам
# Бесплатный лимит озвучки Gemini маленький и общий с сериалами Shorts. Поэтому история озвучивается
# кусками в «окно» после вечерней части (23:30–12:30 по Ташкенту; лимит Gemini обновляется в 13:00),
# а готовые куски хранятся в ветке long-work. Кончился лимит — пауза до следующей ночи.

WORK_BRANCH = "long-work"
TZ_OFFSET = 5                       # Ташкент
WINDOW = ((23, 30), (12, 30))


def _now():
    import datetime as dt
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=TZ_OFFSET)))


def in_window(now=None):
    now = now or _now()
    hm = (now.hour, now.minute)
    return hm >= WINDOW[0] or hm < WINDOW[1]


def next_window(now=None):
    import datetime as dt
    now = now or _now()
    start = now.replace(hour=WINDOW[0][0], minute=WINDOW[0][1], second=0, microsecond=0)
    if now >= start:
        start += dt.timedelta(days=1)
    return int(start.timestamp())


def _git(*args, cwd=ROOT, check=True):
    import subprocess
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True)


def open_work():
    wt = os.path.join(ROOT, "out", "long_wt")
    if os.path.isdir(wt):
        return wt
    os.makedirs(os.path.dirname(wt), exist_ok=True)
    if _git("fetch", "--depth", "1", "origin", WORK_BRANCH, check=False).returncode == 0:
        _git("worktree", "add", "--detach", wt, "FETCH_HEAD")
    else:
        _git("worktree", "add", "--detach", wt, "HEAD")
        for name in os.listdir(wt):
            if name != ".git":
                p = os.path.join(wt, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    return wt


def push_work(wt, message, branch=WORK_BRANCH):
    _git("config", "user.name", "storypulse-bot", cwd=wt)
    _git("config", "user.email", "bot@users.noreply.github.com", cwd=wt)
    _git("checkout", "-q", "--orphan", "tmp-long", cwd=wt, check=False)
    _git("add", "-A", ".", cwd=wt)
    _git("commit", "-q", "--allow-empty", "-m", message, cwd=wt)
    _git("push", "-q", "-f", "origin", f"HEAD:{branch}", cwd=wt)
    _git("checkout", "-q", "--detach", cwd=wt, check=False)
    _git("branch", "-D", "tmp-long", cwd=wt, check=False)


def _read(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def _write(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def thumbnail(s, out_dir):
    from thumb import make_quote_thumbnail
    by_id = {c["id"]: c for c in s["characters"]}
    reactors = [r for r in (s.get("thumb_reactors") or []) if r in by_id and r != "c1"][:2]
    if not reactors:
        reactors = [c["id"] for c in s["characters"] if c["id"] != "c1"][:2]
    loc = s.get("thumb_location") if s.get("thumb_location") in LOCATIONS else s["parts"][0]["scenes"][0]["location"]
    quote = (s.get("thumb_quote") or "").strip().strip("«»\"'") or "ты серьёзно?!"
    cast = {"characters": s["characters"], "hero": "c1", "reactors": reactors,
            "location": loc, "night": bool(s.get("thumb_night"))}
    p = os.path.join(out_dir, "thumb.jpg")
    make_quote_thumbnail(cast, quote, p)
    return p


def describe(s, chapters, cfg):
    q = ""
    for ch in reversed(s["parts"]):                 # последний вопрос рассказчика — в описание
        lines = [ln for sc in ch["scenes"] for ln in sc["lines"] if ln["speaker"] == "narrator"]
        if lines and lines[-1]["text"].rstrip().endswith("?"):
            q = lines[-1]["text"].replace("*", "")
        break
    return ((s.get("description") or s.get("premise") or "").strip() + "\n\n"
            + (q + " Пиши в комментариях 👇\n\n" if q else "")
            + "Главы:\n" + chapters + "\n\n" + cfg.get("description_footer", "")
            + "\n\n#чтоесли #мультик #история #анимация")


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def make(a):
    """Один запуск: при необходимости пишет сценарий, озвучивает и рисует сколько успеет, сохраняет."""
    from tts import SkipPart
    cfg = load_cfg()
    st = load_state()
    wt = open_work()
    sp, pp = os.path.join(wt, "script.json"), os.path.join(wt, "progress.json")
    rq = os.path.join(wt, "request.json")
    if a.new or a.script or not os.path.exists(sp):
        req = _read(rq, None)
        if not (a.new or a.script or req):
            print("Незаконченной истории нет. Новая пишется только по ручному запуску.")
            return
        topic = a.topic.strip() if (a.new or a.script) else (req or {}).get("topic", "")
        for name in os.listdir(wt):                       # прошлая неопубликованная история уходит
            if name != ".git":
                p = os.path.join(wt, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        if a.script:
            with open(a.script, encoding="utf-8") as f:
                s = normalize(json.load(f), cfg)
        else:
            history = st.get("history", []) + [x["title"] for x in st.get("long_stories", [])]
            try:
                s = generate(history, topic, cfg)
            except Exception as e:                    # лимит Gemini и т. п.: заказ остаётся, попробую ночью
                _write(rq, {"topic": topic, "time": int(time.time())})
                push_work(wt, "Заказ на новую историю")
                print("Сценарий не написан, попробую в следующий запуск:", repr(e)[:300])
                return
        if os.path.exists(rq):
            os.remove(rq)
        _write(sp, s)
        print("Обложка:", thumbnail(s, wt))
        _write(pp, {"done": [], "started": int(time.time()), "format": FORMAT, "max_lines": MAX_LINES_PER_VOICE})
        push_work(wt, f"Новая история: {s['series_title']}")
    s = _read(sp, None)
    prog = _read(pp, {"done": []})
    if prog.get("format") != FORMAT:              # куски старого вида (вертикальные) — переделать
        for name in os.listdir(wt):
            if name.startswith("u") and name[1:2].isdigit():
                os.remove(os.path.join(wt, name))
        prog = {"done": [], "started": prog.get("started", int(time.time())), "format": FORMAT,
                "max_lines": MAX_LINES_PER_VOICE}
        _write(pp, prog)
        print("Куски старого вида удалены: история соберётся заново в кадре 16:9.")
    ml = prog.get("max_lines", 9)                 # нарезка на куски — та же, что в начале истории
    pieces = units(s, ml)
    todo = [i for i in range(len(pieces)) if i not in prog["done"]]
    print(f"«{s['series_title']}»: готово {len(pieces) - len(todo)} из {len(pieces)} кусков")
    if todo and not a.now:
        if not in_window():
            print("Сейчас не ночное окно (23:30–12:30 по Ташкенту) — озвучка подождёт, чтобы не забрать лимит у сериалов.")
            return
        if prog.get("paused_until", 0) > time.time():
            print("Лимит озвучки на эту ночь уже кончился — продолжу в следующую ночь.")
            return
    r = dict(s, parts=[u for _, u in pieces], style=2)    # для картинки: кусок = «часть»
    t0 = time.time()
    for i in todo:
        ci, u = pieces[i]
        print(f"Глава {ci + 1}/{len(s['parts'])}, кусок {i + 1}/{len(pieces)}: {u['title']}")
        dur = None
        for attempt in range(RETRIES + 1):
            try:
                first = i == 0 or pieces[i - 1][0] != ci
                dur = render_unit(r, i, ci, u, s["characters"], wt, os.path.join(ROOT, "out", "long_tmp"),
                                  chapter=(ci + 1, u["title"]) if first else None,
                                  final=i == len(pieces) - 1)
                break
            except SkipPart as e:
                # чаще всего это лимит запросов в минуту — через минуту озвучка снова работает
                if attempt < RETRIES:
                    print(f"Озвучка недоступна, жду {RETRY_WAIT} c и пробую снова ({attempt + 1}/{RETRIES})")
                    time.sleep(RETRY_WAIT)
                    continue
                prog["paused_until"] = next_window()
                _write(pp, prog)
                push_work(wt, "Пауза: лимит озвучки")
                print("Лимит озвучки на эту ночь кончился, продолжу в следующую ночь:", e)
                return
        prog["done"].append(i)
        _write(pp, prog)
        push_work(wt, f"Кусок {i + 1}/{len(pieces)}")
        print(f"  готово: {dur:.0f} c, прошло {time.time() - t0:.0f} c")
    os.makedirs(a.out, exist_ok=True)
    if not os.path.exists(os.path.join(wt, "meta.json")):
        thumbnail(s, wt)                          # обложка по свежему коду рисунка (без Gemini)
    video = os.path.join(a.out, "long.mp4")
    chapters = assemble(s, wt, video, ml)
    import subprocess
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                         "-of", "default=nw=1:nk=1", video]).strip())
    title = s["series_title"][:95]
    meta = {"title": title, "description": describe(s, chapters, cfg),
            "tags": ["что если", "мультик", "история", "анимация", "мультфильм", title],
            "thumb": "thumb.jpg", "seconds": round(dur), "words": words(s), "thumb_quote": s.get("thumb_quote")}
    if not os.path.exists(os.path.join(wt, "meta.json")):
        _write(os.path.join(wt, "meta.json"), meta)
        push_work(wt, "История собрана, ждёт проверки")
    for name in ("thumb.jpg", "meta.json", "script.json"):
        shutil.copy(os.path.join(wt, name), os.path.join(a.out, name))
    print(f"Длинная история готова: {video} ({dur / 60:.1f} мин). На YouTube не загружено.")


def publish():
    """Выкладывает проверенную историю из ветки long-work ровно в том виде, в каком её смотрели."""
    from thumb import set_thumbnail
    from upload import upload
    wt = open_work()
    meta = _read(os.path.join(wt, "meta.json"), None)
    if not meta:
        raise SystemExit("Нет собранной истории для публикации.")
    s = _read(os.path.join(wt, "script.json"), None)
    video = os.path.join(ROOT, "out", "long_publish.mp4")
    assemble(s, wt, video, _read(os.path.join(wt, "progress.json"), {}).get("max_lines", 9))
    vid = upload(video, meta["title"], meta["description"], meta.get("tags", []))
    print("Опубликовано: https://youtu.be/" + vid)
    for k in range(4):                              # YouTube иногда не сразу принимает обложку
        try:
            set_thumbnail(vid, os.path.join(wt, meta.get("thumb", "thumb.jpg")))
            print("Обложка поставлена.")
            break
        except Exception as e:
            print("Обложка не поставлена, повтор:", repr(e)[:200])
            time.sleep(30)
    st = load_state()
    st.setdefault("long_stories", []).append({"id": vid, "title": meta["title"], "time": int(time.time())})
    _write(STATE, st)
    for name in os.listdir(wt):                     # ветка освобождается под следующую историю
        if name != ".git":
            p = os.path.join(wt, name)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    push_work(wt, f"Опубликовано: {meta['title']}")


def selftest(out):
    """Проверка картинки и сведения без Gemini: 2 коротких куска с поддельным голосом, в ветку long-selftest."""
    os.environ["FAKE_TTS"] = "1"
    wt = open_work()
    s = _read(os.path.join(wt, "script.json"), None)
    if not s:
        raise SystemExit("Нет сценария в ветке long-work")
    first, last = s["parts"][0], s["parts"][-1]
    small = dict(s, parts=[dict(first, scenes=first["scenes"][:2]), dict(last, scenes=last["scenes"][-1:])])
    pieces = units(small, 99)
    r = dict(small, parts=[u for _, u in pieces], style=2)
    d = os.path.join(ROOT, "out", "selftest_wt")
    shutil.rmtree(d, ignore_errors=True)
    _git("worktree", "prune", check=False)
    _git("worktree", "add", "--detach", d, "HEAD")
    for name in os.listdir(d):
        if name != ".git":
            p = os.path.join(d, name)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for i, (ci, u) in enumerate(pieces):
        render_unit(r, i, ci, u, small["characters"], d, os.path.join(ROOT, "out", "long_tmp"),
                    chapter=(ci + 1, u["title"]), final=i == len(pieces) - 1)
    print(assemble(small, d, os.path.join(d, "selftest.mp4"), 99))
    thumbnail(s, d)
    for name in os.listdir(d):
        if name not in ("selftest.mp4", "thumb.jpg", ".git"):
            os.remove(os.path.join(d, name))
    push_work(d, "Проверка картинки и звука", branch="long-selftest")
    print("Проверка готова: ветка long-selftest")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "long"))
    ap.add_argument("--new", action="store_true", help="начать новую историю (прошлая неопубликованная удаляется)")
    ap.add_argument("--topic", default=os.environ.get("LONG_TOPIC", ""))
    ap.add_argument("--script", default="", help="готовый сценарий JSON вместо Gemini")
    ap.add_argument("--now", action="store_true", help="озвучивать сразу, не дожидаясь ночного окна")
    ap.add_argument("--publish", action="store_true", help="выложить проверенную историю из ветки long-work")
    ap.add_argument("--selftest", action="store_true", help="проверить картинку и звук без Gemini")
    a = ap.parse_args()
    if a.selftest:
        return selftest(a.out)
    if a.publish:
        return publish()
    make(a)


if __name__ == "__main__":
    main()
