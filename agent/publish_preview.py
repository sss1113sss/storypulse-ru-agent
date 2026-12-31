"""Публикует спецвыпуск, проверенный в ветке preview/latest, ровно тот же файл.

Ручной запуск со special + special_check собирает ролик и кладёт его с meta.json в preview/latest.
Владелец посмотрел, понравился — workflow «Опубликовать проверенный спецвыпуск» запускает этот скрипт.
  python agent/publish_preview.py <папка с special.mp4 и meta.json>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from upload import upload  # noqa: E402

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state.json")


def main():
    folder = sys.argv[1]
    with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    vid = upload(os.path.join(folder, meta.get("file") or "special.mp4"), meta["title"], meta["description"],
                 meta.get("tags", []))
    print("Опубликовано: https://youtube.com/shorts/" + vid)
    with open(STATE, encoding="utf-8") as f:
        st = json.load(f)
    import time
    # отдельно от uploads: иначе следующий автозапуск решит, что часть уже вышла, и пропустит её
    st.setdefault("specials", []).append({"id": vid, "title": meta["title"], "time": int(time.time())})
    st["history"].append(meta["series_title"])
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
