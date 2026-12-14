import asyncio
import os
import subprocess
import tempfile
import time
import wave

DEFAULT_VOICE = "Puck"

EDGE_VOICE_MAP = {
    "Puck": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
    "Charon": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
    "Fenrir": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
    "Kore": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"],
    "Aoede": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"],
}


def _convert_to_pcm_wav(src_path: str, out_wav: str, tempo: float = 1.0) -> None:
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    cmd = ["ffmpeg", "-y", "-i", src_path]
    if abs(tempo - 1.0) > 0.01:
        cmd.extend(["-filter:a", f"atempo={tempo:.2f}"])
    cmd.extend(["-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", out_wav])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _write_raw_pcm_wav(pcm_bytes: bytes, out_wav: str, sample_rate: int = 24000) -> None:
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def _try_gemini_tts(text: str, out_wav: str, voice_name: str, style_instruction: str) -> bool:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False

    try:
        from google import genai
        from google.genai import types
    except Exception:
        return False

    client = genai.Client(api_key=api_key)
    prompt = f"{style_instruction}\n\n{text}" if style_instruction else text

    for attempt in range(3):
        try:
            # Pace requests gently to stay within free-tier RPM limits
            time.sleep(1.6 + attempt * 2.5)
            response = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=voice_name or DEFAULT_VOICE
                            )
                        )
                    ),
                ),
            )
            candidates = getattr(response, "candidates", None) or []
            for cand in candidates:
                parts = getattr(getattr(cand, "content", None), "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        raw = inline.data
                        mime = (getattr(inline, "mime_type", "") or "").lower()
                        if "pcm" in mime or "l16" in mime or mime == "":
                            _write_raw_pcm_wav(raw, out_wav, sample_rate=24000)
                        else:
                            with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tmp:
                                tmp.write(raw)
                                tmp_path = tmp.name
                            try:
                                _convert_to_pcm_wav(tmp_path, out_wav)
                            finally:
                                if os.path.exists(tmp_path):
                                    os.remove(tmp_path)
                        if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                            return True
        except Exception as exc:
            err_msg = str(exc)
            print(f"[tts_engine] Gemini TTS attempt {attempt + 1} failed: {err_msg[:160]}")
            if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                time.sleep(5.0 * (attempt + 1))
            else:
                break
    return False


async def _edge_save(text: str, voice: str, mp3_path: str) -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate="+2%")
    await communicate.save(mp3_path)


def _try_edge_tts(text: str, out_wav: str, voice_name: str) -> bool:
    voices = EDGE_VOICE_MAP.get(voice_name, ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"])
    for idx, edge_voice in enumerate(voices):
        for attempt in range(2):
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_mp3 = tmp.name
            try:
                time.sleep(0.8 + attempt * 1.5 + idx * 0.5)
                asyncio.run(_edge_save(text, edge_voice, tmp_mp3))
                if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 500:
                    _convert_to_pcm_wav(tmp_mp3, out_wav)
                    if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                        return True
            except Exception as exc:
                print(f"[tts_engine] Edge TTS ({edge_voice}) attempt {attempt + 1} failed: {str(exc)[:140]}")
            finally:
                if os.path.exists(tmp_mp3):
                    os.remove(tmp_mp3)
    return False


def _try_gtts(text: str, out_wav: str) -> bool:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp_mp3 = tmp.name
    try:
        from gtts import gTTS
        tts = gTTS(text=text, lang="hi", slow=False)
        tts.save(tmp_mp3)
        if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 500:
            _convert_to_pcm_wav(tmp_mp3, out_wav, tempo=1.08)
            if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                return True
    except Exception as exc:
        print(f"[tts_engine] gTTS fallback failed: {str(exc)[:140]}")
    finally:
        if os.path.exists(tmp_mp3):
            os.remove(tmp_mp3)
    return False


def generate_voiceover(
    text: str,
    out_wav: str,
    voice_name: str = DEFAULT_VOICE,
    style_instruction: str = "",
) -> str:
    clean_text = (text or "").strip()
    if not clean_text:
        _write_raw_pcm_wav(b"\x00\x00" * 24000, out_wav, sample_rate=24000)
        return out_wav

    if _try_gemini_tts(clean_text, out_wav, voice_name, style_instruction):
        return out_wav

    if _try_edge_tts(clean_text, out_wav, voice_name):
        return out_wav

    if _try_gtts(clean_text, out_wav):
        return out_wav

    # Last-resort silent buffer proportional to word count so long renders never abort
    words = max(1, len(clean_text.split()))
    est_samples = int(words * 0.42 * 24000)
    _write_raw_pcm_wav(b"\x00\x00" * est_samples, out_wav, sample_rate=24000)
    print("[tts_engine] Warning: all TTS providers failed for line; inserted timed silence.")
    return out_wav
