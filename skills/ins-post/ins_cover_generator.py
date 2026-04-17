#!/usr/bin/env python3
"""INS cover image generator — template-driven collage + optional comic style.

Two modes:
1. collage (default): Template-matched INS-style collage via Gemini 3.1 Flash Image
2. comic: Warm hand-drawn illustration style multi-panel comic

Architecture (collage mode):
1. Load template_library.json (pre-built via build_template_library.py)
2. Extract mood/theme signals from caption content
3. Score & select best-matching template (with diversity dedup)
4. Build dynamic prompt from template metadata
5. Call Gemini with [style_ref_image, photos..., prompt]

Architecture (comic mode):
1. Convert photo analyses into storyboard panel descriptions
2. Generate comic with warm illustration style via Gemini 3.1 Flash Image
"""

import json
import math
import os
import random
import sys
import time
import uuid
from typing import List, Optional, Tuple

from google import genai
from google.genai import types

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_LIB_PATH = os.path.join(SCRIPT_DIR, "template_library.json")

_RECENT_STYLES: list[str] = []
_RECENT_STYLES_MAX = 5


def _load_config() -> dict:
    config_path = os.path.join(SCRIPT_DIR, "config.json")
    if os.path.exists(config_path):
        with open(config_path) as f:
            return json.load(f)
    return {}


def _get_client(cfg: dict):
    api_cfg = cfg.get("compass_api", {})
    token = os.environ.get("COMPASS_CLIENT_TOKEN", api_cfg.get("client_token", ""))
    base_url = api_cfg.get("base_url", "")
    return genai.Client(api_key=token, http_options=types.HttpOptions(base_url=base_url))


def _load_image_bytes(path: str, max_pixels: int = 800 * 800) -> Tuple[bytes, str]:
    try:
        from PIL import Image, ImageOps
        import io
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")
        w, h = img.size
        if w * h > max_pixels:
            ratio = math.sqrt(max_pixels / (w * h))
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        with open(path, "rb") as f:
            return f.read(), "image/jpeg"


def _load_template_library() -> list[dict]:
    if not os.path.exists(TEMPLATE_LIB_PATH):
        print(f"  [WARN] Template library not found at {TEMPLATE_LIB_PATH}")
        return []
    with open(TEMPLATE_LIB_PATH) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Mood & theme keyword matching (shared between collage and comic)
# ---------------------------------------------------------------------------

MOOD_KEYWORDS = {
    "playful": ["fun", "game", "play", "laugh", "silly", "cute", "adorable"],
    "warm": ["warm", "cozy", "comfort", "home", "family", "gather", "together"],
    "adventurous": ["adventure", "explore", "discover", "journey", "wander", "hike", "climb"],
    "energetic": ["energy", "active", "sport", "run", "dance", "vibrant", "exciting"],
    "serene": ["calm", "peace", "quiet", "serene", "gentle", "still", "tranquil"],
    "nostalgic": ["memory", "remember", "past", "old", "vintage", "retro", "classic"],
    "romantic": ["love", "romance", "couple", "date", "heart", "kiss", "sweet"],
    "artistic": ["art", "paint", "gallery", "museum", "creative", "design", "aesthetic"],
    "elegant": ["elegant", "refined", "luxury", "sophisticated", "classy", "chic"],
    "bold": ["bold", "strong", "power", "fierce", "dramatic", "intense", "striking"],
    "dreamy": ["dream", "fantasy", "magic", "wonder", "fairy", "ethereal", "mystical"],
    "cheerful": ["happy", "joy", "bright", "sunny", "cheerful", "celebrate", "party"],
    "cool": ["cool", "chill", "urban", "street", "grunge", "edgy", "rebel"],
    "youthful": ["young", "youth", "fresh", "new", "spring", "bloom", "grow"],
    "minimalist": ["minimal", "simple", "clean", "pure", "less", "zen", "sparse"],
    "whimsical": ["whimsical", "curious", "quirky", "unusual", "surprise", "wonder"],
}

