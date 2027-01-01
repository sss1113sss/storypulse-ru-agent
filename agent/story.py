"""Сценарий сериала через Gemini API (бесплатный ключ из Google AI Studio)."""
import json
import os
import random
import re

from art import LOCATIONS

# Темы канала. Каждый новый сериал берёт тему по очереди, чтобы подряд не шли
# одни школьные истории. Внутри темы завязка выбирается случайно.
THEMES = {
    "school": {
        "name": "школа и подростки",
        "brief": "школа, одноклассники, учителя, первая несправедливость и реванш",
        "genres": [
            "месть и преображение (над героем смеялись, он изменился)",
            "выживание в школе/городе (зомби, блэкаут, буран) — без жестоких подробностей",
            "загадка/детектив в школе",
            "странная суперсила или необычный предмет",
            "несправедливый учитель наказан, справедливость побеждает",
        ],
    },
    "love": {
        "name": "любовь",
        "brief": ("любовная история: тайная влюблённость, ревность, соперник, свидание, "
                  "ошибка и признание. Только светлая романтика без пошлости и откровенных сцен; "
                  "влюблённые — ровесники (оба подростки или оба взрослые)"),
        "genres": [
            "влюбился в того, кто меня терпеть не может",
            "фиктивные отношения, которые стали настоящими",
            "тайный поклонник оставляет записки — кто он?",
            "лучший друг влюблён в того же человека",
            "свидание, на котором всё пошло не так",
            "бывшая/бывший вернулась с неожиданной новостью (без измен и грязи)",
        ],
    },
    "family": {
        "name": "семья",
        "brief": ("семейная история: родители, братья и сёстры, бабушки и дедушки, тайны и примирение. "
                  "Тепло и с поворотом, без насилия в семье"),
        "genres": [
            "семейная тайна и неожиданный поворот",
            "младший брат/сестра, из-за которого всё пошло кувырком",
            "строгий отец и сын, который сделал по-своему",
            "бабушка с секретным прошлым",
            "родители скрывают, что у семьи проблемы, а ребёнок пытается помочь",
            "нашёлся родственник, о котором никто не знал",
        ],
    },
    "money": {
        "name": "богатство и деньги",
        "brief": ("деньги и богатство: из бедности в успех, бизнес с нуля, наследство, "
                  "богач теряет всё, жадность наказана. Без реальных брендов и схем быстрого обогащения"),
        "genres": [
            "бизнес с нуля: подросток зарабатывает и спасает семью",
            "бедный и богатый поменялись местами",
            "неожиданное наследство с одним странным условием",
            "богач притворился бедным, чтобы проверить людей",
            "старая вещь из кладовки оказалась бесценной",
            "жадный начальник/сосед получает по заслугам",
        ],
    },
    "humor": {
        "name": "юмор",
        "brief": ("комедия: нелепые ситуации, недоразумения, глупые планы, которые идут не так. "
                  "Каждая реплика должна быть смешной или вести к шутке; добрый юмор без унижения"),
        "genres": [
            "ложь, которая разрослась до абсурда",
            "питомец, который изменил жизнь (и всё испортил)",
            "путешествие во времени: проснулся в другом году и ничего не понимает",
            "перепутали с кем-то важным, и пришлось играть роль",
            "гениальный план героя, который рушится шаг за шагом",
            "первый рабочий день, где всё идёт наперекосяк",
        ],
    },
}
THEME_ORDER = list(THEMES)
# Для совместимости: общий список завязок
GENRES = [g for t in THEMES.values() for g in t["genres"]]


# Зимний сезон (январь 2027, season.json): действие каждого нового сериала — зимой.
WINTER_BRIEF = ("СЕЙЧАС ЗИМНИЙ СЕЗОН: действие происходит зимой в Тихоморске — снег, мороз, метель, гололёд, "
                "зимние каникулы, каток, горка, сугробы, горячий чай. Зима должна влиять на сюжет "
                "(метель отрезала дорогу, лёд треснул, снежная крепость, замёрзший автобус), а не быть просто фоном. "
                "Больше сцен на улице (street, park): там идёт снег. "
                "Не про Новый год и Деда Мороза — это уже было")


