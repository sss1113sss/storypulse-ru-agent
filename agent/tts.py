"""Озвучка.

1) Gemini TTS — нейросетевые голоса с эмоциями (ключ GEMINI_API_KEY).
2) Если Gemini недоступен или кончился лимит — бесплатные голоса Microsoft (edge-tts).
Вся часть озвучивается одним способом, чтобы голоса не прыгали.
"""
import asyncio
import os
import subprocess
import time
import wave

import numpy as np

RATE = 44100


class SkipPart(Exception):
    """Озвучку сделать не удалось — лучше пропустить выпуск, чем выложить «робота»."""
GAP = 0.08          # пауза между репликами
SCENE_GAP = 0.22    # пауза при смене сцены

# голоса Gemini по полу и возрасту (несколько на выбор, чтобы персонажи не совпадали)
GEMINI_VOICES = {
    ("male", "kid"): ["Puck", "Fenrir"],
    ("male", "teen"): ["Puck", "Fenrir", "Zubenelgenubi"],
    ("male", "adult"): ["Orus", "Charon", "Iapetus", "Algenib"],
    ("male", "old"): ["Algenib", "Charon", "Gacrux"],
    ("female", "kid"): ["Leda", "Zephyr"],
    ("female", "teen"): ["Leda", "Zephyr", "Aoede"],
    ("female", "adult"): ["Kore", "Aoede", "Callirrhoe"],
    ("female", "old"): ["Gacrux", "Sulafat", "Kore"],
}

EMOTION_RU = {
    "neutral": "спокойно и увлечённо, как рассказчик интересной истории",
    "happy": "радостно, с улыбкой в голосе",
    "sad": "грустно, тихо, с горечью",
    "angry": "зло и резко",
    "scared": "испуганно, взволнованно, почти шёпотом",
    "surprised": "потрясённо, с сильным удивлением",
}

EDGE_VOICES = {
    "male": ("ru-RU-DmitryNeural", "+10%"),
    "female": ("ru-RU-SvetlanaNeural", "+10%"),
}


def clean(text):
    return text.replace("*", "")


def _resample(pcm, src_rate):
    if src_rate == RATE:
        return pcm
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(src_rate), "-ac", "1", "-i", "-",
                          "-ar", str(RATE), "-f", "s16le", "-"],
                         input=pcm.tobytes(), check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.int16)


def _trim(pcm, thr=300):
    """Обрезает тишину в начале и в конце реплики — так речь звучит бодрее."""
    idx = np.where(np.abs(pcm) > thr)[0]
    if len(idx) == 0:
        return pcm
    a = max(0, idx[0] - int(0.02 * RATE))
    b = min(len(pcm), idx[-1] + int(0.06 * RATE))
    return pcm[a:b]


# --------------------------------------------------------------------------- Gemini

def _gemini_models(client):
    wanted = os.environ.get("GEMINI_TTS_MODEL")
    names = []
    try:
        for m in client.models.list():
            name = (m.name or "").replace("models/", "")
            if "tts" in name.lower():
                names.append(name)
    except Exception as e:
        print("TTS: не удалось получить список моделей:", repr(e)[:150])

    def rank(n):
        lo = n.lower()
        return ("pro" in lo, "lite" in lo, "2.5" not in lo, n)   # проверенная 2.5 первой
    names.sort(key=rank)
    if wanted:
        names = [wanted] + [n for n in names if n != wanted]
    return names or ["gemini-2.5-flash-preview-tts"]


def _assign_gemini_voices(characters):
    used, out = set(), {}
    for ch in characters:
        pool = GEMINI_VOICES.get((ch.get("gender", "male"), ch.get("age", "adult")), ["Kore"])
        v = next((p for p in pool if p not in used), pool[0])
        used.add(v)
        out[ch["id"]] = v
    return out


def _gemini_say(client, model, text, voice, emotion):
    from google.genai import types
    if "2.5" in model:
        # модели 2.5 понимают указание стиля и не читают его вслух
        prompt = f"Прочитай по-русски {EMOTION_RU.get(emotion, EMOTION_RU['neutral'])}, живо и в хорошем темпе:\n{text}"
    else:
        # новые модели читают всё, что им дали, — отдаём только текст реплики
        prompt = text
    resp = client.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
        ),
    )
    part = resp.candidates[0].content.parts[0].inline_data
    mime = part.mime_type or ""
    rate = 24000
    if "rate=" in mime:
        rate = int(mime.split("rate=")[1].split(";")[0])
    pcm = np.frombuffer(part.data, np.int16)
    return _resample(pcm, rate)


