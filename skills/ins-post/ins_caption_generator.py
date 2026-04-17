#!/usr/bin/env python3
"""INS caption generator — transforms photo analysis into Instagram-style caption + hashtags.

Generates: cover_title, caption (with emojis), hashtags, mood_emoji, suggested_themes.
All content must be grounded in actual photo content — no fabrication allowed.
"""

import json
import os
import sys
from typing import Dict, List, Optional

from google import genai
from google.genai import types

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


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


INS_CAPTION_PROMPT = """You are a lifestyle Instagram content creator with a talent for engaging, relatable captions. Based on the following photo analysis data, generate an Instagram post caption.

**Core requirements**:
1. All content must be strictly based on real scenes described in the photo analysis — never fabricate
2. Writing style: casual, warm, conversational — like sharing moments with friends, NOT formal prose
3. Sprinkle emojis naturally (3-8 per caption) — not forced, not excessive
4. Include a catchy opening line that hooks scrollers
{theme_instruction}
{language_instruction}

**Photo analysis data (all photos)**:
{analysis_json}

**Photos that will appear in the INS post**:
{highlights_json}

**Output the following JSON structure**:

```json
{{
  "cover_title": "A short catchy title (2-5 words) for the cover image overlay — punchy, Instagram-worthy",
  "caption": "The full Instagram caption text. 3-6 sentences. Conversational, with personality. Include line breaks for readability. End with a call-to-action or question to boost engagement.",
  "hashtags": ["hashtag1", "hashtag2", "up to 15 relevant hashtags without # symbol"],
  "mood_emoji": "one emoji that captures the overall mood",
  "suggested_themes": ["theme1", "theme2", "theme3"]
}}
```

**Caption style guide**:
- Start with a hook: a feeling, a question, or a bold statement
- Middle: 2-3 sentences describing the moment/experience with sensory details
- End: a reflection, question, or call-to-action ("Have you ever...?", "Tag someone who...")
- Use line breaks (\\n\\n) between sections for readability
- Hashtags should mix: 5 popular general ones + 5 niche/specific ones + 5 location/theme ones
- Keep the tone personal — use "I" and share genuine feelings

**Title style guide**:
- 2-5 words maximum
- Can be bilingual for style (e.g., "Chengdu Vibes", "味蕾冒险", "Golden Hour Magic")
- Must be creative and distinctive — avoid clichés like "beautiful day" or "happy moment"

Output only the JSON, nothing else."""


LANGUAGE_INSTRUCTIONS = {
    "zh": """
**Language requirement**: Write ALL text (cover_title, caption, suggested_themes) in Simplified Chinese.
Hashtags can be bilingual. Use warm, casual Chinese style — like a Xiaohongshu post.""",
    "en": """
**Language requirement**: Write all text in English.""",
    "bilingual": """
**Language requirement**: Write a bilingual caption — Chinese first, then English translation separated by a line break.
Cover title can be in either language or bilingual.""",
    "auto": """
**Language requirement**: Detect the most natural language from the scene content.
If scenes contain Chinese locations, food, or cultural elements, default to Chinese with occasional English phrases.
Otherwise use English. Hashtags can always be bilingual.""",
}


def _detect_lang(text: str) -> str:
    if not text:
        return "auto"
    cjk = sum(1 for c in text if '\u4e00' <= c <= '\u9fff' or '\u3400' <= c <= '\u4dbf')
    return "zh" if cjk / max(len(text.replace(" ", "")), 1) > 0.15 else "en"


