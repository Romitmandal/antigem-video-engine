import os
import urllib.parse
import requests
from PIL import Image, ImageDraw, ImageFilter

POLLINATIONS_BASE = "https://" + "image.pollinations.ai" + "/prompt/"


def _generate_procedural_fallback(output_path: str, theme: str = "warm_story", width: int = 720, height: int = 1280) -> str:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    palettes = {
        "warm_story": ((28, 18, 12), (92, 48, 22), (245, 166, 35)),
        "dark_cyber": ((10, 14, 26), (22, 34, 66), (0, 229, 255)),
        "clean_explainer": ((18, 24, 34), (36, 48, 68), (99, 179, 237)),
    }
    top_col, bot_col, glow_col = palettes.get(theme, palettes["warm_story"])

    img = Image.new("RGB", (width, height), top_col)
    draw = ImageDraw.Draw(img)

    for y in range(height):
        ratio = y / max(1, height - 1)
        r = int(top_col[0] + (bot_col[0] - top_col[0]) * ratio)
        g = int(top_col[1] + (bot_col[1] - top_col[1]) * ratio)
        b = int(top_col[2] + (bot_col[2] - top_col[2]) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = width // 2, int(height * 0.36)
    gdraw.ellipse((cx - 280, cy - 280, cx + 280, cy + 280), fill=(glow_col[0], glow_col[1], glow_col[2], 75))
    glow = glow.filter(ImageFilter.GaussianBlur(95))

    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    img.save(output_path, "JPEG", quality=92)
    return output_path


def fetch_background_image(
    prompt: str,
    output_path: str,
    theme: str = "warm_story",
    width: int = 720,
    height: int = 1280,
    seed: int = 42,
) -> str:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    style_suffix = {
        "warm_story": ", 2d anime background art, warm golden hour lighting, cinematic depth, no text, no watermark",
        "dark_cyber": ", dark minimal futuristic aesthetic, neon rim lighting, atmospheric depth, no text, no watermark",
        "clean_explainer": ", clean modern dark slate aesthetic, soft ambient light, minimal background, no text, no watermark",
    }.get(theme, ", 2d anime background art, cinematic lighting, no text")

    full_prompt = f"{prompt.strip()}{style_suffix}"
    encoded = urllib.parse.quote(full_prompt)
    url = f"{POLLINATIONS_BASE}{encoded}?width={width}&height={height}&model=flux&seed={seed}&nologo=true"

    try:
        resp = requests.get(url, timeout=45)
        if resp.status_code == 200 and len(resp.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(resp.content)
            return output_path
    except Exception as exc:
        print(f"[image_engine] Pollinations fetch failed ({exc}), using procedural fallback.")

    return _generate_procedural_fallback(output_path, theme=theme, width=width, height=height)