THEME_KEYWORDS = {
    "food": ["food", "eat", "cook", "meal", "dish", "restaurant", "cafe", "spice", "flavor",
             "broth", "noodle", "dumpling", "hot pot", "feast", "culinary", "taste", "kitchen"],
    "travel": ["travel", "trip", "journey", "destination", "hotel", "flight", "suitcase",
               "passport", "tourist", "scenic", "view", "explore", "wander"],
    "nature": ["nature", "forest", "mountain", "river", "lake", "ocean", "sea", "flower",
               "tree", "garden", "sunset", "sunrise", "sky", "cloud", "rain"],
    "urban": ["city", "street", "building", "night", "neon", "traffic", "downtown",
              "metro", "skyline", "cafe", "shop", "market"],
    "family": ["family", "parent", "child", "baby", "mother", "father", "home", "together"],
    "friends": ["friend", "group", "hang", "party", "gathering", "crew", "squad"],
    "culture": ["temple", "buddha", "statue", "ancient", "history", "tradition", "heritage",
                "museum", "artifact", "pottery", "carving", "monument"],
    "romance": ["love", "couple", "date", "romantic", "valentine", "wedding", "anniversary"],
    "fashion": ["fashion", "style", "outfit", "clothes", "dress", "model", "portrait"],
    "daily_life": ["daily", "routine", "morning", "everyday", "life", "moment", "slice"],
    "celebration": ["celebrate", "birthday", "holiday", "festival", "christmas", "new year"],
    "seasons": ["spring", "summer", "autumn", "winter", "season", "snow", "leaf"],
    "pets": ["cat", "dog", "pet", "animal", "puppy", "kitten"],
    "sports": ["sport", "run", "swim", "ball", "game", "fitness", "gym", "exercise"],
}


def _extract_cover_context(caption_content: dict, photo_analyses: List[dict]) -> dict:
    """Extract signals from caption content and photo analyses for template matching."""
    title = caption_content.get("cover_title", "INS Post")
    caption = caption_content.get("caption", "")
    suggested_themes = caption_content.get("suggested_themes", [])

    all_text = (title + " " + caption + " " +
                " ".join(a.get("scene", "") + " " + a.get("mood", "") for a in photo_analyses[:9])).lower()

    mood_tags = []
    for mood, keywords in MOOD_KEYWORDS.items():
        if any(kw in all_text for kw in keywords):
            mood_tags.append(mood)
    if not mood_tags:
        mood_tags = ["warm", "cheerful"]

    theme_tags = []
    for theme, keywords in THEME_KEYWORDS.items():
        if any(kw in all_text for kw in keywords):
            theme_tags.append(theme)
    if not theme_tags:
        theme_tags = ["daily_life"]

    scene_keywords = []
    for a in photo_analyses[:6]:
        hook = a.get("narrative_hook", a.get("scene", ""))
        if hook:
            scene_keywords.append(hook[:80])
    scene_summary = "; ".join(scene_keywords[:4]) if scene_keywords else "various life moments"

    return {
        "title": title,
        "caption": caption[:200],
        "scene_summary": scene_summary,
        "photo_count": len(photo_analyses),
        "mood_tags": mood_tags,
        "theme_tags": theme_tags,
        "suggested_themes": suggested_themes,
    }


# ---------------------------------------------------------------------------
# Template Matcher (collage mode)
# ---------------------------------------------------------------------------

def _score_template(template: dict, ctx: dict) -> float:
    score = 0.0

    pc_range = template.get("photo_count_range", [1, 9])
    pc = ctx["photo_count"]
    if pc_range[0] <= pc <= pc_range[1]:
        score += 30.0
    elif abs(pc - pc_range[0]) <= 1 or abs(pc - pc_range[1]) <= 1:
        score += 15.0
    else:
        score += 5.0

    tmood = set(template.get("mood", []))
    cmood = set(ctx["mood_tags"])
    overlap = len(tmood & cmood)
    if tmood:
        score += 25.0 * min(overlap / max(len(cmood), 1), 1.0)

    tthemes = set(template.get("theme_affinity", []))
    cthemes = set(ctx["theme_tags"])
    overlap = len(tthemes & cthemes)
    if tthemes:
        score += 25.0 * min(overlap / max(len(cthemes), 1), 1.0)

    style = template.get("style_category", "")
    if style in _RECENT_STYLES:
        recency = len(_RECENT_STYLES) - _RECENT_STYLES.index(style)
        score -= 20.0 * (recency / len(_RECENT_STYLES))
    else:
        score += 10.0

    score += random.uniform(0, 5.0)
    return score


