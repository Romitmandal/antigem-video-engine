---
name: antigem-video-director
description: Generates cinematic 9:16 60fps Hindi storytelling videos via GitHub Actions (Romitmandal/antigem-video-engine) using a strict 3-stage sequential pipeline: Shot-List Director, Layered Atmospheric SVG Illustrator, and Atomic GitHub Cloud Push.
---

# AntiGem Cloud Video Director (3-Stage Sequential Pipeline)

When the user asks to create a video, story, reel, or documentary short, NEVER render locally on the phone. Always execute the **3 sequential stages** below in order before pushing to `Romitmandal/antigem-video-engine` (`main`) via GitHub MCP `push_files`.

---

## Stage 1: Shot-List Director (Micro-Scene Breakdown)
Before writing any HTML/SVG code, plan sequential micro-scenes (each scene **4.5 to 6.5 seconds** long, **12–16 Devanagari Hindi words** per scene) scaled to the requested duration:
- **Short/Reel (~65–75s):** 14–16 micro-scenes.
- **Standard Story (~105–120s):** 20–24 micro-scenes.
- **Long-Form Deep-Dive / Stress Test (5+ minutes / 300–340s):** **44 to 50 micro-scenes**, structured into clear narrative chapters/days so pacing never drags.
- Vary camera framing every single scene: **Wide Establishing Shot** -> **Close-Up on Story Prop** -> **Over-the-Shoulder / Silhouette** -> **Split-Screen / Psychological Reveal**.
- Assign an `"sfx"` cue per scene (`"whoosh"`, `"impact"`, `"heartbeat"`, `"tick"`, `"chime"`, or `"none"`) to heighten dramatic beats.
- Keep digits crisp in `narration` for on-screen subtitles—the engine automatically converts numbers into smooth spoken Hindi words.
- Do **NOT** use `background_prompts` (external image URLs can time out in cloud runners). Rely 100% on rich, self-contained layered SVG artwork inside `jobs/stage.html`.

---

## Stage 2: Layered Atmospheric SVG & Lighting Coder (`jobs/stage.html`)
Build `jobs/stage.html` (`720x1280`) as a bespoke, multi-layered 2D SVG cinema canvas tailored specifically to the story:
1. **Atmospheric Depth & Lighting (Mandatory):**
   - Use multi-stop `<linearGradient>` sky/room backdrops, `<radialGradient>` warm diya/lamp/projector glow orbs, window light shafts, and a dark edge vignette so scenes have genuine 3D depth instead of flat solid colors.
   - Add subtle ambient particles (dust motes, rain streaks, glowing embers, floating geometric fragments) animated smoothly via `t`.
2. **Rich Story-Specific SVG Props & Active Prop Motion (NO Body Jitter):**
   - Draw concrete props central to each scene using layered SVG paths, shadows, and highlights, and **animate key props smoothly via `t`** (e.g., swinging pendulum/clock hands, chalk lines drawing, cards sliding, shadow silhouettes growing, falling rain).
   - **STRICTLY FORBIDDEN:** Never shake, bounce, or vibrate characters' bodies or heads while speaking. Characters must remain calm and grounded, using only slow breathing (`1.5–2.5px` chest rise), subtle camera Ken Burns push-in (`scale(1.0)` to `scale(1.06)`), or discrete pose changes across scenes.
3. **Compact Bottom Subtitle Pill (`#subtitle-pill`):**
   - Place a sleek dark translucent pill (`rgba(10, 9, 9, 0.78)`, rounded `22px`, `bottom: 86px`, `left: 48px`, `right: 48px`) at the bottom so 80%+ of the screen stays open for artwork.
   - Display `scene.words` in clean chunks of **4–5 words**, highlighting only the currently spoken word (`t >= w.start && t <= w.end`) in warm gold (`#ffd166`) or theme accent color.
4. **Required Engine Contract:**
   - Must define `const JOB = __JOB_DATA__;` and `window.renderAtTime = function(t) { ... }`.
   - Switch active `<g id="scene-0">`, `<g id="scene-1">`, ... based on `t >= scene.start && t < scene.end` with smooth opacity cross-dissolves and camera motion.

---

## Stage 3: Atomic Cloud Push (`push_files`)
Push both `jobs/stage.html` and `jobs/current_job.json` together in **one single `push_files` call** to `Romitmandal/antigem-video-engine` (`branch: "main"`).

### `jobs/current_job.json` Schema
```json
{
  "theme": "suspense_dark",
  "stage_html": "jobs/stage.html",
  "voice": "hi-IN-MadhurNeural",
  "bgm_mood": "suspense_dark",
  "fps": 60,
  "output_name": "story_video.mp4",
  "scenes": [
    {
      "label": "Scene 1",
      "kinetic_title": "पाँच दिन का प्रयोग",
      "sfx": "heartbeat",
      "narration": "अप्रैल उन्नीस सौ सड़सठ में एक शिक्षक ने इतिहास की सबसे ख़तरनाक परीक्षा ली।"
    }
  ]
}
```
*(Available `voice`: `"hi-IN-MadhurNeural"` for deep male narration, `"hi-IN-SwaraNeural"` for expressive female narration. Available `bgm_mood`: `"warm_story"`, `"calm_explainer"`, `"suspense_dark"`, `"none"`. Available per-scene `sfx`: `"whoosh"`, `"impact"`, `"heartbeat"`, `"tick"`, `"chime"`, `"none"`.)*

After pushing, tell the user to open the **Actions** tab of `Romitmandal/antigem-video-engine` on GitHub to download the rendered `.mp4` from **Artifacts**.
