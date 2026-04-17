#!/usr/bin/env python3
"""Instagram Post Maker — main entry point.

Usage:
    python3 main.py <image_dir_or_files> [--output ins_post.md] [--theme "food"]
        [--aspect-ratio 4:5] [--language auto] [--style collage] [--select] [--max-photos 9]

Workflow (default — all photos):
    1. Collect images (use all)
    2. Analyze photos via Gemini 3 Pro
    3. Generate INS caption + hashtags
    4. Generate INS cover image (collage or comic)
    Output: Rich text result

Workflow (--select — curated):
    1. Collect images
    2. Analyze photos via Gemini 3 Pro
    3. Diversity-optimized highlight selection
    4. Generate INS caption + hashtags
    5. Generate INS cover image
    Output: Rich text result
"""

import argparse
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from image_analyzer import analyze_photos, select_highlights, PhotoAnalysis, extract_photo_date
from ins_caption_generator import generate_ins_caption
from ins_cover_generator import generate_ins_cover

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def collect_images(path: str) -> list[str]:
    """Collect image file paths from a directory or file argument."""
    if os.path.isdir(path):
        files = sorted([
            os.path.join(path, f) for f in os.listdir(path)
            if os.path.splitext(f)[1].lower() in IMAGE_EXTS
        ])
        return files
    elif os.path.isfile(path):
        return [path]
    else:
        print(f"ERROR: Path not found: {path}")
        return []


def analysis_to_dict(a: PhotoAnalysis) -> dict:
    return {
        "file": a.file_path,
        "scene": a.scene,
        "people": a.people,
        "action": a.action,
        "mood": a.mood,
        "location": a.location,
        "time_of_day": a.time_of_day,
        "objects": a.objects,
        "narrative_hook": a.narrative_hook,
        "score": a.score.composite,
        "tier": a.score.tier,
    }


def _detect_lang(text):
    if not text:
        return "auto"
    cjk = sum(1 for c in text if '\u4e00' <= c <= '\u9fff' or '\u3400' <= c <= '\u4dbf')
    return "zh" if cjk / max(len(text.replace(" ", "")), 1) > 0.15 else "auto"


