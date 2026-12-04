"""edge-tts Hindi narration, one mp3 per scene, with word timing when the service provides it."""
import asyncio
import os
import subprocess
import time

import base64
import requests

import edge_tts


async def _run(text, voice, rate, out):
    try:
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        com = edge_tts.Communicate(text, voice, rate=rate)
    events = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                off, dur = ch["offset"] / 1e7, ch["duration"] / 1e7
                events.append((ch.get("text", ""), off, off + dur))
    return events


def synth(text, voice, rate, out, tries=5):
    last = None
    for i in range(tries):
        try:
            ev = asyncio.run(_run(text, voice, rate, out))
            if os.path.exists(out) and os.path.getsize(out) > 2000:
                return ev
            last = "empty audio"
        except Exception as e:  # noqa: BLE001
            last = e
        print(f"  tts retry {i + 1}: {last}")
        time.sleep(3 * (i + 1))
    # last resort: Google Translate voice (no word timings, one voice; per-character pitch still applies)
    try:
        return synth_gtts(text, out, rate)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"TTS failed: {last}; gTTS: {e!r}")


def synth_gtts(text, out, rate="+0%"):
    from gtts import gTTS
    raw = out + ".gtts.mp3"
    gTTS(text=text, lang="hi").save(raw)
    try:
        pct = int(str(rate).replace("%", "").replace("+", "") or 0)
    except ValueError:
        pct = 0
    tempo = max(1.0, min(1.6, 1 + pct / 100))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af",
                    "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse"
                    + (f",atempo={tempo:.3f}" if tempo != 1.0 else ""), "-b:a", "128k", out], check=True)
    os.remove(raw)
    print("  (edge-tts unavailable, used gTTS for this line)")
    return []


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


GEMINI_SPEED = 1.0


def synth_gemini(text, voice, models, style, out, tries=4):
    """Gemini TTS (expressive). Returns [] (no word timings; timeline estimates them)."""
    key = os.environ["GEMINI_API_KEY"]
    body = {"contents": [{"parts": [{"text": f"{style}:\n\n{text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    last = None
    for i in range(tries):
        for m in models:
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                  headers={"x-goog-api-key": key}, json=body, timeout=240)
                if r.status_code == 200:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    b64 = next(p["inlineData"]["data"] for p in parts if "inlineData" in p)
                    pcm = base64.b64decode(b64)
                    if len(pcm) < 8000:
                        raise ValueError("audio too short")
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
                                    "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                                           "silenceremove=start_periods=1:start_threshold=-50dB,areverse"
                                           + (f",atempo={GEMINI_SPEED}" if GEMINI_SPEED != 1.0 else ""),
                                    "-b:a", "128k", out], input=pcm, check=True)
                    return []
                last = f"{m}: {r.status_code} {r.text[:160]}"
            except Exception as e:  # noqa: BLE001
                last = f"{m}: {e}"
        print(f"  gemini tts retry {i + 1}: {last}")
        time.sleep(12 * (i + 1))
    raise RuntimeError(f"Gemini TTS failed: {last}")


def shift(path, factor):
    """Change the pitch of a clip without changing its length (factor>1 = higher: child voice; <1 = lower: elder)."""
    if abs(factor - 1.0) < 0.01:
        return
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True, check=True)
    sr = int(r.stdout.strip() or 24000)
    tmp = path + ".pitch" + os.path.splitext(path)[1]
    # atempo only accepts 0.5-2.0, which covers our range
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-af",
                    f"asetrate={int(sr * factor)},aresample={sr},atempo={1 / factor:.4f}", tmp], check=True)
    os.replace(tmp, path)
