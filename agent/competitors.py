"""Навык 1: разбор конкурентов. Берёт самые просматриваемые свежие ролики каналов-ориентиров.

Нужен ключ YouTube Data API (только чтение): секрет YT_API_KEY.
Список каналов — config.json → "competitors" (handles вида @StoryPulse-r3f).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    p = os.path.join(ROOT, "config.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def top_videos(limit=20):
    """[{title, views, channel}] — лучшие ролики конкурентов, или [] если ключа нет/ошибка."""
    key = os.environ.get("YT_API_KEY")
    handles = load_config().get("competitors", [])
    if not key or not handles:
        return []
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=key, cache_discovery=False)
        found = []
        for h in handles:
            try:
                ch = yt.channels().list(part="contentDetails,snippet", forHandle=h.lstrip("@")).execute()
                if not ch.get("items"):
                    continue
                item = ch["items"][0]
                uploads = item["contentDetails"]["relatedPlaylists"]["uploads"]
                pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50).execute()
                ids = [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
                if not ids:
                    continue
                vs = yt.videos().list(part="snippet,statistics", id=",".join(ids)).execute()
                for v in vs.get("items", []):
                    found.append({
                        "title": v["snippet"]["title"],
                        "views": int(v.get("statistics", {}).get("viewCount", 0)),
                        "channel": item["snippet"]["title"],
                    })
            except Exception as e:
                print("Конкурент", h, "— ошибка:", repr(e)[:150])
        found.sort(key=lambda x: -x["views"])
        print(f"Конкуренты: {len(found)} роликов, лучшие:", [f"{v['title'][:40]} ({v['views']})" for v in found[:3]])
        return found[:limit]
    except Exception as e:
        print("Разбор конкурентов пропущен:", repr(e)[:200])
        return []


def as_text(videos):
    return "\n".join(f"- «{v['title']}» — {v['views']:,} просмотров".replace(",", " ") for v in videos)


def own_stats(uploads, min_age_hours=48):
    """Просмотры наших собственных роликов (старше 2 суток, чтобы сравнение было честным).
    [{title, views}] от лучших к худшим, или [] если ключа нет/ошибка."""
    import time
    key = os.environ.get("YT_API_KEY")
    now = time.time()
    ids = [u["id"] for u in uploads or [] if u.get("id") and now - u.get("time", now) > min_age_hours * 3600][-50:]
    if not key or not ids:
        return []
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=key, cache_discovery=False)
        vs = yt.videos().list(part="snippet,statistics", id=",".join(ids)).execute()
        out = [{"title": v["snippet"]["title"], "views": int(v.get("statistics", {}).get("viewCount", 0))}
               for v in vs.get("items", [])]
        out.sort(key=lambda x: -x["views"])
        if out:
            print("Наши ролики: лучший", out[0]["title"][:50], out[0]["views"], "| худший", out[-1]["title"][:50], out[-1]["views"])
        return out
    except Exception as e:
        print("Статистика своих роликов недоступна:", repr(e)[:200])
        return []


def own_as_text(stats, k=5):
    """Лучшие и худшие свои ролики — чтобы агент делал больше того, что зашло нашему зрителю."""
    if len(stats) < 4:
        return ""
    k = min(k, len(stats) // 2)
    best = "\n".join(f"- «{v['title']}» — {v['views']} просмотров" for v in stats[:k])
    worst = "\n".join(f"- «{v['title']}» — {v['views']} просмотров" for v in stats[-k:])
    return ("Наши собственные ролики. Лучше всего зашли нашему зрителю:\n" + best
            + "\nХуже всего (так НЕ делать — другие завязки и названия):\n" + worst
            + "\nДелай больше того, что объединяет лучшие: тип завязки, эмоция, формулировка названия.")
