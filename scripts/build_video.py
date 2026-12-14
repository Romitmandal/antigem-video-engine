import json
import math
import os
import random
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
        "suspense_dark": [146.83, 174.61, 220.00, 277.18],   # Dm(maj7) dark psychological pad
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


def _generate_sfx_samples(sfx_type: str, sr: int = 24000) -> list[float]:
    """Generate procedural foley/transition SFX samples in [-1.0, 1.0]."""
    rng = random.Random(42)
    if sfx_type == "whoosh":
        dur = 0.30
        n = int(dur * sr)
        out = []
        prev = 0.0
        for i in range(n):
            p = i / float(n)
            env = math.sin(math.pi * p) ** 1.6
            white = rng.uniform(-1.0, 1.0)
            prev = 0.82 * prev + 0.18 * white
            out.append(prev * env * 0.22)
        return out

    if sfx_type == "impact":
        dur = 0.45
        n = int(dur * sr)
        out = []
        for i in range(n):
            t = i / float(sr)
            env = math.exp(-t * 11.0)
            freq = 115.0 * math.exp(-t * 9.0) + 38.0
            thud = math.sin(2.0 * math.pi * freq * t)
            clank = math.sin(2.0 * math.pi * 640.0 * t) * math.exp(-t * 28.0) * 0.35
            out.append((thud + clank) * env * 0.45)
        return out

    if sfx_type == "heartbeat":
        dur = 0.85
        n = int(dur * sr)
        out = []
        for i in range(n):
            t = i / float(sr)
            lub = math.exp(-((t - 0.12) ** 2) / 0.0022) * math.sin(2.0 * math.pi * 54.0 * t)
            dub = math.exp(-((t - 0.36) ** 2) / 0.0028) * math.sin(2.0 * math.pi * 44.0 * t) * 0.8
            out.append((lub + dub) * 0.48)
        return out

    if sfx_type == "tick":
        dur = 0.90
        n = int(dur * sr)
        out = []
        for i in range(n):
            t = i / float(sr)
            t1 = math.exp(-((t - 0.08) ** 2) / 0.00018) * math.sin(2.0 * math.pi * 1150.0 * t)
            t2 = math.exp(-((t - 0.58) ** 2) / 0.00018) * math.sin(2.0 * math.pi * 920.0 * t) * 0.75
            out.append((t1 + t2) * 0.32)
        return out

    if sfx_type == "chime":
        dur = 0.80
        n = int(dur * sr)
        out = []
        for i in range(n):
            t = i / float(sr)
            env = math.exp(-t * 4.5) * min(1.0, t * 80.0)
            tone = 0.6 * math.sin(2.0 * math.pi * 523.25 * t) + 0.4 * math.sin(2.0 * math.pi * 783.99 * t)
            out.append(tone * env * 0.28)
        return out

    return []


def build_sfx_track(scenes: list, total_duration: float, out_wav: str, sr: int = 24000) -> str:
    """Build a full-length mono SFX track synced to scene transitions and action cues."""
    total_samples = int(total_duration * sr) + sr
    buf = [0.0] * total_samples
    cache: dict[str, list[float]] = {}

    for idx, sc in enumerate(scenes):
        sfx_name = (sc.get("sfx") or ("whoosh" if idx > 0 else "none")).strip().lower()
        if sfx_name in ("", "none"):
            continue
        if sfx_name not in cache:
            cache[sfx_name] = _generate_sfx_samples(sfx_name, sr=sr)
        samples = cache[sfx_name]
        if not samples:
            continue
        offset_sec = float(sc.get("start", 0.0)) + (0.25 if sfx_name in ("impact", "heartbeat", "chime") else 0.0)
        start_idx = max(0, int(offset_sec * sr))
        for j, val in enumerate(samples):
            pos = start_idx + j
            if pos < total_samples:
                buf[pos] += val

    os.makedirs(os.path.dirname(out_wav) or ".", exist_ok=True)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        raw = bytearray()
        for v in buf:
            clamped = int(max(-32767, min(32767, v * 32767.0)))
            raw.extend(struct.pack("<h", clamped))
        wf.writeframes(bytes(raw))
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

    bg_prompts = (job.get("background_prompts") or [])[:2]
    bg_files = []
    for idx, prompt in enumerate(bg_prompts):
        if prompt and str(prompt).strip():
            bg_file = os.path.abspath(os.path.join(work_dir, f"bg_{idx}.jpg"))
            fetch_background_image(str(prompt), bg_file, theme=theme, seed=202 + idx)
            bg_files.append(f"file://{bg_file}")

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
            "sfx": sc.get("sfx", "whoosh" if idx > 0 else "none"),
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
            "bg_index": bg_idx,
            "words": words,
        })
        compiled_scenes.append(compiled_scene)
        scene_wavs.append(wav_path)
        cursor += dur
        if (idx + 1) % 10 == 0:
            print(f"[build_video] Generated TTS for {idx + 1}/{len(scenes_in)} scenes ({cursor:.1f}s)")

    total_duration = round(cursor + 0.4, 3)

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

    sfx_wav = os.path.join(work_dir, "sfx_track.wav")
    build_sfx_track(compiled_scenes, total_duration, sfx_wav, sr=24000)

    bgm_path = resolve_bgm(job.get("bgm_mood", "warm_story"), work_dir)
    final_audio = os.path.join(work_dir, "final_audio.m4a")
    if bgm_path:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", voice_master,
                "-stream_loop", "-1", "-i", bgm_path,
                "-i", sfx_wav,
                "-filter_complex",
                "[0:a]asplit=2[vo][sc];"
                "[1:a]volume=0.17[bgm];"
                "[bgm][sc]sidechaincompress=threshold=0.02:ratio=5:attack=40:release=350[ducked];"
                "[vo][ducked][2:a]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,"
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
                "ffmpeg", "-y",
                "-i", voice_master,
                "-i", sfx_wav,
                "-filter_complex",
                "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                "loudnorm=I=-15:TP=-1.5:LRA=11[aout]",
                "-map", "[aout]",
                "-c:a", "aac", "-b:a", "192k",
                final_audio,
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
        log_interval = max(1, fps * 30)
        for frame_idx in range(total_frames):
            t_sec = frame_idx / float(fps)
            page.evaluate(f"window.renderAtTime({t_sec:.4f})")
            jpg_bytes = page.screenshot(type="jpeg", quality=86)
            proc.stdin.write(jpg_bytes)
            if frame_idx > 0 and frame_idx % log_interval == 0:
                pct = (frame_idx / float(total_frames)) * 100.0
                print(f"[build_video] Frame {frame_idx}/{total_frames} ({pct:.0f}%)")

        proc.stdin.close()
        proc.wait()
        browser.close()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg exited with code {proc.returncode}")

    print(f"Video rendered successfully at: {output_mp4}")


if __name__ == "__main__":
    main()
