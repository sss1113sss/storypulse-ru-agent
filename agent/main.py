"""Один запуск = одна новая часть сериала на YouTube.

  python agent/main.py               # обычный запуск (Gemini + озвучка + YouTube)
  python agent/main.py --dry-run     # собрать видео, но не публиковать
  python agent/main.py --sample      # взять готовый сценарий sample_series.json (без Gemini)
"""
import argparse
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import story  # noqa: E402
from render import render_part  # noqa: E402
import render2  # noqa: E402
from tts import synth_part  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state.json")
FILM_HOUR = 17          # время выхода длинного видео по Ташкенту


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"series": None, "next_part": 0, "history": [], "uploads": []}


def save_state(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


THUMBS = os.path.join(ROOT, "thumbs")   # thumbs/<tag>.json — герои и текст обложки для старых сериалов


def film_cast(film):
    if film.get("cast"):
        return film["cast"], film.get("thumb_text")
    p = os.path.join(THUMBS, f"{film['tag']}.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d.get("cast"), d.get("thumb_text")
    return None, None


def apply_thumbnail(film):
    """Рисует обложку 1280x720 и ставит её на длинное видео. Неудача — попробуем в следующий запуск."""
    cast, text = film_cast(film)
    if not cast:
        return
    try:
        from thumb import fallback_text, make_thumbnail, set_thumbnail
        out = os.path.join(ROOT, "out", f"thumb_{film['tag']}.jpg")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        make_thumbnail(cast, text or fallback_text(film["title"]), out)
        set_thumbnail(film["video_id"], out)
        film["thumb"] = "done"
        print("Обложка поставлена: https://youtu.be/" + film["video_id"])
    except Exception as e:
        film["thumb_tries"] = film.get("thumb_tries", 0) + 1
        print("Обложка не поставлена (попробую ещё):", repr(e)[:300])
        if film["thumb_tries"] >= 4:
            film["thumb"] = "failed"


def process_thumbs(st):
    for film in st.get("films", []):
        vid = film.get("video_id")
        if vid and vid not in ("skipped", "failed") and not film.get("thumb"):
            if film_cast(film)[0]:
                apply_thumbnail(film)


def pending_work(st):
    films = st.get("films", [])
    return any(not f.get("video_id") for f in films) or any(
        f.get("video_id") not in (None, "skipped", "failed") and not f.get("thumb") and film_cast(f)[0]
        for f in films)


def process_films(st):
    """Собирает готовые сериалы в одно длинное видео и публикует (одно за запуск), ставит обложки."""
    process_thumbs(st)
    queue = [f for f in st.get("films", []) if not f.get("video_id")]
    if not queue:
        return
    film = queue[0]
    # Shorts не трогаем (3 в день), а длинное видео — не чаще раза в 2 дня, в своё время: 17:00 по Ташкенту,
    # между Shorts 14:17 и 19:47. Загружаем заранее с отложенной публикацией.
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=5))
    now = dt.datetime.now(tz)
    last = st.get("last_film_at")
    earliest = now + dt.timedelta(hours=1)
    if last:
        earliest = max(earliest, dt.datetime.fromtimestamp(last, tz) + dt.timedelta(hours=47))
        if earliest - now > dt.timedelta(hours=30):
            print("Полный фильм ждёт своей очереди (раз в 2 дня).")
            return
    when = earliest.replace(hour=FILM_HOUR, minute=0, second=0, microsecond=0)
    if when < earliest:
        when += dt.timedelta(days=1)
    try:
        import store
        from compile import compile_series
        from competitors import load_config
        from upload import add_to_playlist, upload
        paths, missing = store.part_paths(film["tag"], film["n"])
        if missing:
            print("Полный фильм: не хватает частей", missing, "— пропускаю")
            film["video_id"] = "skipped"
            return
        out = os.path.join(ROOT, "out", "film.mp4")
        print(f"Собираю полный фильм «{film['title']}»…")
        chapters = compile_series(paths, out, film["parts"])
        cfg = load_config()
        desc = (f"Мультсериал «{film['title']}» — все {film['n']} серий подряд, одним видео.\n\n"
                f"Серии:\n{chapters}\n\n"
                + (f"Плейлист с короткими сериями: https://www.youtube.com/playlist?list={film['playlist_id']}\n\n"
                   if film.get("playlist_id") else "")
                + cfg.get("description_footer", "") + "\n\n#мультик #история #мультсериал #анимация #чтоесли")
        title = f"{film['title']} — все серии подряд | мультсериал"
        vid = upload(out, title[:100], desc, ["мультсериал", "история", "мультик", "анимация", "что если",
                                               film["title"], "все серии"],
                     publish_at=when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        film["video_id"] = vid
        film["publish_at"] = when.isoformat()
        st["last_film_at"] = int(when.timestamp())
        add_to_playlist(film.get("playlist_id"), vid)
        apply_thumbnail(film)                                          # навык 7: своя обложка
        print(f"Полный фильм загружен, выйдет {when:%d.%m %H:%M} (Ташкент): https://youtu.be/" + vid)
        store.drop(film["tag"])
    except Exception as e:
        print("Полный фильм не собран (попробую в следующий раз):", repr(e)[:300])
        film["tries"] = film.get("tries", 0) + 1
        if film["tries"] >= 3:
            film["video_id"] = "failed"


# вопрос к зрителю в описании: комментарии — сильный сигнал для рекомендаций
QUESTIONS = [
    "А что бы сделал ты на месте героя? Пиши в комментариях 👇",
    "Как думаешь, что будет дальше? Угадаешь — напиши в комментариях 👇",
    "Кому из героев ты веришь? Пиши в комментариях 👇",
]


def winter_look(video):
    """Январь 2027 (season.json): холодные цвета. Снег и сугробы на улице рисует render2 сам."""
    import winter_fx
    if winter_fx.active():
        winter_fx.apply_in_place(video, snow=False, frost=False)


def winter_test(a, st):
    """Проверка зимнего сезона: новый зимний сериал, только часть 1, без публикации.
    Состояние канала не меняется; видео и meta.json — в out/ (как у спецвыпуска на проверку)."""
    from competitors import load_config
    cfg = load_config()
    theme = story.pick_theme(st.get("themes") or [])
    s = story.generate_series(st.get("history", []), int(os.environ.get("PARTS_PER_SERIES", "6")), "",
                              cfg.get("universe_city", "Тихоморск"), theme=theme)
    s = story.refine_series(s)
    s["theme"] = theme
    story.make_titles(s)
    s["style"] = 2
    part = s["parts"][0]
    story.punch_up_hook(s, part)
    print(f"«{s['series_title']}» — часть 1: {part.get('yt_title') or part['title']}")
    work = os.path.join(a.out, "work")
    shutil.rmtree(work, ignore_errors=True)
    wav, mix_wav, lines, dur = synth_part(part, s["characters"], s["hero"], work, seed=len(st.get("history", [])))
    os.makedirs(a.out, exist_ok=True)
    video = os.path.join(a.out, "special.mp4")
    render2.render_part(s, 0, wav, mix_wav, lines, dur, video)
    winter_look(video)
    title = (part.get("yt_title") or s["series_title"])[:90] + " #shorts"
    meta = {"title": title, "series_title": s["series_title"], "seconds": round(dur, 1), "file": "special.mp4",
            "theme": theme, "lines": [l["text"] for sc in part["scenes"] for l in sc["lines"]]}
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"Зимняя проверка готова: {video} ({dur:.1f} c), на YouTube не загружено.")