def _match_template(templates: list[dict], ctx: dict) -> dict:
    if not templates:
        return {}
    scored = [(t, _score_template(t, ctx)) for t in templates]
    scored.sort(key=lambda x: -x[1])
    best = scored[0][0]
    style = best.get("style_category", "unknown")
    global _RECENT_STYLES
    _RECENT_STYLES.append(style)
    if len(_RECENT_STYLES) > _RECENT_STYLES_MAX:
        _RECENT_STYLES = _RECENT_STYLES[-_RECENT_STYLES_MAX:]
    return best


# ---------------------------------------------------------------------------
# Collage prompt builder
# ---------------------------------------------------------------------------

def _build_collage_prompt(template: dict, ctx: dict, aspect_ratio: str = "4:5") -> str:
    style_cat = template.get("style_category", "scrapbook")
    layout = template.get("layout_type", "scattered_polaroid")
    typo = template.get("typography_style", "handwritten_script")
    deco = template.get("decoration_level", "moderate")
    bg = template.get("background_type", "solid_color")
    palette = ", ".join(template.get("color_palette", ["warm tones"]))
    temp = template.get("color_temperature", "warm")
    vis_desc = template.get("visual_description", "")
    photo_count = min(ctx["photo_count"], 5)

    ar_instruction = {
        "4:5": "4:5 portrait orientation (1080x1350 pixels — Instagram feed optimal)",
        "1:1": "1:1 square (1080x1080 pixels — Instagram square format)",
    }.get(aspect_ratio, "4:5 portrait orientation (1080x1350 pixels)")

    prompt = f"""Generate an Instagram-style collage cover image that closely follows the visual style of the FIRST reference image (the style template).

**STYLE TEMPLATE TO MATCH**:
The first uploaded image is your style reference. Reproduce its aesthetic:
- Visual style: {vis_desc}
- Layout approach: {layout} (arrange photos in this manner)
- Typography: {typo} font style
- Decoration level: {deco}
- Background: {bg}
- Color palette: {palette} ({temp} temperature)
- Overall category: {style_cat}

**INSTAGRAM POST CONTENT**:
- Cover title text: "{ctx['title']}"
- Post mood: {', '.join(ctx['mood_tags'][:3])}
- Key scenes: {ctx['scene_summary']}
- Number of photos provided: {photo_count} (the images after the style template)

**GENERATION RULES**:

1. **Style Fidelity**: Match the style template's aesthetic closely — its layout structure, color scheme, decoration approach, and typography feel. This is the PRIMARY directive.

2. **Content Personalization**: Replace the template's placeholder content with this post's actual content:
   - Use "{ctx['title']}" as the main overlay text
   - Feature the provided photos as clearly visible photo thumbnails/frames within the collage
   - Add themed decorative elements (stickers, doodles, icons matching the content)

3. **Instagram Aesthetic**: This is for an Instagram post, so:
   - Make it thumb-stopping and visually appealing at small sizes
   - Use trendy social media design language (washi tape, polaroid frames, cute stickers, handwritten notes)
   - The overall feel should be like a collage template — fun, shareable, personal

4. **Photo Integration**: The photos (images after the style template) MUST appear as clearly visible, recognizable photo thumbnails/frames within the cover. Do NOT replace them with illustrations.

5. **Aspect Ratio**: {ar_instruction}

6. **Title Text**: Display "{ctx['title']}" in {typo} style — keep it short and punchy."""

    return prompt


def _build_fallback_prompt(ctx: dict, aspect_ratio: str = "4:5") -> str:
    ar_instruction = {
        "4:5": "4:5 portrait (1080x1350)",
        "1:1": "1:1 square (1080x1080)",
    }.get(aspect_ratio, "4:5 portrait")

    return f"""Create a visually stunning Instagram collage cover image.

**Title**: "{ctx['title']}"
**Mood**: {', '.join(ctx['mood_tags'][:3])}
**Scenes**: {ctx['scene_summary']}

Design a creative, eye-catching cover that features the uploaded photos as visible
thumbnails within the design. Use {ar_instruction} format. Display the title prominently.
Make it personal, trendy, and share-worthy — like a social media collage template."""


# ---------------------------------------------------------------------------
# Comic prompt builder
# ---------------------------------------------------------------------------