def _split_by_pauses(pcm, texts):
    """Режет аудио с несколькими фразами на куски по самым длинным паузам рядом с ожидаемыми местами."""
    n = len(texts)
    if n == 1:
        return [_trim(pcm)]
    hop = int(0.01 * RATE)
    frames = len(pcm) // hop
    en = np.abs(pcm[: frames * hop].astype(np.float32)).reshape(frames, hop).mean(axis=1)
    quiet = en < max(120.0, np.percentile(en, 60) * 0.12)
    # список пауз: (начало, конец) в кадрах по 10 мс
    gaps, i = [], 0
    while i < frames:
        if quiet[i]:
            j = i
            while j < frames and quiet[j]:
                j += 1
            if j - i >= 12:
                gaps.append((i, j))
            i = j
        else:
            i += 1
    voiced = np.where(~quiet)[0]
    if len(voiced) == 0:
        raise RuntimeError("пустая озвучка")
    a0, a1 = voiced[0], voiced[-1]
    lens = np.array([len(t) + 4 for t in texts], dtype=float)
    cum = np.cumsum(lens)[:-1] / lens.sum()
    cuts, used = [], set()
    for k, c in enumerate(cum):
        exp = a0 + c * (a1 - a0)
        win = (a1 - a0) * lens[k] / lens.sum() * 0.6 + 40
        cand = [(g1 - g0, gi) for gi, (g0, g1) in enumerate(gaps)
                if gi not in used and abs((g0 + g1) / 2 - exp) < win and (not cuts or g0 > cuts[-1])]
        if not cand:
            raise RuntimeError("не нашёл паузу между фразами")
        _, gi = max(cand)
        used.add(gi)
        cuts.append((gaps[gi][0] + gaps[gi][1]) // 2)
    pieces, prev = [], 0
    for c in cuts + [frames]:
        pieces.append(_trim(pcm[prev * hop: c * hop]))
        prev = c
    return pieces


def _gemini_batch(client, model, texts, voice, emotions):
    """Одна просьба на персонажа: все его фразы с паузами между ними."""
    joined = "\n\n".join(texts)
    if "2.5" in model:
        moods = ", ".join(sorted({EMOTION_RU.get(e, EMOTION_RU["neutral"]).split(",")[0] for e in emotions}))
        prompt = ("Прочитай по-русски живо, эмоционально и в хорошем темпе. Это реплики героя мультфильма; "
                  f"настроение по ходу: {moods}. Между фразами делай паузу в одну секунду.\n\n{joined}")
    else:
        prompt = "\n\n...\n\n".join(texts)
    from google.genai import types
    resp = client.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
        ),
    )
    part = resp.candidates[0].content.parts[0].inline_data
    mime = part.mime_type or ""
    rate = int(mime.split("rate=")[1].split(";")[0]) if "rate=" in mime else 24000
    return _resample(np.frombuffer(part.data, np.int16), rate)


def _gemini_part(lines, by_id, hero):
    from story import _client
    client = _client()
    voices = _assign_gemini_voices(list(by_id.values()))
    models = _gemini_models(client)
    print("TTS модели:", models[:4], "голоса:", voices)
    # группируем реплики по тому, кто говорит
    groups = {}
    for i, ln in enumerate(lines):
        who = hero if ln["speaker"] == "narrator" else ln["speaker"]
        groups.setdefault(who, []).append(i)
    for model in models[:3]:
        try:
            out = [None] * len(lines)
            for who, idx in groups.items():
                texts = [clean(lines[i]["text"]) for i in idx]
                emos = [lines[i].get("emotion", "neutral") for i in idx]
                pieces = None
                for attempt in range(2):
                    try:
                        pcm = _gemini_batch(client, model, texts, voices[who], emos)
                        expect = sum(max(1.0, len(t) * 0.075) for t in texts) + 1.0 * len(texts)
                        if len(pcm) / RATE > expect * 2.0 + 2:
                            raise RuntimeError(f"подозрительно длинная озвучка {len(pcm) / RATE:.0f} c")
                        pieces = _split_by_pauses(pcm, texts)
                        break
                    except Exception as e:
                        msg = repr(e)
                        if "RESOURCE_EXHAUSTED" in msg or attempt == 1:
                            raise
                        print("TTS повтор:", msg[:150])
                        time.sleep(5)
                for i, p in zip(idx, pieces):
                    out[i] = p
                time.sleep(2)
            print("Озвучка: Gemini", model, f"({len(groups)} запроса)")
            return out
        except Exception as e:
            print(f"TTS {model} не сработал:", repr(e)[:200])
    return None


