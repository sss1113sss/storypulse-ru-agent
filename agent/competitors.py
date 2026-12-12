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