def generate_ins_caption(
    all_analyses: List[dict],
    selected_photos: List[dict],
    date_str: Optional[str] = None,
    user_theme: Optional[str] = None,
    language: str = "auto",
) -> dict:
    """Generate INS caption from photo analyses.

    Args:
        all_analyses: Full analysis list (for context)
        selected_photos: Photos that will appear in the INS post
        date_str: Date string for context
        user_theme: Optional user-specified theme keyword
        language: Output language ('auto', 'zh', 'en', 'bilingual')

    Returns:
        Caption dict with cover_title, caption, hashtags, mood_emoji, suggested_themes
    """
    from datetime import date
    if not date_str:
        date_str = date.today().strftime("%Y-%m-%d")

    cfg = _load_config()
    client = _get_client(cfg)
    model = cfg.get("compass_api", {}).get("understanding_model", "gemini-3-pro-image-preview")

    analysis_summary = []
    for a in all_analyses[:30]:
        analysis_summary.append({
            "scene": a.get("scene", ""),
            "mood": a.get("mood", ""),
            "location": a.get("location", ""),
            "action": a.get("action", ""),
        })

    selected_detail = []
    for i, h in enumerate(selected_photos):
        selected_detail.append({
            "index": i,
            "scene": h.get("scene", ""),
            "people": h.get("people", ""),
            "action": h.get("action", ""),
            "mood": h.get("mood", ""),
            "location": h.get("location", ""),
            "objects": h.get("objects", ""),
            "narrative_hook": h.get("narrative_hook", ""),
            "score": h.get("score", 0),
        })

    if language == "auto" and user_theme:
        detected = _detect_lang(user_theme)
        if detected == "zh":
            language = "zh"

    theme_instruction = ""
    if user_theme:
        theme_instruction = f"""
5. **User requested theme**: '{user_theme}'. Prioritize this theme in the title and caption.
   If fewer than 2 photos match this theme, ignore it and use the best theme from actual content.
   In that case, suggested_themes becomes especially important."""

    language_instruction = LANGUAGE_INSTRUCTIONS.get(language, LANGUAGE_INSTRUCTIONS["auto"])

    prompt = INS_CAPTION_PROMPT.format(
        analysis_json=json.dumps(analysis_summary, ensure_ascii=False, indent=2),
        highlights_json=json.dumps(selected_detail, ensure_ascii=False, indent=2),
        theme_instruction=theme_instruction,
        language_instruction=language_instruction,
    )

    try:
        response = client.models.generate_content(
            model=model,
            contents=[types.Content(role="user", parts=[types.Part.from_text(text=prompt)])],
            config=types.GenerateContentConfig(response_modalities=["TEXT"], temperature=0.8),
        )
    except Exception as e:
        print(f"ERROR: Caption generation failed: {e}")
        return _fallback_caption(selected_photos, date_str, language)

    text = ""
    for part in response.candidates[0].content.parts:
        if part.text:
            text += part.text

    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    try:
        caption = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                caption = json.loads(text[start:end+1])
            except json.JSONDecodeError:
                print(f"  [WARN] Failed to parse caption JSON, using fallback")
                return _fallback_caption(selected_photos, date_str, language)
        else:
            return _fallback_caption(selected_photos, date_str, language)

    caption["_language"] = language
    caption["_date"] = date_str
    caption["_photo_count"] = len(selected_photos)
    return caption


def _fallback_caption(photos: List[dict], date_str: str, language: str = "auto") -> dict:
    """Minimal fallback when LLM generation fails."""
    if language in ("zh", "auto"):
        return {
            "cover_title": "\u4eca\u65e5\u968f\u624b\u62cd",
            "caption": "\u751f\u6d3b\u4e2d\u7684\u7f8e\u597d\u77ac\u95f4\uff0c\u503c\u5f97\u88ab\u8bb0\u5f55\u4e0b\u6765 \u2728",
            "hashtags": ["dailylife", "photooftheday", "moments", "\u65e5\u5e38\u751f\u6d3b", "\u968f\u624b\u62cd"],
            "mood_emoji": "\u2728",
            "suggested_themes": ["\u65e5\u5e38\u751f\u6d3b", "\u968f\u624b\u62cd", "\u751f\u6d3b\u8bb0\u5f55"],
            "_language": language,
            "_date": date_str,
            "_photo_count": len(photos),
        }
    return {
        "cover_title": "Today's Moments",
        "caption": "Life's beautiful little moments, worth remembering \u2728",
        "hashtags": ["dailylife", "photooftheday", "moments", "lifestyle", "memories"],
        "mood_emoji": "\u2728",
        "suggested_themes": ["daily_life", "moments", "lifestyle"],
        "_language": language,
        "_date": date_str,
        "_photo_count": len(photos),
    }