def render_richtext(caption_content: dict, cover_path: str, photo_count: int,
                    template_info: str, style: str) -> str:
    """Render the INS post result as rich text (Markdown)."""
    title = caption_content.get("cover_title", "INS Post")
    caption = caption_content.get("caption", "")
    hashtags = caption_content.get("hashtags", [])
    mood_emoji = caption_content.get("mood_emoji", "")
    suggested = caption_content.get("suggested_themes", [])
    language = caption_content.get("_language", "auto")

    lines = []
    lines.append(f"## {mood_emoji} INS Post: {title}\n")

    lines.append("### Cover")
    if cover_path:
        lines.append(f"![INS Cover]({cover_path})")
        lines.append(f"Style: {style} | Aspect ratio: {caption_content.get('_aspect_ratio', '4:5')}")
    else:
        lines.append("Cover generation failed")
    lines.append("")

    lines.append("### Caption")
    lines.append("")
    lines.append(caption)
    lines.append("")

    lines.append("### Hashtags")
    lines.append("")
    hashtag_text = " ".join(f"#{tag}" for tag in hashtags)
    lines.append(hashtag_text)
    lines.append("")

    lines.append("### Summary")
    lines.append(f"- Photos used: {photo_count}")
    lines.append(f"- Language: {language}")
    lines.append(f"- Cover style: {style}")
    if template_info:
        lines.append(f"- Template: {template_info}")
    if suggested:
        lines.append(f"- Try other themes: {', '.join(suggested)}")
    lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Instagram Post Maker")
    parser.add_argument("input", help="Image directory or file path")
    parser.add_argument("--output", default=None, help="Output markdown file path (default: stdout only)")
    parser.add_argument("--theme", default=None, help="Theme keyword to guide generation")
    parser.add_argument("--language", default="auto", choices=["auto", "zh", "en", "bilingual"],
                        help="Caption language (default: auto-detect)")
    parser.add_argument("--aspect-ratio", default="4:5", choices=["4:5", "1:1"],
                        help="Cover aspect ratio (default: 4:5)")
    parser.add_argument("--style", default="collage", choices=["collage", "comic"],
                        help="Cover style: collage (template-matched) or comic (hand-drawn)")
    parser.add_argument("--select", action="store_true",
                        help="Enable diversity selection (default: use all photos)")
    parser.add_argument("--max-photos", type=int, default=9,
                        help="Max photos when --select is enabled (1-9)")
    parser.add_argument("--skip-cover", action="store_true",
                        help="Skip cover generation, only generate caption")
    parser.add_argument("--output-dir", default=None,
                        help="Directory for generated cover image (default: current dir)")
    parser.add_argument("--save-analysis", default=None,
                        help="Save analysis JSON to file")
    args = parser.parse_args()

    print("=" * 60)
    print("  INS POST MAKER v1.0")
    print("=" * 60)

    # Step 1: Collect images
    image_paths = collect_images(args.input)
    if not image_paths:
        print("No images found.")
        sys.exit(1)

    use_select = args.select
    total_steps = 5 if use_select else 4
    step = 1

    print(f"\n[{step}/{total_steps}] Found {len(image_paths)} images")
    if not use_select:
        print(f"  Mode: use all photos (add --select for curated mode)")
    else:
        print(f"  Mode: curated (selecting top {min(args.max_photos, len(image_paths))})")
    step += 1

    # Step 2: Analyze photos
    print(f"\n[{step}/{total_steps}] Analyzing photos with Gemini 3 Pro...")
    analyses = analyze_photos(image_paths)
    print(f"  Analyzed {len(analyses)} photos")
    step += 1

    all_dicts = [analysis_to_dict(a) for a in analyses]

    # Step 2.5 (optional): Diversity selection
    if use_select:
        max_hl = min(max(args.max_photos, 1), 9)
        effective_max = min(max_hl, len(analyses))
        print(f"\n[{step}/{total_steps}] Selecting top {effective_max} highlights...")
        selected = select_highlights(analyses, effective_max)
        print(f"  Selected {len(selected)} highlights:")
        for i, h in enumerate(selected):
            print(f"    #{i+1} [{h.score.tier}] {h.score.composite:.1f} — {h.scene}")
        step += 1
    else:
        selected = analyses[:9]

    selected_dicts = [analysis_to_dict(a) for a in selected]
    selected_paths = [a.file_path for a in selected]

    if args.save_analysis:
        with open(args.save_analysis, "w", encoding="utf-8") as f:
            json.dump({"all": all_dicts, "selected": selected_dicts}, f, ensure_ascii=False, indent=2)
        print(f"  Analysis saved to {args.save_analysis}")

    # Detect date
    date_str = None
    for p in image_paths:
        date_str = extract_photo_date(p)
        if date_str:
            break

    # Detect language from theme
    language = args.language
    if language == "auto" and args.theme:
        detected = _detect_lang(args.theme)
        if detected != "auto":
            language = detected

    if args.theme:
        print(f"\n  Theme: '{args.theme}' | Language: {language}")

    # Step 3: Generate INS caption
    print(f"\n[{step}/{total_steps}] Generating INS caption...")
    caption_content = generate_ins_caption(
        all_dicts, selected_dicts,
        date_str=date_str,
        user_theme=args.theme,
        language=language,
    )
    caption_content["_aspect_ratio"] = args.aspect_ratio
    print(f"  Title: {caption_content.get('cover_title', '?')}")
    print(f"  Hashtags: {len(caption_content.get('hashtags', []))} tags")

    suggested = caption_content.get("suggested_themes", [])
    if suggested:
        print(f"  Suggested themes: {', '.join(suggested)}")
    step += 1

    # Step 4: Generate INS cover
    output_dir = args.output_dir or os.getcwd()
    os.makedirs(output_dir, exist_ok=True)
    cover_path = None
    template_info = ""

    if not args.skip_cover:
        print(f"\n[{step}/{total_steps}] Generating INS cover ({args.style}, {args.aspect_ratio})...")
        cover_path = generate_ins_cover(
            caption_content, selected_dicts, selected_paths,
            output_dir=output_dir,
            aspect_ratio=args.aspect_ratio,
            style=args.style,
        )
        if cover_path:
            print(f"  Cover generated: {cover_path}")
        else:
            print(f"  Cover generation failed")
    else:
        print(f"\n  [SKIP] Cover generation skipped")

    # Output: Rich text result
    richtext = render_richtext(
        caption_content, cover_path,
        photo_count=len(selected),
        template_info=template_info,
        style=args.style,
    )

    print(f"\n{'=' * 60}")
    print(richtext)
    print(f"{'=' * 60}")

    if args.output:
        abs_out = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(abs_out) or ".", exist_ok=True)
        with open(abs_out, "w", encoding="utf-8") as f:
            f.write(richtext)
        print(f"\n  Saved to: {abs_out}")

    if cover_path:
        print(f"\n>>> COVER IMAGE: {cover_path}")
    print(f">>> Caption and hashtags are ready to copy-paste to Instagram")


if __name__ == "__main__":
    main()
