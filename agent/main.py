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


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"series": None, "next_part": 0, "history": [], "uploads": []}


def save_state(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--style", type=int, default=0, help="принудительно стиль 1 или 2")
    ap.add_argument("--preview", action="store_true",
                    help="загрузить как скрытое видео по ссылке и не двигать номер части")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    a = ap.parse_args()

    st = load_state()
    # Страховка: запуск идёт и от cron-job.org (AUTO_RUN), и от расписания GitHub, плюс запасные через ~25 минут.
    # Если основной уже опубликовал часть недавно, запасной ничего не делает.
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        # Встроенный cron GitHub срабатывает с опозданием на часы и даёт лишние выпуски.
        # Расписание ведёт cron-job.org (workflow_dispatch с auto=true).
        print("Запуск по cron GitHub пропущен — расписание ведёт cron-job.org.")
        return
    auto = os.environ.get("AUTO_RUN") == "true"
    if auto and st.get("uploads"):
        ago = time.time() - st["uploads"][-1]["time"]
        if ago < 50 * 60:
            print(f"Часть уже вышла {ago / 60:.0f} мин назад — запасной запуск не нужен.")
            return
    parts_n = int(os.environ.get("PARTS_PER_SERIES", "6"))
    if a.sample:
        with open(os.path.join(ROOT, "sample_series.json"), encoding="utf-8") as f:
            st = {"series": story.validate(json.load(f)), "next_part": 0, "history": [], "uploads": []}
    if not st["series"] or st["next_part"] >= len(st["series"]["parts"]):
        print("Пишу новый сериал…")
        from competitors import as_text, load_config, top_videos
        cfg = load_config()
        comp = as_text(top_videos())                                  # навык 1: разбор конкурентов
        st["series"] = story.generate_series(st["history"], parts_n, comp, cfg.get("universe_city", "Тихоморск"))
        st["series"] = story.refine_series(st["series"])               # навык 2: редактор
        story.make_titles(st["series"], comp)                          # навык 3: названия
        st["series"]["style"] = 2          # новые сериалы — живая анимация (render2)
        st["next_part"] = 0
        st["history"].append(st["series"]["series_title"])
        if not a.dry_run:
            save_state(st)

    s = st["series"]
    i = st["next_part"]
    part = s["parts"][i]
    n = len(s["parts"])
    print(f"«{s['series_title']}» — часть {i + 1}/{n}: {part['title']}")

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
        title = f"{s['series_title']} — {label}: {part['title']}"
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


if __name__ == "__main__":
    main()
