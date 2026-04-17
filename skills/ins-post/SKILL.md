---
name: ins-post
description: >-
  Instagram post generator. Analyze photos with Gemini 3 Pro, generate casual
  INS caption with hashtags and emojis, create 4:5 or 1:1 collage cover via
  template-matched Gemini 3.1 Flash Image. Supports comic style cover as
  alternative. 1-9 photos, theme keywords, language selection (auto/zh/en/bilingual).
argument-hint: <image_directory_or_file>
metadata:
  execution_mode: sandbox
---

# Instagram Post Maker

Generate Instagram-style content from photos: AI-generated collage cover + casual caption with hashtags. Analyzes photos using Gemini 3 Pro, generates a template-matched cover via Gemini 3.1 Flash Image, and produces an engaging caption with emojis and hashtags.

## When to Use

Trigger this skill when the user:
- Asks to create an Instagram post, INS content, or social media post
- Wants a collage cover with caption for photo sharing
- Says "make an IG post", "generate INS content", "create a social media post"
- Provides photos and asks for INS-style cover + caption

## Usage

```bash
python3 <SKILL_DIR>/main.py <image_dir_or_files> \
    [--output ins_post.md] \
    [--theme "food"] \
    [--language auto|zh|en|bilingual] \
    [--aspect-ratio 4:5|1:1] \
    [--style collage|comic] \
    [--select] [--max-photos 9] \
    [--skip-cover]
```

### Arguments

| Arg | Description | Default |
|-----|-------------|---------|
| `input` | Image directory or file path | required |
| `--output` | Save result as markdown file | stdout only |
| `--theme` | Theme keyword (e.g., "food", "travel") | auto |
| `--language` | Caption language | `auto` |
| `--aspect-ratio` | Cover ratio: `4:5` or `1:1` | `4:5` |
| `--style` | Cover style: `collage` or `comic` | `collage` |
| `--select` | Enable diversity-optimized photo selection | use all photos |
| `--max-photos` | Max photos when `--select` enabled (1-9) | 9 |
| `--skip-cover` | Skip cover generation | false |

### Photo Selection

By default, ALL uploaded photos are used (no filtering). Add `--select` to enable diversity-optimized selection of top N photos.

### Cover Styles

- **collage** (default): Template-matched INS-style collage from 89-template library
- **comic**: Warm hand-drawn illustration style multi-panel comic

### Output

Rich text output to stdout (and optional .md file):
- Cover image path
- Caption text (ready to copy-paste)
- Hashtag list
- Summary (theme, language, template info)
