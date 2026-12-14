import asyncio
import os
import subprocess
import tempfile
import time
import wave
import edge_tts
from google import genai
from google.genai import types

TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-2.5-flash-tts",
]

DEFAULT_VOICE = "Puck"

FEMALE_VOICES = {"Kore", "Aoede", "Leda", "Zephyr"}


def _save_as_wav(audio_bytes: bytes, output_path: str, sample_rate: int = 24000) -> str:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    if audio_bytes[:4] == b"RIFF":
        with open(output_path, "wb") as f:
            f.write(audio_bytes)
        return output_path

    with wave.open(output_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return output_path


def _generate_edge_tts_fallback(text: str, output_path: str, voice_name: str = DEFAULT_VOICE) -> str:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    edge_voice = "hi-IN-SwaraNeural" if voice_name in FEMALE_VOICES else "hi-IN-MadhurNeural"

    async def _run():
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_mp3 = tmp.name
        try:
            communicate = edge_tts.Communicate(text.strip(), edge_voice)
            await communicate.save(tmp_mp3)
            subprocess.run(
                ["ffmpeg", "-y", "-i", tmp_mp3, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", output_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        finally:
            if os.path.exists(tmp_mp3):
                os.remove(tmp_mp3)

    asyncio.run(_run())
    return output_path


def generate_voiceover(
    text: str,
    output_path: str,
    voice_name: str = DEFAULT_VOICE,
    style_instruction: str = "Speak naturally in a clear, engaging storytelling tone.",
    max_retries: int = 2,
) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    prompt = f"{style_instruction}\n\n{text.strip()}"

    if api_key:
        clients = [
            genai.Client(api_key=api_key, http_options={"api_version": "v1alpha"}),
            genai.Client(api_key=api_key),
        ]
        for client in clients:
            for model_name in TTS_MODELS:
                for attempt in range(1, max_retries + 1):
                    try:
                        response = client.models.generate_content(
                            model=model_name,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_modalities=["AUDIO"],
                                speech_config=types.SpeechConfig(
                                    voice_config=types.VoiceConfig(
                                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                            voice_name=voice_name
                                        )
                                    )
                                ),
                            ),
                        )
                        for candidate in response.candidates or []:
                            for part in candidate.content.parts or []:
                                if getattr(part, "inline_data", None) and part.inline_data.data:
                                    return _save_as_wav(part.inline_data.data, output_path)
                    except Exception as exc:
                        err_str = str(exc)
                        print(f"[tts_engine] {model_name} attempt {attempt} failed: {err_str[:160]}")
                        if "INVALID_ARGUMENT" in err_str or "NOT_FOUND" in err_str:
                            break
                        if attempt < max_retries:
                            time.sleep(1.5 * attempt)

    print("[tts_engine] Falling back to neural Edge-TTS (hi-IN)...")
    return _generate_edge_tts_fallback(text, output_path, voice_name=voice_name)


if __name__ == "__main__":
    sample_text = "Namaste! Aaj hum ek nayi kahani shuru kar rahe hain."
    out = generate_voiceover(sample_text, "output/test_voice.wav")
    print(f"Generated sample voiceover at: {out}")