def special(a, st):
    """Ручной спецвыпуск: одна законченная серия на тему владельца (поле special при запуске).

    Сериал и номер части не трогает. --dry-run: только собрать (видео и meta.json в out/),
    иначе публикует сразу.
    """
    from competitors import load_config
    cfg = load_config()
    topic = a.special.strip()
    print("Спецвыпуск на тему:", topic)
    custom = story.special_theme(topic)
    s = story.generate_series(st.get("history", []), 1, "", cfg.get("universe_city", "Тихоморск"), custom=custom)
    s["custom_theme"] = custom
    s = story.refine_series(s)
    s["custom_theme"] = custom
    story.make_titles(s)
    s["badge"] = "СПЕЦВЫПУСК"
    s["snow"] = any(w in topic.lower() for w in ("нов", "мороз", "зим", "снег", "ёлк", "елк"))
    part = s["parts"][0]
    story.punch_up_hook(s, part)
    print(f"«{s['series_title']}»: {part.get('yt_title') or part['title']}")
    work = os.path.join(a.out, "work")
    shutil.rmtree(work, ignore_errors=True)
    wav, mix_wav, lines, dur = synth_part(part, s["characters"], s["hero"], work, seed=len(st.get("history", [])))
    os.makedirs(a.out, exist_ok=True)
    video = os.path.join(a.out, "special.mp4")
    render2.render_part(s, 0, wav, mix_wav, lines, dur, video)
    winter_look(video)
    print(f"Видео готово: {video} ({dur:.1f} c)")
    title = (part.get("yt_title") or s["series_title"])[:90] + " #shorts"
    desc = (f"«{s['series_title']}» — спецвыпуск.\n\n"
            + QUESTIONS[0] + "\n\n" + cfg.get("description_footer", "") + "\n\n"
            + "#shorts #история #мультик #анимация #чтоесли")
    tags = ["история", "мультик", "анимация", "shorts", "что если", s["series_title"]]
    meta = {"title": title, "description": desc, "tags": tags, "series_title": s["series_title"],
            "seconds": round(dur, 1), "file": "special.mp4",
            "lines": [l["text"] for sc in part["scenes"] for l in sc["lines"]]}
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    if a.dry_run:
        print("Только собрано, на YouTube не загружено.")
        return
    from upload import upload
    vid = upload(video, title, desc, tags)
    print("Опубликовано: https://youtube.com/shorts/" + vid)
    record_special(st, vid, meta)


