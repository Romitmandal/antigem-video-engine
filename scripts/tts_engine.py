import asyncio
import os
import random
import re
import subprocess
import tempfile
import time
import wave

DEFAULT_VOICE = "hi-IN-MadhurNeural"

VOICE_ALIASES = {
    "Puck": "hi-IN-MadhurNeural",
    "Charon": "hi-IN-MadhurNeural",
    "Fenrir": "hi-IN-MadhurNeural",
    "Kore": "hi-IN-SwaraNeural",
    "Aoede": "hi-IN-SwaraNeural",
    "madhur": "hi-IN-MadhurNeural",
    "swara": "hi-IN-SwaraNeural",
}

_HINDI_0_99 = [
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उन्यासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पचानवे", "छियानवे", "सत्तानवे", "अट्ठानवे", "निन्यानवे",
]


def _int_to_hindi(n: int) -> str:
    if n < 0:
        return "माइनस " + _int_to_hindi(-n)
    if n < 100:
        return _HINDI_0_99[n]
    # Natural Indian year reading for 1900–2099 (e.g., 1959 -> उन्नीस सौ उनसठ)
    if 1900 <= n <= 1999:
        rem = n % 100
        return "उन्नीस सौ" + (f" {_HINDI_0_99[rem]}" if rem else "")
    if 2000 <= n <= 2009:
        rem = n % 100
        return "दो हज़ार" + (f" {_HINDI_0_99[rem]}" if rem else "")
    if 2010 <= n <= 2099:
        rem = n % 100
        return f"दो हज़ार {_HINDI_0_99[rem]}"
    if n < 1000:
        h, rem = divmod(n, 100)
        return f"{_HINDI_0_99[h]} सौ" + (f" {_int_to_hindi(rem)}" if rem else "")
    if n < 100000:
        th, rem = divmod(n, 1000)
        return f"{_int_to_hindi(th)} हज़ार" + (f" {_int_to_hindi(rem)}" if rem else "")
    if n < 10000000:
        lk, rem = divmod(n, 100000)
        return f"{_int_to_hindi(lk)} लाख" + (f" {_int_to_hindi(rem)}" if rem else "")
    cr, rem = divmod(n, 10000000)
    return f"{_int_to_hindi(cr)} करोड़" + (f" {_int_to_hindi(rem)}" if rem else "")


def normalize_hindi_for_tts(text: str) -> str:
    """Convert ASCII/Devanagari numerals into natural spoken Hindi words for smooth TTS prosody."""
    dev_to_ascii = str.maketrans("०१२३४५६७८९", "0123456789")
    cleaned = text.translate(dev_to_ascii)

    def _replace_num(match: re.Match) -> str:
        raw = match.group(0)
        try:
            val = int(raw)
            if val <= 999999999:
                return _int_to_hindi(val)
        except ValueError:
            pass
        return raw

    cleaned = re.sub(r"\b\d+\b", _replace_num, cleaned)
    cleaned = cleaned.replace("किमी", "किलोमीटर")
    return cleaned


def resolve_edge_voice(voice_name: str) -> str:
    v = (voice_name or "").strip()
    if v.startswith("hi-IN-"):
        return v
    return VOICE_ALIASES.get(v, DEFAULT_VOICE)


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


async def _edge_save(text: str, voice: str, mp3_path: str, rate: str = "-2%", pitch: str = "-2Hz") -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await communicate.save(mp3_path)


def _try_edge_tts(text: str, out_wav: str, primary_voice: str) -> bool:
    # Keep a single consistent voice across all scenes; only switch voice on final fallback attempt
    alt_voice = "hi-IN-SwaraNeural" if primary_voice == "hi-IN-MadhurNeural" else "hi-IN-MadhurNeural"
    attempts = [
        (primary_voice, 0.35),
        (primary_voice, 1.20),
        (primary_voice, 2.50),
        (alt_voice, 1.50),
    ]
    for idx, (voice, base_delay) in enumerate(attempts):
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_mp3 = tmp.name
        try:
            time.sleep(base_delay + random.uniform(0.05, 0.25))
            pitch = "-2Hz" if "Madhur" in voice else "+0Hz"
            asyncio.run(_edge_save(text, voice, tmp_mp3, rate="-2%", pitch=pitch))
            if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 500:
                _convert_to_pcm_wav(tmp_mp3, out_wav)
                if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                    return True
        except Exception as exc:
            print(f"[tts_engine] Edge TTS ({voice}) try {idx + 1} failed: {str(exc)[:140]}")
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
            _convert_to_pcm_wav(tmp_mp3, out_wav, tempo=1.06)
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

    spoken_text = normalize_hindi_for_tts(clean_text)
    primary_voice = resolve_edge_voice(voice_name)

    if _try_edge_tts(spoken_text, out_wav, primary_voice):
        return out_wav

    if _try_gtts(spoken_text, out_wav):
        return out_wav

    words = max(1, len(clean_text.split()))
    est_samples = int(words * 0.42 * 24000)
    _write_raw_pcm_wav(b"\x00\x00" * est_samples, out_wav, sample_rate=24000)
    print("[tts_engine] Warning: all TTS providers failed for line; inserted timed silence.")
    return out_wav
