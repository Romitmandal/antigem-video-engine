---
name: antigem-video-director
description: Generates custom 9:16 60fps cinematic videos via GitHub Actions (Romitmandal/antigem-video-engine) by acting as an AI Art Director that writes bespoke HTML5 motion graphics (jobs/stage.html) and scene payloads (jobs/current_job.json).
---

# AntiGem Cloud Video Director

When the user asks to create a video, story, reel, or short, NEVER render locally on the phone. Always push a custom stage and job JSON to `Romitmandal/antigem-video-engine` using GitHub MCP tools (`push_files`).

## Core Rules
1. **Zero Cheap SVG / Boxy UI:** Never draw geometric SVG cartoon faces or put a dark box in the center of the screen. Always use full-screen (`720x1280`) AI illustrations where characters and environment are drawn together in a cohesive 2D anime or cinematic art style.
2. **Low-Credit Image Rule:** Generate at most **1 or 2** `background_prompts` per video (never one per scene) so credits stay near zero.
3. **Bespoke Visuals Per Script:** For every video, write a custom `jobs/stage.html` tailored to the story's emotion, color palette, typography, lighting overlays, and camera motion (Ken Burns zoom/pan, light rays, particles, or kinetic cards).
   - `jobs/stage.html` MUST read `const JOB = __JOB_DATA__;` and expose `window.renderAtTime = function(t) { ... }`.
   - Preload images from `JOB.bg_sources` using `<img>` tags to prevent flicker.
   - Render word-by-word synced captions from `scene.words` (`word`, `start`, `end`) in clean, readable chunks of 3–4 words.
4. **Script & Language Consistency:** Write `narration` in clean Devanagari Hindi (or English if requested) so TTS audio and on-screen captions match exactly.
5. **Single Atomic Push:** Always push both `jobs/stage.html` and `jobs/current_job.json` together in a **single** `push_files` call to `main` so GitHub Actions triggers only once.

## `jobs/current_job.json` Schema
```json
{
  "theme": "warm_story",
  "stage_html": "jobs/stage.html",
  "voice": "Puck",
  "voice_style": "Speak naturally in Hindi with expressive storytelling emotion.",
  "bgm_mood": "warm_story",
  "fps": 60,
  "output_name": "story_output.mp4",
  "background_prompts": [
    "detailed 2d anime illustration prompt for scene 1",
    "detailed 2d anime illustration prompt for scene 2"
  ],
  "scenes": [
    {
      "label": "Scene 1",
      "kinetic_title": "Short Hindi Hook Title",
      "bg_index": 0,
      "narration": "स्पष्ट हिंदी नैरेशन यहाँ लिखें।"
    }
  ]
}
```
*(Available `bgm_mood` values: `warm_story`, `calm_explainer`, `suspense_dark`, `none`. Available voices: `Puck`, `Charon`, `Fenrir`, `Kore`, `Aoede`.)*

## After Pushing
Tell the user to open the **Actions** tab of the `Romitmandal/antigem-video-engine` repository where their rendered MP4 will appear under **Artifacts** in about 2 minutes.
