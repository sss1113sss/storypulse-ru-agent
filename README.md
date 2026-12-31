# Русский агент мультсериалов для YouTube Shorts

Агент сам придумывает сериал из 6 частей (Gemini), рисует 2D-персонажей и сцены,
озвучивает реплики русскими голосами, добавляет субтитры и публикует 3 части в день.
Всё работает бесплатно на GitHub Actions.

Один запуск = одна часть: «Часть 1/6» … «ФИНАЛ». Когда сериал закончился, пишется новый.

## Настройка (один раз, ~20 минут)

### 1. Google-аккаунт для нового канала
Войдите в аккаунт с Google AI Plus и создайте на YouTube новый канал.

### 2. Ключ Gemini (бесплатно)
https://aistudio.google.com/apikey → **Create API key** → скопируйте ключ.

### 3. Доступ к загрузке на YouTube
1. https://console.cloud.google.com → создайте проект (например, `storypulse-ru`).
2. **APIs & Services → Library** → включите **YouTube Data API v3**.
3. **OAuth consent screen**: тип *External*, заполните название и почту.
   Затем нажмите **Publish app** (статус *In production*).
   Если оставить *Testing*, ключ будет умирать каждые 7 дней.
4. **Credentials → Create credentials → OAuth client ID → Desktop app** → скачайте JSON,
   переименуйте в `client_secret.json` и положите рядом с `get_token.py`.
5. На компьютере:
   ```
   pip install google-auth-oauthlib
   python get_token.py
   ```
   Войдите в аккаунт нового канала, выберите канал, разрешите доступ
   (на экране «Google hasn't verified this app» нажмите *Advanced → Go to …*).
   Скрипт напечатает `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

### 4. Репозиторий на GitHub (можно в другом аккаунте)
1. Создайте новый репозиторий. **Public** — тогда минуты GitHub Actions бесплатны без лимита;
   секреты в публичном репозитории всё равно никто не видит.
2. Загрузите все файлы из этой папки (**Add file → Upload files**, перетащите содержимое папки
   вместе с папкой `.github`). Файл `client_secret.json` НЕ загружайте.
3. **Settings → Secrets and variables → Actions → New repository secret**:
   `GEMINI_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
4. **Settings → Actions → General → Workflow permissions → Read and write permissions**.

### 5. Проверка
**Actions → «Новая часть сериала» → Run workflow.**

### Ручной спецвыпуск на свою тему

**Actions → «Новая часть сериала» → Run workflow**, в поле **special** — тема одной законченной серии
(например «Дед Мороз опоздал на Новый год»). Сериал и номер части не меняются.
- Сразу на канал: больше ничего не отмечайте, ролик выйдет сразу после сборки (~10 минут).
- Сначала посмотреть: отметьте **special_check**. Ролик появится в ветке `preview/latest` (`special.mp4`).
  Понравился — **Actions → «Опубликовать проверенный спецвыпуск» → Run workflow**, в поле confirm `yes`.
Для первого раза можно на вкладке *Variables* создать `YT_PRIVACY` = `private`,
проверить видео, а потом удалить переменную.

## Настройки (Settings → Secrets and variables → Actions → Variables)
| Переменная | По умолчанию | Что делает |
|---|---|---|
| `PARTS_PER_SERIES` | 6 | частей в сериале |
| `THEME` | (пусто) | тема следующего сериала: `school`, `love`, `family`, `money` или `humor`. Пусто — темы идут по очереди, без повторов подряд |
| `YT_PRIVACY` | public | public / unlisted / private |
| `GEMINI_MODEL` | gemini-flash-latest | модель Gemini |

Расписание — в `.github/workflows/publish.yml` (сейчас 14:17, 19:47, 22:47 по Ташкенту).

## Длинные видео и обложки
После финала сериала агент склеивает все части в одно длинное видео 16:9 и выкладывает его
раз в 2 дня в 17:00 по Ташкенту (отложенная публикация).

Обложку 1280×720 агент рисует сам (`agent/thumb.py`): главный герой сериала крупно с испугом,
за ним злится соперник, лучи за головой, локация сериала и 1–3 слова крупным шрифтом
(текст придумывает Gemini, без него — ключевые слова из названия). Ставится через YouTube API —
для этого канал должен быть подтверждён по телефону (youtube.com/verify). Если YouTube откажет,
агент попробует ещё в следующие запуски (до 4 раз).

Для сериалов, которые закончились до появления обложек, герои и текст лежат в `thumbs/<тег>.json`.
Проверить обложку руками: `python agent/thumb.py thumbs/s9.json "ТЕКСТ" out.jpg`.

## Музыка
Положите 2–5 треков `.mp3` без авторских прав (например, из Фонотеки YouTube)
в `assets/music/` — агент будет тихо подкладывать их под голос.

## Локальная проверка без публикации
```
pip install -r requirements.txt
python agent/main.py --sample --dry-run    # готовый тестовый сценарий
python agent/main.py --dry-run             # новый сценарий из Gemini
```
Видео появится в папке `out/`.

## Файлы
- `agent/story.py` — сценарий через Gemini
- `agent/art.py` — персонажи и 12 локаций, нарисованы кодом
- `agent/tts.py` — озвучка (edge-tts, голоса Дмитрий и Светлана)
- `agent/render.py` — сборка кадра: заголовок, сцена, субтитры
- `agent/upload.py` — загрузка на YouTube
- `state.json` — текущий сериал и номер следующей части (создаётся сам)
