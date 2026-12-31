"""Длинная история «Что если ты…» на 8–12 минут — отдельно от коротких сериалов.

Одна цельная история от второго лица («Ты просыпаешься и понимаешь…»), как у больших
what-if-каналов: холодный старт, радость от силы, слава, обратная сторона, кульминация,
тёплый финал и вопрос зрителю. Главный герой — постоянный маскот канала (config.json → "mascot").

Сериалы Shorts этот файл не трогает: свой state не меняет, номер части не двигает.

  python agent/longstory.py --out out/long                 # написать, озвучить, собрать (без YouTube)
  python agent/longstory.py --out out/long --topic "..."   # своя тема
  python agent/longstory.py --script my.json --out out/long  # готовый сценарий, без Gemini
  python agent/longstory.py --publish out/long             # выложить проверенный ролик и поставить обложку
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

MIN_WORDS, MAX_WORDS = 1100, 1900      # ≈ 8–12 минут речи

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
    prompt = PROMPT.format(min_w=MIN_WORDS + 200, max_w=MAX_WORDS - 200, topic=t,
                           history=", ".join(history[-40:]) or "пока нет",
                           city=cfg.get("universe_city", "Тихоморск"), locations=", ".join(LOCATIONS))
    last = None
    for attempt in range(3):
        try:
            raw = story._gen(prompt, as_json=True, temperature=1.0)
            s = normalize(raw, cfg)
            n = words(s)
            print(f"Сценарий: «{s['series_title']}», {len(s['parts'])} глав, {n} слов")
            if n < MIN_WORDS:
                raise ValueError(f"короткий сценарий: {n} слов")
            return s
        except Exception as e:
            last = e
            print("Сценарий: повтор из-за", repr(e)[:200])
    raise RuntimeError(f"Не удалось написать длинную историю: {last}")


# --------------------------------------------------------------------------- озвучка и сборка

def synth_chapter(chapter, characters, workdir, seed):
    """Озвучка главы: рассказчик — своим голосом (невидимый персонаж n0), реплики героев — своими."""
    from tts import synth_part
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


MAX_LINES_PER_VOICE = 9    # столько фраз одного голоса за один запрос озвучки — дальше паузы режутся хуже


def units(s):
    """Режет главы на куски по несколько сцен: каждый озвучивается и рисуется как обычная серия."""
    out = []
    for ci, ch in enumerate(s["parts"]):
        cur, count = [], {}
        for sc in ch["scenes"]:
            add = {}
            for ln in sc["lines"]:
                add[ln["speaker"]] = add.get(ln["speaker"], 0) + 1
            if cur and any(count.get(k, 0) + v > MAX_LINES_PER_VOICE for k, v in add.items()):
                out.append((ci, {"title": ch["title"], "scenes": cur}))
                cur, count = [], {}
            cur.append(sc)
            for k, v in add.items():
                count[k] = count.get(k, 0) + v
        if cur:
            out.append((ci, {"title": ch["title"], "scenes": cur}))
    return out


def build(s, out_dir):
    import render2
    from compile import compile_series
    os.makedirs(out_dir, exist_ok=True)
    pieces = units(s)
    r = dict(s, parts=[u for _, u in pieces], style=2)    # для картинки: кусок = «часть»
    paths = []
    t0 = time.time()
    for i, (ci, u) in enumerate(pieces):
        print(f"Глава {ci + 1}/{len(s['parts'])}, кусок {i + 1}/{len(pieces)}: {u['title']}")
        work = os.path.join(out_dir, "work", f"u{i + 1}")
        shutil.rmtree(work, ignore_errors=True)
        wav, mix_wav, lines, dur = synth_chapter(u, s["characters"], work, seed=ci)   # одна музыка на главу
        r["badge"] = f"ГЛАВА {ci + 1}"            # вместо «ЧАСТЬ 1/6» в шапке кадра
        p = os.path.join(out_dir, "work", f"u{i + 1}.mp4")
        render2.render_part(r, i, wav, mix_wav, lines, dur, p)
        paths.append(p)
        print(f"  готово: {dur:.0f} c, прошло {time.time() - t0:.0f} c")
    video = os.path.join(out_dir, "long.mp4")
    marks = compile_series(paths, video, [u["title"] for _, u in pieces]).splitlines()
    seen, chapters = set(), []                   # в описании — по одной метке на главу
    for (ci, _), m in zip(pieces, marks):
        if ci not in seen:
            seen.add(ci)
            chapters.append(m)
    return video, "\n".join(chapters)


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
    cfg = load_cfg()
    st = load_state()
    if a.script:
        with open(a.script, encoding="utf-8") as f:
            s = normalize(json.load(f), cfg)
    else:
        history = st.get("history", []) + [x["title"] for x in st.get("long_stories", [])]
        s = generate(history, a.topic.strip(), cfg)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "script.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    thumb = thumbnail(s, a.out)
    print("Обложка:", thumb)
    video, chapters = build(s, a.out)
    from compile import _dur
    dur = _dur(video)
    title = s["series_title"][:95]
    meta = {"title": title, "description": describe(s, chapters, cfg),
            "tags": ["что если", "мультик", "история", "анимация", "мультфильм", title],
            "file": "long.mp4", "thumb": "thumb.jpg", "seconds": round(dur), "words": words(s),
            "thumb_quote": s.get("thumb_quote")}
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    shutil.rmtree(os.path.join(a.out, "work"), ignore_errors=True)
    print(f"Длинная история готова: {video} ({dur / 60:.1f} мин). На YouTube не загружено.")


def publish(folder):
    """Выкладывает проверенный ролик ровно в том виде, в каком его смотрели, и ставит обложку."""
    from thumb import set_thumbnail
    from upload import upload
    with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    vid = upload(os.path.join(folder, meta.get("file", "long.mp4")), meta["title"], meta["description"],
                 meta.get("tags", []))
    print("Опубликовано: https://youtu.be/" + vid)
    for k in range(4):                              # YouTube иногда не сразу принимает обложку
        try:
            set_thumbnail(vid, os.path.join(folder, meta.get("thumb", "thumb.jpg")))
            print("Обложка поставлена.")
            break
        except Exception as e:
            print("Обложка не поставлена, повтор:", repr(e)[:200])
            time.sleep(30)
    st = load_state()
    st.setdefault("long_stories", []).append({"id": vid, "title": meta["title"], "time": int(time.time())})
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "long"))
    ap.add_argument("--topic", default=os.environ.get("LONG_TOPIC", ""))
    ap.add_argument("--script", default="", help="готовый сценарий JSON вместо Gemini")
    ap.add_argument("--publish", default="", help="папка с long.mp4, thumb.jpg и meta.json")
    a = ap.parse_args()
    if a.publish:
        return publish(a.publish)
    make(a)


if __name__ == "__main__":
    main()
