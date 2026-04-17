# Test Record — 2026-04-17

Test photos source: `/Users/yufei/Documents/Claude_Code/looki测试/` (~98 Chengdu trip photos)

## Chinese Tests (`test_outputs/`)

| # | Scenario | Photos | Parameters | Cover Style | Title |
|---|----------|--------|------------|-------------|-------|
| 1 | Food (waiting) | 1 | `--theme food --language zh` | collage 4:5 | 干饭倒计时 |
| 2 | River walk | 1 | `--theme travel --language bilingual` | collage 4:5 | 治愈系漫步 Serene Escape |
| 3 | Hotpot feast | 9 | `--aspect-ratio 1:1` | collage 1:1 | 慢熬人间烟火 Cozy Hotpot |
| 4 | Leshan Buddha | 1 | `--language en` | collage 4:5 | Centuries in Stone |
| 5 | Chengdu citywalk | 7 | `--style comic` | comic 4:5 | 漫步成都 微醺Citywalk |

## English Tests (`test_outputs_en/`)

| # | Scenario | Photos | Parameters | Cover Style | Title |
|---|----------|--------|------------|-------------|-------|
| 1 | Food (waiting) | 1 | `--theme food --language en` | collage 4:5 | Calm Before the Feast |
| 2 | Rainy old street | 1 | `--theme travel --language en` | collage 4:5 | Quiet City Contrasts |
| 3 | Hotpot feast | 9 | `--aspect-ratio 1:1 --language en` | collage 1:1 | Clay Pot Comforts |
| 4 | Temple architecture | 1 | `--language en` | collage 4:5 | Ancient Roofs, Modern Crowds |
| 5 | Chengdu citywalk | 7 | `--style comic --language en` | comic 4:5 | Flavors & Fairy Lights |

## Quality Checklist

| Criterion | ZH Tests | EN Tests |
|-----------|----------|----------|
| Caption tone: casual/conversational | Pass | Pass |
| Emoji count: 3-8 per post | Pass (3-6) | Pass (4-6) |
| Hashtag count: 15 per post | Pass | Pass |
| CTA (interactive ending) | Pass (all 5) | Pass (all 5) |
| Cover aspect ratio correct | Pass | Pass |
| Photos visible in cover (not replaced by illustration) | Pass (collage) | Pass (collage) |
| Template style matches theme | Pass | Pass |
| Comic style: multi-panel narrative | Pass (6 panels) | Pass (6 panels) |
| 1:1 square cover | Pass | Pass |
| Bilingual mode: separate paragraphs | Pass (test 2) | N/A |

## Known Limitations

- Template matching sometimes picks the same template for similar content (minimalist_magazine appeared twice in EN tests)
- Comic mode generates ~2MB images (larger than collage ~1.5MB)
- Single-photo covers rely heavily on template style for visual interest
- Compass API endpoint is internal (beeai.test.shopee.io), not publicly accessible