def pick_theme(recent):
    """Тема нового сериала: не одна из трёх последних, чтобы темы шли вперемешку и не повторялись подряд.

    recent — ключи тем прошлых сериалов, последний в конце. THEME=love и т. п. — выбрать тему вручную.
    """
    forced = (os.environ.get("THEME") or "").strip().lower()
    if forced in THEMES:
        return forced
    recent = [t for t in recent if t in THEMES]
    blocked = set(recent[-(len(THEMES) - 2):])
    fresh = [t for t in THEME_ORDER if t not in recent]            # ещё не было — в первую очередь
    pool = fresh or [t for t in THEME_ORDER if t not in blocked] or THEME_ORDER
    return random.choice(pool)

PROMPT = """Ты сценарист популярного русскоязычного YouTube Shorts-канала с мультяшными сериалами
в стиле «анимированная история от первого лица». Придумай НОВЫЙ сериал из {parts} частей.

Тема сериала: {theme_name} — {theme_brief}.
Завязка: {genre}.
Держись этой темы во всех частях. Школа и класс — только если тема про школу.
Цель: чтобы зритель не пролистал первые 2 секунды и досмотрел до конца, а потом ждал следующую часть.
Не повторяй эти уже вышедшие сериалы: {history}.
{competitors}
Все сериалы канала происходят в одном вымышленном городе — {city}. Это фирменная «вселенная» канала:
изредка (не в каждой части) упоминай место, людей или события из прошлых сериалов, но так,
чтобы новому зрителю всё было понятно без них.

Правила:
- Рассказ от первого лица (герой — рассказчик, speaker "narrator"), плюс короткие реплики других персонажей.
- Каждая часть 60–80 слов (≈25–35 секунд): короткие Shorts досматривают до конца, а удержание 85%+
  — главный сигнал для рекомендаций YouTube. 3–4 сцены, в сцене 2–3 реплики, без «воды».
- Основа сюжета — проверенная вирусная завязка по теме сериала, которая уже собирает миллионы просмотров
  в Shorts. Но персонажи, детали и поворот — свои, оригинальные.
- Каждые 4–6 секунд что-то меняется: новая сцена, неожиданная реплика, поворот, эмоция.
- ПЕРВАЯ РЕПЛИКА каждой части — шокирующий крючок до 8 слов, сразу с сутью, без вступлений
  («Мой лучший друг украл мою жизнь.», «В паспорте было моё лицо. Но не моё имя.»).
  Никаких «Привет», «Меня зовут», «Однажды», «В прошлой части». Её emotion — surprised или scared.
- КАЖДАЯ ЧАСТЬ ДОЛЖНА БЫТЬ ПОНЯТНА БЕЗ ПРЕДЫДУЩИХ: YouTube показывает её незнакомым людям,
  которые не видели прошлые части. Поэтому в частях 2+: первая реплика — ударный крючок,
  ВТОРАЯ реплика — пересказ всей завязки одной фразой до 14 слов
  («Я нашёл паспорт с моим лицом — и теперь за мной *следят*.»). Никаких «как вы помните».
- В каждой части — свой маленький конфликт и своё событие, а не только продолжение разговора.
- Реплики короткие: 4–14 слов. Темп быстрый: каждые 5–8 секунд что-то происходит.
- Каждая часть кроме последней заканчивается клиффхэнгером — вопросом или резким поворотом.
- ГОЛОС РАССКАЗЧИКА: в каждой части ровно одна реплика героя-рассказчика с его личным мнением
  или самоиронией («Да, я тоже думал, что это гениальный план. Спойлер: нет.») — живая фраза, которую
  шаблонный ИИ-сценарий не напишет. Каждый раз разная, не фирменная присказка. YouTube платит каналам
  со своим голосом, а не шаблонным сериям.
- Первая сцена каждой части начинается с действия: что-то ломается, падает, кто-то кричит или
  убегает. Не герой, который просто стоит или представляется.
- Последняя часть — яркий финал, справедливость или неожиданный поворот.
- Язык живой, разговорный, короткие предложения. Без мата, без жестокости, без реальных людей и брендов.
- В каждой реплике выдели ОДНО ключевое слово звёздочками: *слово*.
- caption — 1–3 слова ЗАГЛАВНЫМИ (место или время сцены), например "ДЕНЬ ЗАПУСКА", "ЧЕРЕЗ НЕДЕЛЮ".
- location строго из списка: {locations}. night: true/false.
- emotion строго из: neutral, happy, sad, angry, scared, surprised.
- Персонажей 2–4. Внешность:
  age: kid|teen|adult|old; gender: male|female; skin: light|fair|tan|olive|brown|dark;
  hair_style: short|spiky|curly|long|curly_long|ponytail|bun|bald;
  outfit: hoodie|tshirt|suit|dress|coat|uniform;
  hair_color/shirt_color/pants_color — из: black, dark_brown, brown, blonde, ginger, gray, white, blue, navy,
  light_blue, green, dark_green, olive, purple, pink, yellow, beige, maroon, teal, khaki, denim, charcoal, red, orange;
  glasses/beard: true/false. Сделай персонажей легко различимыми.

Пример ниже показывает только формат JSON, а не сюжет и не тему.
Верни ТОЛЬКО JSON такого вида:
{{
  "series_title": "Короткое цепляющее название сериала",
  "hero": "c1",
  "characters": [
    {{"id": "c1", "name": "Миша", "gender": "male", "age": "teen", "skin": "light", "hair_style": "spiky",
      "hair_color": "ginger", "outfit": "hoodie", "shirt_color": "navy", "pants_color": "charcoal",
      "glasses": false, "beard": false}}
  ],
  "parts": [
    {{
      "title": "Название части до 40 символов",
      "scenes": [
        {{"location": "classroom", "night": false, "caption": "ПЕРВЫЙ ДЕНЬ", "characters": ["c1", "c2"],
          "lines": [{{"speaker": "narrator", "emotion": "sad", "text": "В классе меня звали *Тюфяк*."}},
                    {{"speaker": "c2", "emotion": "angry", "text": "Эй, Тюфяк, *подвинься*!"}}]}}
      ]
    }}
  ]
}}"""


