"""Запустить ОДИН раз на своём компьютере, чтобы получить ключ доступа к каналу.

  pip install google-auth-oauthlib
  python get_token.py

Откроется браузер: войдите в Google-аккаунт НОВОГО канала и выберите этот канал.
Скрипт напечатает три значения для GitHub Secrets.
"""
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", ["https://www.googleapis.com/auth/youtube.upload"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nСкопируйте в GitHub → Settings → Secrets and variables → Actions:\n")
print("YT_CLIENT_ID     =", creds.client_id)
print("YT_CLIENT_SECRET =", creds.client_secret)
print("YT_REFRESH_TOKEN =", creds.refresh_token)
