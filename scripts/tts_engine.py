import asyncio
import json
import os
import random
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import wave

DEFAULT_VOICE = "hi-IN-MadhurNeural"
DEFAULT_VOICEBOX_ENDPOINT = "https://puyqu-34-125-241-92.run.pinggy-free.link/v1/audio/speech"

VOICE_ALIASES = {
    "Puck": "hi-IN-MadhurNeural",
    "Charon": "hi-IN-MadhurNeural",
    "Fenrir": "hi-IN-MadhurNeural",
    "Kore": "hi-IN-SwaraNeural",
    "Aoede": "hi-IN-SwaraNeural",
    "madhur": "hi-IN-MadhurNeural",
    "swara": "hi-IN-SwaraNeural",
}

HYBRID_EDGE_PROFILES = {
    "male_young": ("hi-IN-MadhurNeural", "+2%", "+4Hz"),
    "male_old": ("hi-IN-MadhurNeural", "-6%", "-6Hz"),
    "female_young": ("hi-IN-SwaraNeural", "+0%", "+2Hz"),
    "narrator_deep": ("hi-IN-MadhurNeural", "-4%", "-4Hz"),
    "villain_scary": ("hi-IN-MadhurNeural", "-3%", "-4Hz"),
}

VOICEBOX_PROFILE_SET = {
    "narrator_deep",
    "villain_scary",
    "male_young",
    "male_old",
    "female_young",
    "female_old",
    "Storyteller_Hindi_VD",
    "Narrator_Hindi",
}

_KOKORO_SERVER_FAILED = False
_VOICEBOX_DOWN_COUNT = 0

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


def resolve_edge_voice(voice_name: str) -> tuple[str, str, str]:
    v = (voice_name or "").strip()
    if v in HYBRID_EDGE_PROFILES:
        return HYBRID_EDGE_PROFILES[v]
    if v.startswith("hi-IN-"):
        pitch = "-2Hz" if "Madhur" in v else "+0Hz"
        return v, "-2%", pitch
    mapped = VOICE_ALIASES.get(v, DEFAULT_VOICE)
    pitch = "-2Hz" if "Madhur" in mapped else "+0Hz"
    return mapped, "-2%", pitch


def _convert_to_pcm_wav(src_path: str, out_wav: str, tempo: float = 1.0, extra_af: str = "") -> None:
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    cmd = ["ffmpeg", "-y", "-i", src_path]
    filters = []
    if abs(tempo - 1.0) > 0.01:
        filters.append(f"atempo={tempo:.2f}")
    if extra_af:
        filters.append(extra_af)
    if filters:
        cmd.extend(["-filter:a", ",".join(filters)])
    cmd.extend(["-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", out_wav])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _apply_dark_echo_filter(src_wav: str, out_wav: str, tempo: float = 1.0) -> None:
    """Apply subtle dark psychological inner-voice pitch & echo effect onto a 24kHz mono WAV."""
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        norm_wav = tmp.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", src_wav, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", norm_wav],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        af = "asetrate=24000*0.92,aresample=24000,aecho=0.5:0.6:30:0.2"
        if abs(tempo - 1.0) > 0.01:
            af += f",atempo={tempo:.2f}"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", norm_wav,
                "-af", af,
                "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", out_wav,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        if os.path.exists(norm_wav):
            os.remove(norm_wav)


def _write_raw_pcm_wav(pcm_bytes: bytes, out_wav: str, sample_rate: int = 24000) -> None:
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def _resolve_voicebox_url(voicebox_endpoint: str | None) -> str:
    env_url = (os.environ.get("VOICEBOX_URL") or "").strip()
    raw = env_url or (voicebox_endpoint or "").strip() or DEFAULT_VOICEBOX_ENDPOINT
    if raw and not raw.endswith("/v1/audio/speech"):
        raw = raw.rstrip("/") + "/v1/audio/speech"
    return raw