COMIC_IMAGE_PROMPT = """Generate a warm, hand-drawn illustration style comic strip with {panel_count} panels arranged in a grid layout. The style should be gentle watercolor-meets-digital-illustration, with soft warm tones, slightly rounded character designs, and cozy atmosphere — similar to a "slice of life" manga or children's picture book.

Overall theme: "{title}"
Scenes from the photos:
{panel_descriptions}

CRITICAL REQUIREMENTS:
- All {panel_count} panels must be in a SINGLE image, arranged as a {grid_layout} grid
- Each panel should have a thin white border/frame separating it
- Consistent character appearance across panels (same clothing, hair, build)
- Warm color palette: golden yellows, soft oranges, gentle greens, twilight purples
- Hand-drawn line quality with subtle texture
- No text or speech bubbles in the panels
- Aspect ratio: {aspect_ratio_desc}
- The overall mood should be warm, nostalgic, and life-affirming

Style anchor: A warm slice-of-life comic strip with gentle watercolor illustration style, evoking the feeling of a cherished photo album rendered as art."""


def _build_comic_prompt(ctx: dict, photo_analyses: List[dict], aspect_ratio: str = "4:5") -> str:
    panel_count = min(len(photo_analyses), 9)
    grid_map = {1: "1x1", 2: "1x2", 3: "1x3", 4: "2x2", 5: "2x3", 6: "2x3", 7: "2x4", 8: "2x4", 9: "3x3"}
    grid_layout = grid_map.get(panel_count, "2x3")

    ar_desc = {
        "4:5": "4:5 portrait (Instagram optimal)",
        "1:1": "1:1 square",
    }.get(aspect_ratio, "4:5 portrait")

    panel_descs = ""
    for i, a in enumerate(photo_analyses[:panel_count]):
        scene = a.get("scene", "a moment in life")
        mood = a.get("mood", "warm")
        action = a.get("action", "")
        location = a.get("location", "")
        panel_descs += f"\nPanel {i+1} ({mood}): {scene}. {action}. Setting: {location}."

    return COMIC_IMAGE_PROMPT.format(
        panel_count=panel_count,
        title=ctx["title"],
        panel_descriptions=panel_descs,
        grid_layout=grid_layout,
        aspect_ratio_desc=ar_desc,
    )


# ---------------------------------------------------------------------------
# Main generation functions
# ---------------------------------------------------------------------------

def generate_ins_cover(
    caption_content: dict,
    photo_analyses: List[dict],
    photo_paths: list[str],
    output_dir: str = ".",
    ref_images_dir: str = "",
    aspect_ratio: str = "4:5",
    style: str = "collage",
) -> Optional[str]:
    """Generate an INS cover image.

    Args:
        caption_content: Caption dict (cover_title, caption, hashtags, etc.)
        photo_analyses: Analysis dicts for photos
        photo_paths: Paths to photos
        output_dir: Where to save the generated cover
        ref_images_dir: Directory containing reference template images
        aspect_ratio: "4:5" or "1:1"
        style: "collage" (template-matched) or "comic" (hand-drawn illustration)

    Returns:
        Path to generated cover PNG, or None if generation failed.
    """
    if style == "comic":
        return _generate_comic_cover(caption_content, photo_analyses, photo_paths, output_dir, aspect_ratio)
    return _generate_collage_cover(caption_content, photo_analyses, photo_paths, output_dir, ref_images_dir, aspect_ratio)


