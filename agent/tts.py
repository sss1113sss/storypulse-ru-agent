"""Озвучка: бесплатные русские голоса Microsoft Edge (edge-tts), без ключей и лимитов."""
import asyncio
import os
import subprocess
import wave

import numpy as np

RATE = 44100
GAP = 0.18  # пауза между репликами, сек

# голос + высота/скорость по возрасту и полу
VOICES = {
    ("male", "kid"): ("ru-RU-DmitryNeural", "+35Hz", "+6%"),
    ("male", "teen"): ("ru-RU-DmitryNeural", "+15Hz", "+6%"),
    ("male", "adult"): ("ru-RU-DmitryNeural", "+0Hz", "+3%"),
    ("male", "old"): ("ru-RU-DmitryNeural", "-12Hz", "-6%"),
    ("female", "kid"): ("ru-RU-SvetlanaNeural", "+30Hz", "+6%"),
    ("female", "teen"): ("ru-RU-SvetlanaNeural", "+12Hz", "+6%"),
    ("female", "adult"): ("ru-RU-SvetlanaNeural", "+0Hz", "+3%"),
    ("female", "old"): ("ru-RU-SvetlanaNeural", "-15Hz", "-8%"),
}


def voice_for(ch):
    return VOICES.get((ch.get("gender", "male"), ch.get("age", "adult")), VOICES[("male", "adult")])


def clean(text):
    return text.replace("*", "")


async def _say(text, voice, pitch, rate, out_mp3):
    import edge_tts
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, voice, pitch=pitch, rate=rate).save(out_mp3)
            return
        except Exception as e:
            print("edge-tts повтор:", e)
            await asyncio.sleep(2 + attempt * 3)
    raise RuntimeError("edge-tts не отвечает")


def _to_pcm(mp3):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp3, "-ac", "1", "-ar", str(RATE),
                          "-f", "s16le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16)


def synth_part(part, characters, hero, workdir):
    """Возвращает (путь к wav, список реплик с start/end и сценой)."""
    by_id = {c["id"]: c for c in characters}
    lines = []
    for si, sc in enumerate(part["scenes"]):
        for ln in sc["lines"]:
            lines.append(dict(ln, scene=si))
    os.makedirs(workdir, exist_ok=True)
    chunks, t = [np.zeros(int(RATE * 0.25), np.int16)], 0.25
    for i, ln in enumerate(lines):
        who = by_id[hero] if ln["speaker"] == "narrator" else by_id[ln["speaker"]]
        voice, pitch, rate = voice_for(who)
        mp3 = os.path.join(workdir, f"l{i}.mp3")
        if os.environ.get("FAKE_TTS"):
            pcm = _fake_voice(clean(ln["text"]))
        else:
            asyncio.run(_say(clean(ln["text"]), voice, pitch, rate, mp3))
            pcm = _to_pcm(mp3)
        ln["start"] = t
        ln["end"] = t + len(pcm) / RATE
        chunks.append(pcm)
        gap = GAP * (2.2 if i + 1 < len(lines) and lines[i + 1]["scene"] != ln["scene"] else 1)
        chunks.append(np.zeros(int(RATE * gap), np.int16))
        t = ln["end"] + gap
    chunks.append(np.zeros(int(RATE * 1.6), np.int16))  # хвост под «продолжение следует»
    pcm = np.concatenate(chunks)
    out = os.path.join(workdir, "voice.wav")
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return out, lines, len(pcm) / RATE


def _fake_voice(text):
    """Для офлайн-теста: «бормотание» нужной длины вместо настоящего голоса."""
    dur = max(1.0, len(text) * 0.065)
    t = np.arange(int(RATE * dur)) / RATE
    env = (np.sin(2 * np.pi * 4 * t) > -0.2).astype(float) * 0.3
    return (np.sin(2 * np.pi * 180 * t) * env * 32767 * 0.3).astype(np.int16)


def loudness(wav_path, fps):
    with wave.open(wav_path) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    hop = RATE // fps
    n = len(pcm) // hop
    rms = np.sqrt((pcm[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    return rms / (rms.max() + 1e-6)
