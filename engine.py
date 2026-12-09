"""Local engine and opt-in remote transcription; Python 3.10+, no dependencies."""
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import uuid
import wave

ROOT = Path(__file__).resolve().parent
OFFLINE = ROOT / ".offline"
MAX_WAV = 40 * 1024 * 1024
MAX_UPLOAD = 24 * 1024 * 1024
LANGUAGES = {"auto", "en", "yo", "ha", "fr", "es", "ar", "pt", "sw", "de"}
RUNNING = threading.BoundedSemaphore(1)

class WordstreamError(Exception):
    pass

def executable():
    source = os.environ.get("WORDSTREAM_WHISPER")
    if source:
        return Path(source).expanduser().resolve() if Path(source).expanduser().is_file() else None
    name = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
    local = OFFLINE / "bin" / name
    if local.is_file():
        return local
    found = shutil.which("whisper-cli")
    return Path(found).resolve() if found else None

def model():
    raw = os.environ.get("WORDSTREAM_MODEL")
    filename = Path(raw).expanduser().resolve() if raw else OFFLINE / "ggml-base-q5_1.bin"
    return filename if filename.is_file() and filename.stat().st_size > 5_000_000 else None

def pcm_duration(data):
    if len(data) > MAX_WAV:
        raise WordstreamError("Audio is too large for local transcription.")
    try:
        with wave.open(io.BytesIO(data), "rb") as payload:
            if payload.getparams()[:3] != (1, 2, 16000):
                raise WordstreamError("Local transcription needs mono 16-bit 16 kHz PCM WAV.")
            frames = payload.getnframes()
            if not 0 < frames <= 19_200_000 or len(payload.readframes(frames)) != frames * 2:
                raise WordstreamError("Choose a complete, nonempty WAV no longer than 20 minutes.")
            return frames / 16000
    except (EOFError, wave.Error) as exc:
        raise WordstreamError("Could not read this PCM WAV.") from exc

def clean_result(payload, duration=None, native=False):
    items = payload.get("transcription" if native else "segments")
    if not isinstance(items, list):
        raise WordstreamError("Speech engine returned an unexpected result.")
    chunks = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        try:
            if native:
                a, b = [float(item["offsets"][x]) / 1000 for x in ("from", "to")]
            else:
                a, b = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        text = item["text"].strip()
        if not text or not 0 <= a < b < 7200:
            continue
        if isinstance(duration, (float,int)):
            b = min(b, duration)
        if a < b:
            chunks.append({"timestamp":[a,b], "text":text})
    text = payload.get("text")
    if not isinstance(text,str):
        text = " ".join(c["text"] for c in chunks)
    return {"text":text.strip(),"chunks":chunks}

def local_transcribe(data, language="auto"):
    if language not in LANGUAGES:
        raise WordstreamError("Unsupported language choice.")
    duration = pcm_duration(data)
    cli, mdl = executable(), model()
    if not cli or not mdl:
        raise WordstreamError("The offline engine is not set up. Run setup_offline.py first.")
    if not RUNNING.acquire(blocking=False):
        raise WordstreamError("A local job is already running. Try again when it finishes.")
    try:
        with tempfile.TemporaryDirectory(prefix="wordstream-") as directory:
            folder = Path(directory)
            wav, output = folder / "audio.wav", folder / "result"
            wav.write_bytes(data)
            args = [str(cli), "-m", str(mdl), "-f", str(wav), "-l", language,
                    "-t", str(min(4, max(1, os.cpu_count() or 1))), "-ng", "-oj", "-of", str(output)]
            try:
                proc = subprocess.run(args, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, timeout=1200, check=False)
                result = output.with_suffix(".json")
                if proc.returncode or not result.is_file() or result.stat().st_size > 8 * 1024 * 1024:
                    raise WordstreamError("Whisper.cpp failed. Check its installation and model.")
                return clean_result(json.loads(result.read_text(encoding="utf-8")), duration, native=True)
            except subprocess.TimeoutExpired as exc:
                raise WordstreamError("Offline transcription timed out. Split this clip and try again.") from exc
            except (OSError,ValueError) as exc:
                raise WordstreamError("Whisper.cpp did not run or return valid results.") from exc
    finally:
        RUNNING.release()

def api_key_valid(key):
    return isinstance(key,str) and 10<=len(key)<=600 and key.isascii() and all(33<=ord(x)<=126 for x in key)

def openai_transcribe(data, key, language="auto"):
    if not api_key_valid(key):
        raise WordstreamError("Enter a valid provider API key.")
    if language not in LANGUAGES:
        raise WordstreamError("Unsupported language choice.")
    if not 0 < len(data) <= MAX_UPLOAD:
        raise WordstreamError("The provider upload limit in this app is 24 MiB.")
    duration = pcm_duration(data)
    boundary = "ntk-" + uuid.uuid4().hex
    def field(name,value):
        return f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    parts = [field("model","whisper-1"), field("response_format","verbose_json"), field("timestamp_granularities[]","segment")]
    if language != "auto":
        parts.append(field("language",language))
    parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(), data, f"\r\n--{boundary}--\r\n".encode()])
    conn = http.client.HTTPSConnection("api.openai.com", context=ssl.create_default_context(), timeout=180)
    try:
        conn.request("POST","/v1/audio/transcriptions",b"".join(parts),{
            "Authorization":"Bearer "+key, "Content-Type":"multipart/form-data; boundary="+boundary,
        })
        response = conn.getresponse()
        if response.status != 200:
            raise WordstreamError(f"Provider returned HTTP {response.status}. Check your key, limits and account settings.")
        if (result := response.read(8*1024*1024+1)) and len(result) <= 8*1024*1024:
            return clean_result(json.loads(result), duration)
        raise WordstreamError("Provider returned an empty or oversized response.")
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise WordstreamError("Could not obtain a valid response from the provider.") from exc
    finally:
        conn.close()
