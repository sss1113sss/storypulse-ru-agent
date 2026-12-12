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


def _gemini_part(lines, by_id, hero):
    from story import _client
    client = _client()
    voices = _assign_gemini_voices(list(by_id.values()))
    models = _gemini_models(client)
    print("TTS модели:", models[:4], "голоса:", voices)
    delay = float(os.environ.get("GEMINI_TTS_DELAY", "4"))
    for model in models[:3]:
        out = []
        try:
            for i, ln in enumerate(lines):
                who = hero if ln["speaker"] == "narrator" else ln["speaker"]
                for attempt in range(3):
                    try:
                        pcm = _gemini_say(client, model, clean(ln["text"]), voices[who], ln.get("emotion"))
                        break
                    except Exception as e:
                        msg = repr(e)
                        if "RESOURCE_EXHAUSTED" in msg and ("per day" in msg.lower() or "PerDay" in msg):
                            raise                      # дневной лимит — сразу к следующей модели
                        if ("429" in msg or "RESOURCE_EXHAUSTED" in msg) and attempt < 2:
                            time.sleep(20 * (attempt + 1))
                            continue
                        raise
                pcm = _trim(pcm)
                # защита: если звука сильно больше, чем текста, модель прочитала лишнее
                expect = max(1.2, len(clean(ln["text"])) * 0.075)
                if len(pcm) / RATE > expect * 2.2 + 1.0:
                    raise RuntimeError(f"подозрительно длинная озвучка: {len(pcm) / RATE:.1f} c при ожидаемых {expect:.1f} c")
                out.append(pcm)
                if i + 1 < len(lines):
                    time.sleep(delay)
            print("Озвучка: Gemini", model)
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
        clips = _edge_part(lines, by_id, hero, workdir)

    lead = 0.15                      # голос начинается почти сразу — без тишины в начале
    chunks, t = [np.zeros(int(RATE * lead), np.int16)], lead
    for i, (ln, pcm) in enumerate(zip(lines, clips)):
        ln["start"] = t
        ln["end"] = t + len(pcm) / RATE
        chunks.append(pcm)
        gap = SCENE_GAP if i + 1 < len(lines) and lines[i + 1]["scene"] != ln["scene"] else GAP
        if i + 1 == len(lines):
            gap = 1.8                # хвост под «продолжение следует»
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
