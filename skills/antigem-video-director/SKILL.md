---
name: antigem-video-director
description: Generates cinematic 9:16 60fps Hindi storytelling videos via GitHub Actions (Romitmandal/antigem-video-engine) using a strict 3-stage sequential pipeline: Shot-List Director, Layered Atmospheric SVG Illustrator, and Atomic GitHub Cloud Push.
---

# AntiGem Cloud Video Director (3-Stage Sequential Pipeline)

When the user asks to create a video, story, reel, or short, NEVER render locally on the phone. Always execute the **3 sequential stages** below in order before pushing to `Romitmandal/antigem-video-engine` (`main`) via GitHub MCP `push_files`.

---

## Stage 1: Shot-List Director (Micro-Scene Breakdown)
Before writing any HTML/SVG code, plan **14 to 24 micro-scenes** (each scene 3.5 to 5.0 seconds long; use **14–16 scenes for ~65–75s Shorts/Reels** or **20–24 scenes for ~100–115s stories**) so visuals change frequently and never feel static:
- Vary camera framing every single scene: **Wide Establishing Shot** -> **Close-Up on Story Prop** (e.g., counting rotis on a tawa, glowing green drop in a plate, red saree knot, clock hands at 2 AM) -> **Over-the-Shoulder / Silhouette** -> **Emotional Reaction / Split-Screen**.
- Write `narration` in clean, natural **Devanagari Hindi** (10–13 words per scene). Keep digits crisp in `narration` for on-screen subtitles—the engine automatically converts numbers into smooth spoken Hindi words.
- Do **NOT** use `background_prompts` (external image URLs can time out in cloud runners). Rely 100% on rich, self-contained layered SVG artwork inside `jobs/stage.html`.

---

## Stage 2: Layered Atmospheric SVG & Lighting Coder (`jobs/stage.html`)
Build `jobs/stage.html` (`720x1280`) as a bespoke, multi-layered 2D SVG cinema canvas tailored specifically to the story:
1. **Atmospheric Depth & Lighting (Mandatory):**
   - Use multi-stop `<linearGradient>` sky/room backdrops, `<radialGradient>` warm diya/lamp/lantern glow orbs, moonlight/sunlight window beams, and a dark edge vignette so scenes have genuine 3D depth instead of flat solid colors.
   - Add subtle ambient particles (rain streaks, fireflies, dust motes, or steam wisps) animated smoothly via `t`.
2. **Rich Story-Specific SVG Props & Action Motion (NO Body Jitter):**
   - Draw concrete props central to each scene using layered SVG paths, shadows, and highlights, and animate action props (e.g., hammer swing arc, falling water drops, rising sparks) smoothly via `t`.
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
  "theme": "warm_story",
  "stage_html": "jobs/stage.html",
  "voice": "hi-IN-MadhurNeural",
  "bgm_mood": "warm_story",
  "fps": 60,
  "output_name": "story_video.mp4",
  "scenes": [
    {
      "label": "Scene 1",
      "kinetic_title": "रात के दो बजे",
      "narration": "रात के दो बज चुके थे, और मेज़ पर किताबें खुली हुई थीं।"
    }
  ]
}
```
*(Available `voice`: `"hi-IN-MadhurNeural"` for deep male narration, `"hi-IN-SwaraNeural"` for expressive female narration. Available `bgm_mood`: `"warm_story"`, `"calm_explainer"`, `"suspense_dark"`, `"none"`.)*

After pushing, tell the user to open the **Actions** tab of `Romitmandal/antigem-video-engine` on GitHub to download the rendered `.mp4` from **Artifacts** in ~3–4 minutes.
