import json
import math
import os
import struct
import subprocess
import sys
import wave
from playwright.sync_api import sync_playwright

from tts_engine import generate_voiceover, DEFAULT_VOICE
from image_engine import fetch_background_image


def get_wav_duration(wav_path: str) -> float:
    with wave.open(wav_path, "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return max(0.5, frames / float(rate))


def build_word_timings(text: str, start_time: float, duration: float) -> list:
    raw_words = [w.strip() for w in text.split() if w.strip()]
    if not raw_words:
        return []
    weights = [max(2, len(w)) for w in raw_words]
    total_w = sum(weights)
    cursor = start_time
    timings = []
    for word, w in zip(raw_words, weights):
        w_dur = (w / total_w) * duration
        timings.append({
            "word": word,
            "start": round(cursor, 3),
            "end": round(cursor + w_dur, 3),
        })
        cursor += w_dur
    return timings


def _synthesize_ambient_bgm(mood: str, out_wav: str, duration: float = 16.0, sr: int = 24000) -> str:
    """Synthesize a warm, non-intrusive ambient pad chord loop tailored to mood."""
    chords = {
        "warm_story": [261.63, 329.63, 392.00, 493.88],      # Cmaj7 warm pad
        "calm_explainer": [220.00, 261.63, 329.63, 392.00],  # Am7 soft pad
        "suspense_dark": [146.83, 174.61, 220.00, 277.18],   # Dm(maj7) atmospheric
    }
    freqs = chords.get(mood, chords["warm_story"])
    n_samples = int(duration * sr)
    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            t = i / float(sr)
            env = 0.72 + 0.28 * math.sin(2.0 * math.pi * (t / duration))
            val = sum(math.sin(2.0 * math.pi * f * t) for f in freqs) / len(freqs)
            sample = int(max(-32767, min(32767, val * env * 8500)))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return out_wav


def resolve_bgm(mood: str, work_dir: str) -> str | None:
    if not mood or mood == "none":
        return None
    for ext in ("mp3", "wav", "m4a"):
        local_custom = os.path.join("assets", "bgm", f"{mood}.{ext}")
        if os.path.exists(local_custom):
            return local_custom
    dest = os.path.join(work_dir, f"bgm_{mood}.wav")
    return _synthesize_ambient_bgm(mood, dest)


def main():
    job_path = sys.argv[1] if len(sys.argv) > 1 else "jobs/current_job.json"
    if not os.path.exists(job_path):
        raise FileNotFoundError(f"Job file not found: {job_path}")

    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)

    work_dir = "work"
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs("output", exist_ok=True)

    theme = job.get("theme", "warm_story")
    voice = job.get("voice", DEFAULT_VOICE)
    fps = int(job.get("fps", 60))
    scenes_in = job.get("scenes", [])
    if not scenes_in:
        raise ValueError("Job JSON must contain at least one scene in 'scenes'.")

    # Optional external backgrounds (skipped completely for pure SVG stages)
    bg_prompts = (job.get("background_prompts") or [])[:2]
    bg_files = []
    for idx, prompt in enumerate(bg_prompts):
        if prompt and str(prompt).strip():
            bg_file = os.path.abspath(os.path.join(work_dir, f"bg_{idx}.jpg"))
            fetch_background_image(str(prompt), bg_file, theme=theme, seed=202 + idx)
            bg_files.append(f"file://{bg_file}")

    # Generate TTS per micro-scene using consistent neural Hindi voice and exact timestamps
    scene_wavs = []
    compiled_scenes = []
    cursor = 0.0

    for idx, sc in enumerate(scenes_in):
        narration = sc.get("narration", "").strip()
        if not narration:
            continue
        wav_path = os.path.join(work_dir, f"scene_{idx}.wav")
        style_inst = sc.get(
            "voice_style",
            job.get("voice_style", "Speak naturally in Hindi with warm, expressive storytelling emotion."),
        )
        generate_voiceover(narration, wav_path, voice_name=voice, style_instruction=style_inst)
        dur = get_wav_duration(wav_path)
        words = build_word_timings(narration, cursor, dur)
        bg_idx = min(int(sc.get("bg_index", 0)), max(0, len(bg_files) - 1))

        compiled_scene = dict(sc)
        compiled_scene.update({
            "scene_index": idx,
            "label": sc.get("label", f"Scene {idx + 1}"),
            "kinetic_title": sc.get("kinetic_title", ""),
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
            "bg_index": bg_idx,
            "words": words,
        })
        compiled_scenes.append(compiled_scene)
        scene_wavs.append(wav_path)
        cursor += dur

    total_duration = round(cursor + 0.4, 3)

    # Concatenate scene voiceovers into master narration WAV
    concat_list = os.path.join(work_dir, "wav_list.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for w in scene_wavs:
            f.write(f"file '{os.path.abspath(w)}'\n")

    voice_master = os.path.join(work_dir, "voice_master.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", voice_master,
        ],
        check=True,
    )

    # Mix background music with automatic sidechain ducking under voiceover + loudness normalization
    bgm_path = resolve_bgm(job.get("bgm_mood", "warm_story"), work_dir)
    final_audio = os.path.join(work_dir, "final_audio.m4a")
    if bgm_path:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", voice_master,
                "-stream_loop", "-1", "-i", bgm_path,
                "-filter_complex",
                "[0:a]asplit=2[vo][sc];"
                "[1:a]volume=0.18[bgm];"
                "[bgm][sc]sidechaincompress=threshold=0.02:ratio=5:attack=40:release=350[ducked];"
                "[vo][ducked]amix=inputs=2:duration=first:dropout_transition=2,"
                "loudnorm=I=-15:TP=-1.5:LRA=11[aout]",
                "-map", "[aout]",
                "-c:a", "aac", "-b:a", "192k",
                final_audio,
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", voice_master,
                "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", final_audio,
            ],
            check=True,
        )

    custom_stage = job.get("stage_html", "jobs/stage.html")
    template_path = custom_stage if os.path.exists(custom_stage) else "scripts/template.html"
    print(f"[build_video] Rendering {len(compiled_scenes)} scenes ({total_duration}s @ {fps}fps) via {template_path}")

    with open(template_path, "r", encoding="utf-8") as f:
        html_tpl = f.read()

    render_payload = {
        "theme": theme,
        "meta": job.get("meta", {}),
        "total_duration": total_duration,
        "bg_sources": bg_files,
        "scenes": compiled_scenes,
    }
    rendered_html_path = os.path.abspath(os.path.join(work_dir, "render_stage.html"))
    with open(rendered_html_path, "w", encoding="utf-8") as f:
        f.write(html_tpl.replace("__JOB_DATA__", json.dumps(render_payload, ensure_ascii=False)))

    total_frames = int(total_duration * fps)
    out_name = job.get("output_name", "final_video.mp4")
    output_mp4 = os.path.join("output", out_name)

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-r", str(fps),
        "-i", "-",
        "-i", final_audio,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest",
        output_mp4,
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 720, "height": 1280}, device_scale_factor=1)
        page.goto(f"file://{rendered_html_path}", wait_until="load")

        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
        for frame_idx in range(total_frames):
            t_sec = frame_idx / float(fps)
            page.evaluate(f"window.renderAtTime({t_sec:.4f})")
            jpg_bytes = page.screenshot(type="jpeg", quality=88)
            proc.stdin.write(jpg_bytes)

        proc.stdin.close()
        proc.wait()
        browser.close()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg exited with code {proc.returncode}")

    print(f"Video rendered successfully at: {output_mp4}")


if __name__ == "__main__":
    main()
