# Changelog

## v0.1.0 — 2026-04-17 (Archive: feature-complete prototype)

### Overview
Instagram-style content generator based on `image_blog` + `image_blog_with_cover`. Takes user photos, generates INS collage cover + casual caption with hashtags and emojis.

### New Files
| File | Description |
|------|-------------|
| `skills/ins-post/main.py` | CLI entry point. 4-step pipeline: collect → analyze → caption → cover |
| `skills/ins-post/ins_caption_generator.py` | INS caption generator (replaces blog_generator.py). Casual tone, emoji, hashtags, CTA |
| `skills/ins-post/ins_cover_generator.py` | INS cover generator. Collage + comic dual mode, 4:5/1:1 aspect ratio |
| `skills/ins-post/SKILL.md` | Claude Code skill descriptor |
| `SKILL.md` | Top-level skill descriptor |
| `install.sh` | One-click installation script |
| `.gitignore` | Ignores config.json, generated covers, pycache |

### Reused Files (from image_blog_with_cover, zero changes)
| File | Description |
|------|-------------|
| `skills/ins-post/image_analyzer.py` | Gemini 3 Pro photo analysis with PhotoScore/PhotoAnalysis dataclasses |
| `skills/ins-post/template_library.json` | 89 pre-analyzed cover style templates |
| `skills/ins-post/build_template_library.py` | One-time template metadata builder |
| `skills/ins-post/config.json.example` | Compass API config template |
| `skills/ins-post/requirements.txt` | google-genai + Pillow (removed playwright) |

### Key Design Decisions

1. **Output: rich text only** — No HTML/PNG rendering. Stdout + optional .md file with cover path, caption, hashtags, summary.

2. **Default: all photos** — Skip diversity selection by default. All uploaded photos are used. `--select` flag enables curated mode.

3. **Dual cover style** — `--style collage` (default, template-matched INS collage) and `--style comic` (warm hand-drawn illustration multi-panel).

4. **Aspect ratio** — 4:5 (default, INS portrait) or 1:1 (square). Changed from original 16:9 blog header.

5. **Caption tone** — Casual, conversational, friend-sharing style. Temperature 0.8 (vs blog's 0.7). 3-8 emojis, up to 15 hashtags, CTA at end.

6. **Language modes** — auto/zh/en/bilingual (4 modes vs blog's 2).

### Architecture

```
main.py
  ├── image_analyzer.py          (Gemini 3 Pro → PhotoAnalysis[])
  ├── ins_caption_generator.py   (Gemini 3 Pro → caption + hashtags)
  └── ins_cover_generator.py     (Gemini 3.1 Flash Image → cover PNG)
       ├── collage mode: template_library.json → match → generate
       └── comic mode: storyboard → multi-panel illustration
```

### API Dependencies
- **Gemini 3 Pro** (`gemini-3.0-pro`): Photo analysis + caption generation
- **Gemini 3.1 Flash Image** (`gemini-3.1-flash-image-preview`): Cover image generation
- **Compass API** (`beeai.test.shopee.io`): Custom Gemini endpoint

### CLI
```bash
python3 main.py <input> [--output file.md] [--theme "food"] [--language en]
    [--aspect-ratio 4:5|1:1] [--style collage|comic]
    [--select] [--max-photos 9] [--skip-cover]
```