def record_special(st, vid, meta):
    # отдельно от uploads: иначе следующий автозапуск решит, что часть уже вышла, и пропустит её
    st.setdefault("specials", []).append({"id": vid, "title": meta["title"], "time": int(time.time())})
    st["history"].append(meta["series_title"])
    save_state(st)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--style", type=int, default=0, help="принудительно стиль 1 или 2")
    ap.add_argument("--preview", action="store_true",
                    help="загрузить как скрытое видео по ссылке и не двигать номер части")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    ap.add_argument("--special", default=os.environ.get("SPECIAL_TOPIC", ""), help="ручной спецвыпуск: одна серия на эту тему")
    a = ap.parse_args()

    st = load_state()
    if os.environ.get("WINTER_TEST") == "true":
        return winter_test(a, st)
    if a.special.strip():
        return special(a, st)
    # Страховка: запуск идёт и от cron-job.org (AUTO_RUN), и от расписания GitHub, плюс запасные через ~25 минут.
    # Если основной уже опубликовал часть недавно, запасной ничего не делает.
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        # Встроенный cron GitHub срабатывает с опозданием на часы и даёт лишние выпуски.
        # Расписание ведёт cron-job.org (workflow_dispatch с auto=true).
        print("Запуск по cron GitHub пропущен — расписание ведёт cron-job.org.")
        if pending_work(st):
            process_films(st)
            save_state(st)
        return
    auto = os.environ.get("AUTO_RUN") == "true"
    if auto and st.get("uploads"):
        ago = time.time() - st["uploads"][-1]["time"]
        if ago < 30 * 60:
            print(f"Часть уже вышла {ago / 60:.0f} мин назад — запасной запуск не нужен.")
            return
    parts_n = int(os.environ.get("PARTS_PER_SERIES", "6"))
    if a.sample:
        with open(os.path.join(ROOT, "sample_series.json"), encoding="utf-8") as f:
            st = {"series": story.validate(json.load(f)), "next_part": 0, "history": [], "uploads": []}
    if not st["series"] or st["next_part"] >= len(st["series"]["parts"]):
        print("Пишу новый сериал…")
        from competitors import as_text, load_config, own_as_text, own_stats, top_videos
        cfg = load_config()
        comp = as_text(top_videos())                                  # навык 1: разбор конкурентов
        own = own_as_text(own_stats(st.get("uploads")))                # учимся на своих просмотрах
        if own:
            comp = (comp + "\n\n" + own).strip()
        # темы по очереди (школа, любовь, семья, деньги, юмор); прошлые сериалы были про школу
        recent = st.get("themes") or (["school"] if st.get("history") else [])
        theme = st.pop("next_theme", None) or story.pick_theme(recent)   # next_theme — заказ на один сериал
        st["series"] = story.generate_series(st["history"], parts_n, comp, cfg.get("universe_city", "Тихоморск"),
                                             theme=theme)
        st["series"] = story.refine_series(st["series"])               # навык 2: редактор
        st["series"]["theme"] = theme
        st["themes"] = (recent + [theme])[-20:]
        story.make_titles(st["series"], comp)                          # навык 3: названия
        st["series"]["style"] = 2          # новые сериалы — живая анимация (render2)
        st["series"]["store_tag"] = f"s{len(st['history']) + 1}"
        st["next_part"] = 0
        st["history"].append(st["series"]["series_title"])
        if not a.dry_run:
            save_state(st)

    s = st["series"]
    i = st["next_part"]
    part = s["parts"][i]
    n = len(s["parts"])
    print(f"«{s['series_title']}» — часть {i + 1}/{n}: {part['title']}")

    if not part.get("yt_title"):                                       # названия не сгенерировались — пробуем ещё раз
        story.make_titles(s)
    story.punch_up_hook(s, part)
    story.add_recap(s, i)
    work = os.path.join(a.out, "work")
    shutil.rmtree(work, ignore_errors=True)
    from tts import SkipPart
    try:
        wav, mix_wav, lines, dur = synth_part(part, s["characters"], s["hero"], work, seed=i + len(st["history"]))
    except SkipPart as e:
        print("Пропуск:", e)
        return
    os.makedirs(a.out, exist_ok=True)
    video = os.path.join(a.out, f"part_{i + 1}.mp4")
    t0 = time.time()
    style = a.style or s.get("style", 1)
    (render2.render_part if style >= 2 else render_part)(s, i, wav, mix_wav, lines, dur, video)
    winter_look(video)
    print(f"Видео готово: {video} ({dur:.1f} c, рендер {time.time() - t0:.0f} c)")

    if a.dry_run:
        return
    if a.preview:
        os.environ["YT_PRIVACY"] = "unlisted"
    from upload import upload
    from competitors import load_config
    from upload import add_to_playlist, ensure_playlist
    cfg = load_config()
    label = "ФИНАЛ" if i + 1 == n else f"Часть {i + 1}"
    if part.get("yt_title"):                                           # навык 3
        title = part["yt_title"]                                   # номер части — только в описании
    else:
        title = f"{s['series_title']} {part['title']}" if s['series_title'].endswith("?") else f"{part['title']} | {s['series_title']}"
    if len(title) > 90:
        title = title[:90].rsplit(" ", 1)[0]
    title += " #shorts"
    if a.preview:
        title = "[ТЕСТ] " + title
    had_playlist = bool(s.get("playlist_id"))
    playlist = None if a.preview else ensure_playlist(s)               # навык 6
    if playlist and not had_playlist:                                  # добавляем уже вышедшие части сериала
        for u in st["uploads"]:
            if s["series_title"] in u["title"]:
                add_to_playlist(playlist, u["id"])
    desc = (f"«{s['series_title']}» — часть {i + 1} из {n}. {part['title']}.\n"
            + (f"Все серии по порядку: https://www.youtube.com/playlist?list={playlist}\n" if playlist else "")
            + ("\n" + QUESTIONS[(i + len(st["history"])) % len(QUESTIONS)] + "\n" if i + 1 < n else "\n")
            + "\n" + cfg.get("description_footer", "") + "\n\n"   # навык 4
            + "#shorts #история #мультик #анимация #сериал #чтоесли")
    vid = upload(video, title, desc, ["история", "мультик", "анимация", "сериал", "shorts", "что если",
                                      s["series_title"]])
    add_to_playlist(playlist, vid)
    print("Опубликовано: https://youtube.com/shorts/" + vid)
    if a.preview:
        print("Тестовый (скрытый) ролик, номер части не меняю.")
        return
    st["uploads"].append({"id": vid, "title": title, "time": int(time.time())})
    st["uploads"] = st["uploads"][-200:]
    st["next_part"] = i + 1
    save_state(st)
    if s.get("store_tag"):                                             # для полного фильма
        try:
            import store
            store.save_part(s["store_tag"], i, video)
            if i + 1 == n:
                film = {"tag": s["store_tag"], "title": s["series_title"], "n": n,
                        "parts": [p.get("yt_title") or p["title"] for p in s["parts"]],
                        "playlist_id": s.get("playlist_id")}
                try:                                                   # для обложки полного фильма
                    from thumb import cast_from_series
                    film["cast"] = cast_from_series(s)
                    film["thumb_text"] = story.thumb_text(s)
                except Exception as e:
                    print("Данные для обложки не сохранены:", repr(e)[:200])
                st.setdefault("films", []).append(film)
                save_state(st)
        except Exception as e:
            print("Сохранение для полного фильма не удалось:", repr(e)[:300])
    if pending_work(st):
        process_films(st)
        save_state(st)


if __name__ == "__main__":
    main()