# --------------------------------------------------------------------------- edge-tts

async def _edge_say(text, voice, rate, out_mp3):
    import edge_tts
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(out_mp3)
            return
        except Exception as e:
            print("edge-tts повтор:", e)
            await asyncio.sleep(2 + attempt * 3)
    raise RuntimeError("edge-tts не отвечает")


def _edge_part(lines, by_id, hero, workdir):
    out = []
    for i, ln in enumerate(lines):
        who = by_id[hero] if ln["speaker"] == "narrator" else by_id[ln["speaker"]]
        voice, rate = EDGE_VOICES.get(who.get("gender", "male"), EDGE_VOICES["male"])
        mp3 = os.path.join(workdir, f"l{i}.mp3")
        asyncio.run(_edge_say(clean(ln["text"]), voice, rate, mp3))
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp3, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                             check=True, capture_output=True).stdout
        out.append(_trim(np.frombuffer(raw, np.int16)))
    print("Озвучка: edge-tts")
    return out


def _fake_part(lines):
    out = []
    for ln in lines:
        dur = max(1.0, len(clean(ln["text"])) * 0.06)
        t = np.arange(int(RATE * dur)) / RATE
        env = (np.sin(2 * np.pi * 4 * t) > -0.2).astype(float) * 0.3
        out.append((np.sin(2 * np.pi * 180 * t) * env * 32767 * 0.3).astype(np.int16))
    return out


# --------------------------------------------------------------------------- сборка

def synth_part(part, characters, hero, workdir, seed=0):
    """Возвращает (wav с голосом, музыкой и эффектами, реплики с таймингом, длительность)."""
    from sfx import mix
    by_id = {c["id"]: c for c in characters}
    lines = []
    for si, sc in enumerate(part["scenes"]):
        for ln in sc["lines"]:
            lines.append(dict(ln, scene=si))
    os.makedirs(workdir, exist_ok=True)

    clips = None
    if os.environ.get("FAKE_TTS"):
        clips = _fake_part(lines)
    elif os.environ.get("TTS_ENGINE", "gemini") == "gemini" and os.environ.get("GEMINI_API_KEY"):
        clips = _gemini_part(lines, by_id, hero)
    if clips is None:
        if os.environ.get("TTS_ALLOW_EDGE") != "1":
            raise SkipPart("нейросетевая озвучка сейчас недоступна — выпуск переносится на следующий запуск")
        clips = _edge_part(lines, by_id, hero, workdir)

    lead = 0.15                      # голос начинается почти сразу — без тишины в начале
    chunks, t = [np.zeros(int(RATE * lead), np.int16)], lead
    for i, (ln, pcm) in enumerate(zip(lines, clips)):
        ln["start"] = t
        ln["end"] = t + len(pcm) / RATE
        chunks.append(pcm)
        gap = SCENE_GAP if i + 1 < len(lines) and lines[i + 1]["scene"] != ln["scene"] else GAP
        if i + 1 == len(lines):
            gap = 1.3                # короткий хвост под «продолжение следует» (меньше потерь удержания)
        chunks.append(np.zeros(int(RATE * gap), np.int16))
        t = ln["end"] + gap
    voice = np.concatenate(chunks)
    duration = len(voice) / RATE
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    final = mix(voice, lines, duration, seed, root)

    out = os.path.join(workdir, "voice.wav")         # только голос — для движения рта
    _write(out, voice)
    full = os.path.join(workdir, "mix.wav")           # голос + музыка + эффекты
    _write(full, final)
    return out, full, lines, duration


def _write(path, pcm):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def loudness(wav_path, fps):
    with wave.open(wav_path) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    hop = RATE // fps
    n = len(pcm) // hop
    rms = np.sqrt((pcm[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    return rms / (rms.max() + 1e-6)