def _try_voicebox(text: str, out_wav: str, voice: str, model: str, endpoint: str) -> bool:
    global _KOKORO_SERVER_FAILED, _VOICEBOX_DOWN_COUNT

    if not endpoint or _VOICEBOX_DOWN_COUNT >= 3:
        return False
    if model == "kokoro" and _KOKORO_SERVER_FAILED:
        return False

    payload = json.dumps({
        "model": model or "tts-1",
        "input": text,
        "voice": voice,
        "response_format": "wav",
    }).encode("utf-8")

    for attempt in range(3):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = tmp.name
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if len(data) > 1000:
                with open(tmp_wav, "wb") as f:
                    f.write(data)
                _convert_to_pcm_wav(tmp_wav, out_wav)
                if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                    _VOICEBOX_DOWN_COUNT = 0
                    time.sleep(1.0)
                    return True
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:260]
            print(f"[tts_engine] Voicebox HTTP {exc.code} ({voice}/{model}): {err_body}")
            if model == "kokoro" and exc.code == 500 and "_is_offline_mode" in err_body:
                _KOKORO_SERVER_FAILED = True
                return False
            if exc.code == 400:
                return False
            time.sleep(1.5 * (attempt + 1))
        except Exception as exc:
            print(f"[tts_engine] Voicebox request failed ({voice}/{model}, try {attempt + 1}): {str(exc)[:160]}")
            if "NameResolutionError" in str(exc) or "nodename nor servname" in str(exc) or "Temporary failure in name resolution" in str(exc):
                _VOICEBOX_DOWN_COUNT += 1
                return False
            time.sleep(1.5 * (attempt + 1))
        finally:
            if os.path.exists(tmp_wav):
                os.remove(tmp_wav)

    _VOICEBOX_DOWN_COUNT += 1
    return False


async def _edge_save(text: str, voice: str, mp3_path: str, rate: str = "-2%", pitch: str = "-2Hz") -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await communicate.save(mp3_path)


def _try_edge_tts(text: str, out_wav: str, primary_voice: str, rate: str = "-2%", pitch: str = "-2Hz") -> bool:
    alt_voice = "hi-IN-SwaraNeural" if primary_voice == "hi-IN-MadhurNeural" else "hi-IN-MadhurNeural"
    attempts = [
        (primary_voice, rate, pitch, 0.25),
        (primary_voice, rate, pitch, 1.10),
        (primary_voice, rate, pitch, 2.20),
        (alt_voice, "-2%", "+0Hz", 1.20),
    ]
    for idx, (voice, r, p, base_delay) in enumerate(attempts):
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_mp3 = tmp.name
        try:
            time.sleep(base_delay + random.uniform(0.05, 0.20))
            asyncio.run(_edge_save(text, voice, tmp_mp3, rate=r, pitch=p))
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
    model_name: str = "",
    audio_filter: str = "none",
    voicebox_endpoint: str | None = None,
    require_voicebox: bool = False,
    use_voicebox: bool = True,
    tempo: float = 1.0,
) -> str:
    clean_text = (text or "").strip()
    if not clean_text:
        _write_raw_pcm_wav(b"\x00\x00" * 24000, out_wav, sample_rate=24000)
        return out_wav

    spoken_text = normalize_hindi_for_tts(clean_text)
    wants_dark_echo = (audio_filter or "").strip().lower() == "dark_echo" or voice_name == "villain_scary"

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        raw_wav = tmp.name

    try:
        ok = False
        is_voicebox = voice_name in VOICEBOX_PROFILE_SET or bool(model_name)
        if use_voicebox and is_voicebox:
            vb_model = (model_name or "tts-1").strip()
            vb_url = _resolve_voicebox_url(voicebox_endpoint)
            ok = _try_voicebox(spoken_text, raw_wav, voice_name, vb_model, vb_url)
            if ok:
                print(f"[tts_engine] Voicebox OK: voice={voice_name}, model={vb_model}")

        if not ok:
            if require_voicebox and is_voicebox:
                raise RuntimeError(
                    f"Voicebox TTS failed for voice={voice_name}, model={model_name} and edge-tts fallback is disabled (require_voicebox=True)."
                )
            edge_voice, rate, pitch = resolve_edge_voice(voice_name)
            ok = _try_edge_tts(spoken_text, raw_wav, edge_voice, rate=rate, pitch=pitch)
            if ok:
                print(f"[tts_engine] Edge-TTS OK: profile={voice_name} -> {edge_voice}")

        if not ok:
            ok = _try_gtts(spoken_text, raw_wav)

        if ok:
            if wants_dark_echo:
                _apply_dark_echo_filter(raw_wav, out_wav, tempo=tempo)
            else:
                extra_af = "bass=g=4:f=110" if voice_name == "male_old" else ""
                _convert_to_pcm_wav(raw_wav, out_wav, tempo=tempo, extra_af=extra_af)
            return out_wav
    finally:
        if os.path.exists(raw_wav):
            os.remove(raw_wav)

    words = max(1, len(clean_text.split()))
    est_samples = int(words * 0.42 * 24000)
    _write_raw_pcm_wav(b"\x00\x00" * est_samples, out_wav, sample_rate=24000)
    print("[tts_engine] Warning: all TTS providers failed for line; inserted timed silence.")
    return out_wav