def _generate_collage_cover(
    caption_content: dict,
    photo_analyses: List[dict],
    photo_paths: list[str],
    output_dir: str,
    ref_images_dir: str,
    aspect_ratio: str,
) -> Optional[str]:
    cfg = _load_config()
    client = _get_client(cfg)
    gen_model = cfg.get("compass_api", {}).get("generation_model", "gemini-3.1-flash-image-preview")

    templates = _load_template_library()
    ctx = _extract_cover_context(caption_content, photo_analyses)

    if not ref_images_dir:
        ref_images_dir = os.path.join(SCRIPT_DIR, "cover_references")

    if templates:
        template = _match_template(templates, ctx)
        template_file = template.get("file", "")
        template_path = os.path.join(ref_images_dir, template_file) if template_file else ""

        print(f"  Template matched: [{template.get('style_category', '?')}] "
              f"{template.get('id', '?')} — {template_file[:40]}...")
        print(f"    Mood: {template.get('mood', [])[:3]}, "
              f"Layout: {template.get('layout_type', '?')}, "
              f"Palette: {template.get('color_palette', [])[:3]}")

        prompt = _build_collage_prompt(template, ctx, aspect_ratio)
    else:
        template_path = ""
        prompt = _build_fallback_prompt(ctx, aspect_ratio)
        print("  [WARN] No template library found, using fallback prompt")

    ref_count = min(len(photo_paths), 5)
    parts: list[types.Part] = []

    if template_path and os.path.exists(template_path):
        try:
            tpl_data, tpl_mime = _load_image_bytes(template_path, max_pixels=1000 * 1000)
            parts.append(types.Part.from_bytes(data=tpl_data, mime_type=tpl_mime))
        except Exception as e:
            print(f"  [WARN] Failed to load template image: {e}")

    for rp in photo_paths[:ref_count]:
        try:
            img_data, mime = _load_image_bytes(rp)
            parts.append(types.Part.from_bytes(data=img_data, mime_type=mime))
        except Exception as e:
            print(f"  [WARN] Failed to load photo {rp}: {e}")

    parts.append(types.Part.from_text(text=prompt))

    tpl_label = "1 template + " if template_path else ""
    print(f"  Generating collage cover ({aspect_ratio}) with {tpl_label}{ref_count} photos via {gen_model}...")

    return _call_gemini_image(client, gen_model, parts, output_dir, "cover")


def _generate_comic_cover(
    caption_content: dict,
    photo_analyses: List[dict],
    photo_paths: list[str],
    output_dir: str,
    aspect_ratio: str,
) -> Optional[str]:
    cfg = _load_config()
    client = _get_client(cfg)
    gen_model = cfg.get("compass_api", {}).get("generation_model", "gemini-3.1-flash-image-preview")

    ctx = _extract_cover_context(caption_content, photo_analyses)
    prompt = _build_comic_prompt(ctx, photo_analyses, aspect_ratio)

    parts: list[types.Part] = []
    ref_count = min(len(photo_paths), 9)
    for rp in photo_paths[:ref_count]:
        try:
            img_data, mime = _load_image_bytes(rp)
            parts.append(types.Part.from_bytes(data=img_data, mime_type=mime))
        except Exception as e:
            print(f"  [WARN] Failed to load photo {rp}: {e}")

    parts.append(types.Part.from_text(text=prompt))

    panel_count = min(len(photo_analyses), 9)
    print(f"  Generating comic cover ({aspect_ratio}) with {panel_count} panels, {ref_count} ref photos via {gen_model}...")

    return _call_gemini_image(client, gen_model, parts, output_dir, "comic")


def _call_gemini_image(client, model: str, parts: list, output_dir: str, prefix: str) -> Optional[str]:
    """Shared Gemini image generation call with retry logic."""
    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[types.Content(role="user", parts=parts)],
                config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
            )
        except Exception as e:
            if attempt < max_retries:
                print(f"  [RETRY {attempt+1}/{max_retries}] Error: {e}")
                time.sleep(2)
                continue
            print(f"  ERROR: Image generation failed after {max_retries+1} attempts: {e}")
            return None

        if not response.candidates:
            if attempt < max_retries:
                print(f"  [RETRY {attempt+1}/{max_retries}] No candidates, retrying...")
                time.sleep(2)
                continue
            print("  No candidates returned")
            return None

        for part in response.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                mime_out = part.inline_data.mime_type or "image/png"
                ext = ".png" if "png" in mime_out else ".webp" if "webp" in mime_out else ".png"
                filename = f"{prefix}_{int(time.time())}_{uuid.uuid4().hex[:6]}{ext}"
                filepath = os.path.join(output_dir, filename)
                os.makedirs(output_dir, exist_ok=True)
                with open(filepath, "wb") as f:
                    f.write(part.inline_data.data)
                size_kb = len(part.inline_data.data) / 1024
                print(f"  Cover saved: {os.path.abspath(filepath)} ({size_kb:.1f} KB)")
                return os.path.abspath(filepath)

        if attempt < max_retries:
            print(f"  [RETRY {attempt+1}/{max_retries}] No image in response, retrying...")
            time.sleep(2)
            continue

    print("  No image in response after retries")
    return None