def _client():
    from google import genai
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Нет GEMINI_API_KEY")
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"})


def _available_models(client):
    """Текстовые модели Flash, доступные этому ключу, лучшие первыми."""
    names = []
    try:
        for m in client.models.list():
            name = (m.name or "").replace("models/", "")
            acts = getattr(m, "supported_actions", None) or []
            if acts and "generateContent" not in acts:
                continue
            low = name.lower()
            if "flash" not in low or any(x in low for x in ("image", "tts", "audio", "live", "embedding", "vision")):
                continue
            names.append(name)
    except Exception as e:
        print("Не удалось получить список моделей:", repr(e)[:200])

    def rank(n):
        return ("lite" in n, "preview" in n or "exp" in n, -len(n))
    names.sort(key=rank)
    return names


def special_theme(topic):
    """Тема разового спецвыпуска из ручного запуска (поле special): одна серия на заданную тему."""
    return {"name": "праздничный спецвыпуск", "brief": topic,
            "genres": ["одна законченная история на тему владельца канала: крючок, неожиданный поворот, "
                       "тёплый или смешной финал. Без клиффхэнгера"]}


def generate_series(history, parts=6, competitors_text="", city="Тихоморск", theme=None, custom=None):
    comp = ""
    if competitors_text:
        comp = ("Вот что сейчас лучше всего смотрят у похожих каналов (названия и просмотры):\n"
                f"{competitors_text}\n"
                "Пойми, какие завязки и эмоции там работают, и придумай СВОЮ историю на этой основе — "
                "с новым поворотом, которого у них ещё не было. Не копируй сюжеты и названия.")
    if custom:                                  # спецвыпуск: тема владельца, не из списка
        t, theme = custom, "special"
    else:
        theme = theme if theme in THEMES else random.choice(THEME_ORDER)
        t = THEMES[theme]
    genre = random.choice(t["genres"])
    import winter_fx
    if winter_fx.active() and not custom:          # январь 2027: все новые сериалы зимние (season.json)
        t = dict(t, brief=t["brief"] + ". " + WINTER_BRIEF)
    print(f"Тема нового сериала: {t['name']} — {genre}")
    prompt = PROMPT.format(
        parts=parts,
        theme_name=t["name"],
        theme_brief=t["brief"],
        genre=genre,
        history=", ".join(history[-30:]) or "пока нет",
        locations=", ".join(LOCATIONS),
        competitors=comp,
        city=city,
    )
    client = _client()
    models = _model_order(client)
    print("Модели Gemini:", models[:6])
    last_err = None
    attempts = [(m, k) for m in models for k in range(2)]
    for model, _ in attempts:
        try:
            resp = _call(client, model, prompt,
                         {"response_mime_type": "application/json", "temperature": 1.0})
            text = resp.text.strip()
            text = re.sub(r"^```(json)?|```$", "", text).strip()
            out = validate(json.loads(text), parts)
            out["theme"] = theme
            return out
        except Exception as e:  # повторяем при битом JSON
            last_err = e
            print("Gemini: повтор из-за", repr(e)[:200])
    raise RuntimeError(f"Не удалось получить сценарий: {last_err}")


