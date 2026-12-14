import os
import time
import wave
from google import genai
from google.genai import types

TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-2.5-flash-tts",
]

# Good default voices:
# Kore, Puck, Charon, Fenrir, Aoede, Leda, Orus, Zephyr
DEFAULT_VOICE = "Puck"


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


def generate_voiceover(
    text: str,
    output_path: str,
    voice_name: str = DEFAULT_VOICE,
    style_instruction: str = "Speak naturally in a clear, engaging storytelling tone.",
    max_retries: int = 3,
) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)
    prompt = f"{style_instruction}\n\n{text.strip()}"

    last_error = None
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
                raise RuntimeError(f"No audio payload returned by {model_name}")
            except Exception as exc:
                last_error = exc
                if attempt < max_retries:
                    time.sleep(2 * attempt)

    raise RuntimeError(f"TTS generation failed across all models: {last_error}")


if __name__ == "__main__":
    sample_text = "Namaste! Aaj hum ek nayi kahani shuru kar rahe hain."
    out = generate_voiceover(sample_text, "output/test_voice.wav")
    print(f"Generated sample voiceover at: {out}")
