"""Публикация на YouTube через YouTube Data API (OAuth refresh token)."""
import os

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def youtube():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(path, title, description, tags, publish_at=None):
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": "24",            # Entertainment
            "defaultLanguage": "ru",
            "defaultAudioLanguage": "ru",
        },
        "status": {
            "privacyStatus": "private" if publish_at else os.environ.get("YT_PRIVACY", "public"),
            "selfDeclaredMadeForKids": False,
        },
    }
    if publish_at:                     # отложенная публикация (ISO 8601, UTC)
        body["status"]["publishAt"] = publish_at
    req = youtube().videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
    )
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


# --------------------------------------------------------------------------- навык 6: плейлист на сериал

def ensure_playlist(series):
    """Создаёт плейлист сериала один раз. Нужен доступ youtube (не только upload) — иначе тихо пропускаем."""
    if series.get("playlist_id"):
        return series["playlist_id"]
    try:
        body = {"snippet": {"title": f"{series['series_title']} — все серии",
                            "description": f"Мультсериал «{series['series_title']}» по порядку, все части.",
                            "defaultLanguage": "ru"},
                "status": {"privacyStatus": "public"}}
        pl = youtube().playlists().insert(part="snippet,status", body=body).execute()
        series["playlist_id"] = pl["id"]
        print("Плейлист создан:", pl["id"])
        return pl["id"]
    except Exception as e:
        print("Плейлист пропущен (нужен расширенный доступ к каналу):", repr(e)[:150])
        return None


def add_to_playlist(playlist_id, video_id):
    if not playlist_id:
        return
    try:
        youtube().playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
        print("Добавлено в плейлист.")
    except Exception as e:
        print("Не удалось добавить в плейлист:", repr(e)[:150])