def validate(s, parts=None):
    chars = s.get("characters") or []
    if not chars:
        raise ValueError("нет персонажей")
    ids = {c["id"] for c in chars}
    hero = s.get("hero") if s.get("hero") in ids else chars[0]["id"]
    s["hero"] = hero
    for p in s["parts"]:
        p["title"] = str(p.get("title", "")).strip()[:60]
        for sc in p["scenes"]:
            if sc.get("location") not in LOCATIONS:
                sc["location"] = "home_room"
            sc["night"] = bool(sc.get("night"))
            sc["caption"] = str(sc.get("caption", "")).upper()[:28]
            sc["characters"] = [c for c in sc.get("characters", []) if c in ids][:4] or [hero]
            for ln in sc["lines"]:
                if ln.get("speaker") not in ids:
                    ln["speaker"] = "narrator"
                # говорящий должен быть в кадре
                if ln["speaker"] != "narrator" and ln["speaker"] not in sc["characters"]:
                    sc["characters"] = (sc["characters"] + [ln["speaker"]])[:4]
    if parts:
        s["parts"] = s["parts"][:parts]
    if not s["parts"]:
        raise ValueError("нет частей")
    return s


HOOK_PROMPT = """Ты монтажёр вирусных YouTube Shorts. Перепиши первую фразу серии мультсериала
«{title}» (часть «{part}») так, чтобы зритель НЕ МОГ пролистать: до 8 слов, разговорно,
сразу шок/тайна/конфликт, без «однажды», «привет», «меня зовут», «в прошлой части».
Смысл и факты сюжета сохрани. Выдели одно ключевое слово звёздочками: *слово*.
Следующая реплика после неё: «{nxt}».
Исходная фраза: «{text}»
Верни только новую фразу, без кавычек."""


def punch_up_hook(series, part):
    """Делает первую реплику части короткой и цепляющей (если она длинная)."""
    first = part["scenes"][0]["lines"][0]
    if len(first["text"].replace("*", "").split()) <= 8 or not os.environ.get("GEMINI_API_KEY"):
        return
    lines0 = part["scenes"][0]["lines"]
    nxt = lines0[1]["text"].replace("*", "") if len(lines0) > 1 else ""
    client = _client()
    for model in _model_order(client):
        try:
            r = _call(client, model, HOOK_PROMPT.format(
                title=series["series_title"], part=part["title"], text=first["text"], nxt=nxt), None)
            new = r.text.strip().strip("«»\"").splitlines()[0].strip()
            if 2 <= len(new.replace("*", "").split()) <= 10:
                print("Крючок:", first["text"], "→", new)
                first["text"] = new
                if first.get("emotion") not in ("scared", "surprised", "angry"):
                    first["emotion"] = "surprised"
            return
        except Exception as e:
            print("Крючок: модель", model, "не сработала:", repr(e)[:150])


# --------------------------------------------------------------------------- навык 2: редактор

EDITOR_PROMPT = """Ты строгий главный редактор вирусного канала мультсериалов в YouTube Shorts.
Перед тобой черновик сериала в JSON. Улучши его, сохранив тот же JSON-формат, тех же персонажей (id и внешность),
те же части, сцены и location. Что сделать:
- первая реплика каждой части — шокирующий крючок до 8 слов (без «однажды», «привет», «в прошлой части»);
- вычеркни «воду», объяснения и повторы; реплики 4–14 слов, разговорные, живые, с эмоцией;
- в каждой части каждые 4–6 секунд — новое событие, поворот или резкая реплика;
- концовка каждой части (кроме последней) — сильный клиффхэнгер; финал — яркая развязка;
- в каждой реплике ровно одно ключевое слово в *звёздочках*;
- в частях 2+ вторая реплика — пересказ завязки одной фразой, чтобы новый зритель всё понял;
- в каждой части оставь одну реплику рассказчика с личным мнением или самоиронией (не удаляй её как «воду»);
- объём части 60–80 слов;
- сохрани тему и тон сериала: {theme}. Если это комедия — шутки не вычёркивай, а делай смешнее.
Верни ТОЛЬКО исправленный JSON.

Черновик:
{draft}"""


def _model_order(client):
    """Основная модель, затем запасные; lite-версия — всегда в конце как последний шанс."""
    wanted = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
    order = [wanted] + [m for m in _available_models(client) if m != wanted][:4]
    if "gemini-flash-lite-latest" not in order:
        order.append("gemini-flash-lite-latest")
    return order


def _call(client, model, prompt, cfg):
    """Запрос с повторами при перегрузке (503/500); квота (429) и «нет модели» (404) — сразу дальше."""
    import time
    for k in range(3):
        try:
            return client.models.generate_content(model=model, contents=prompt, config=cfg)
        except Exception as e:
            msg = repr(e)
            if k < 2 and any(c in msg for c in ("503", "500", "UNAVAILABLE", "INTERNAL", "DEADLINE")):
                time.sleep(10 * (k + 1))
                continue
            raise


def _gen(prompt, as_json=False, temperature=0.9):
    client = _client()
    last = None
    for model in _model_order(client):
        try:
            cfg = {"temperature": temperature}
            if as_json:
                cfg["response_mime_type"] = "application/json"
            r = _call(client, model, prompt, cfg)
            t = r.text.strip()
            if as_json:
                t = re.sub(r"^```(json)?|```$", "", t).strip()
                return json.loads(t)
            return t
        except Exception as e:
            last = e
            print("Gemini", model, "не сработал:", repr(e)[:150])
    raise RuntimeError(f"Gemini недоступен: {last}")


def refine_series(s):
    """Второй проход: редактор усиливает крючки, темп и клиффхэнгеры. При сбое — оставляет черновик."""
    try:
        draft = {k: s[k] for k in ("series_title", "hero", "characters", "parts")}
        th = THEMES.get(s.get("theme"), {}) or s.get("custom_theme", {})
        better = _gen(EDITOR_PROMPT.format(draft=json.dumps(draft, ensure_ascii=False),
                                           theme=th.get("brief", "как в черновике")),
                      as_json=True, temperature=0.7)
        if len(better.get("parts", [])) != len(s["parts"]):
            raise ValueError("редактор изменил число частей")
        better["characters"] = s["characters"]          # внешность героев не трогаем
        better["hero"] = s["hero"]
        out = validate(better, len(s["parts"]))
        if s.get("theme"):
            out["theme"] = s["theme"]
        print("Редактор улучшил сценарий.")
        return out
    except Exception as e:
        print("Редактор пропущен:", repr(e)[:200])
        return s


# --------------------------------------------------------------------------- навык 3: названия

TITLES_PROMPT = """Ты придумываешь названия для YouTube Shorts мультсериала «{title}» на русском.
Названия должны цеплять в ленте: интрига, конфликт, эмоция, недосказанность, можно 1 эмодзи в конце.
До 60 символов каждое. Не раскрывай развязку. Номер части и слово «часть» не писать.
Каждое название должно быть понятно и интересно человеку, который не видел других частей:
вопрос «Что если…», шокирующий факт или конфликт («Нашёл паспорт со своим лицом 😳»).
{examples}
Части сериала (по порядку, с кратким содержанием):
{parts}
Верни JSON-массив строк — по одному названию на каждую часть, в том же порядке."""


def make_titles(s, competitors_text=""):
    ex = ""
    if competitors_text:
        ex = ("Вот названия, которые лучше всего работают у похожих каналов — возьми их стиль и приёмы, "
              "но не копируй:\n" + competitors_text)
    parts = "\n".join(
        f"{i + 1}. {p['title']}: " + " ".join(l["text"].replace("*", "") for sc in p["scenes"][:2] for l in sc["lines"][:2])
        for i, p in enumerate(s["parts"]))
    try:
        titles = _gen(TITLES_PROMPT.format(title=s["series_title"], examples=ex, parts=parts), as_json=True)
        if isinstance(titles, dict):
            titles = next(iter(titles.values()))
        for p, t in zip(s["parts"], titles):
            t = str(t).strip().strip("«»\"")
            if 5 <= len(t) <= 80:
                p["yt_title"] = t
        print("Названия:", [p.get("yt_title") for p in s["parts"]])
    except Exception as e:
        print("Названия по шаблону:", repr(e)[:150])


THUMB_PROMPT = """Придумай текст для обложки длинного YouTube-видео: мультсериал «{title}», все серии подряд.
На обложке крупно нарисован испуганный главный герой, за ним злится соперник.
Текст — 1–3 слова ЗАГЛАВНЫМИ, до 20 символов, читается с телефона за полсекунды.
Он не повторяет название, а дополняет его: самый яркий предмет, ставка или шок из сюжета
(«ДОШИРАК ЗА 5000₽», «УБОРЩИК-МИЛЛИАРДЕР», «МИНУС 60»). Без «что если», без эмодзи, без кавычек.
Сюжет по частям:
{parts}
Верни только текст."""


def thumb_text(s):
    """1–3 слова для обложки полного фильма (навык 7). Без Gemini — ключевые слова названия."""
    import re as _re
    from thumb import fallback_text
    parts = "\n".join(f"{i + 1}. {p.get('yt_title') or p['title']}" for i, p in enumerate(s["parts"]))
    try:
        t = _gen(THUMB_PROMPT.format(title=s["series_title"], parts=parts), temperature=0.8)
        t = _re.sub(r"[«»\"*]", "", t.strip().splitlines()[0]).strip().upper()
        if 1 <= len(t.split()) <= 3 and 3 <= len(t) <= 24:
            print("Текст обложки:", t)
            return t
    except Exception as e:
        print("Текст обложки по шаблону:", repr(e)[:150])
    return fallback_text(s["series_title"])


RECAP_PROMPT = """Мультсериал «{title}» в YouTube Shorts. Эту часть ({idx}-ю) увидят люди, которые НЕ видели прошлые части.
Завязка и прошлые события сериала:
{before}
Первая реплика этой части: «{first}»
Вторая реплика этой части: «{second}»

Если вторая реплика уже объясняет новому зрителю завязку — ответь словом OK.
Иначе напиши ОДНУ реплику-пересказ от первого лица, до 14 слов, разговорно, без «как вы помните»
и «в прошлой части», которая встанет второй и объяснит суть («Я нашёл паспорт с моим лицом — и теперь за мной *следят*.»).
Выдели одно ключевое слово звёздочками. Верни только реплику или OK."""


def add_recap(series, idx):
    """Части 2+: вставляет второй репликой пересказ завязки, чтобы часть была понятна без предыдущих."""
    if idx == 0 or not os.environ.get("GEMINI_API_KEY"):
        return
    part = series["parts"][idx]
    if part.get("recap_done"):
        return
    lines0 = part["scenes"][0]["lines"]
    before = "\n".join(
        f"Часть {i + 1}: " + " ".join(l["text"].replace("*", "") for sc in p["scenes"] for l in sc["lines"])[:400]
        for i, p in enumerate(series["parts"][:idx]))
    second = lines0[1]["text"] if len(lines0) > 1 else ""
    try:
        ans = _gen(RECAP_PROMPT.format(title=series["series_title"], idx=idx + 1, before=before,
                                       first=lines0[0]["text"], second=second), temperature=0.6)
        ans = str(ans).strip().strip("«»\"").splitlines()[0].strip()
        if ans.upper().startswith("OK"):
            print("Пересказ: уже есть")
        elif 3 <= len(ans.replace("*", "").split()) <= 18:
            lines0.insert(1, {"speaker": "narrator", "emotion": "neutral", "text": ans})
            print("Пересказ добавлен:", ans)
        part["recap_done"] = True
    except Exception as e:
        print("Пересказ пропущен:", repr(e)[:150])
