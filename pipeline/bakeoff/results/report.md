# irl. extraction bake-off (Q4)

**Data: 50 labelled SAMPLE posts written for testing, not real posts** (see bakeoff/build_sample_set.py). Re-run on real posts once the collectors have API access. The free `rules` baseline was written alongside this sample, so its scores here flatter it.

Targets from the spec (P3): valid JSON for 100% of calls; at least 90% correct is_event and 85% correct start time.

## Configurations that ran

| Configuration | Valid JSON | is_event | Start time | Start time (poster-only posts) | Title | Venue | Price | Cost per 1,000 posts | Seconds per post (mean / p95) |
|---|---|---|---|---|---|---|---|---|---|
| rules+none | 100.0% | 76.0% | 47.1% | 0.0% | 20.6% | 38.2% | 50.0% | $0.00 | 0.0 / 0.0 |
| rules+rapidocr | 100.0% | 94.0% | 82.4% | 85.7% | 20.6% | 38.2% | 64.7% | $0.00 | 0.1 / 0.41 |

Poster text reader accuracy (characters matching the poster, all posters):

- rapidocr: 96.1%

## Configurations that need a key before they can run

| Configuration | Needs | Estimated cost per 1,000 posts | Estimated cost of this 50-post run |
|---|---|---|---|
| anthropic:claude-haiku-5-5+none | ANTHROPIC_API_KEY (or `ant auth login`) | $0.15 | $0.0086 |
| anthropic:claude-haiku-5-5+rapidocr | ANTHROPIC_API_KEY (or `ant auth login`) | $0.15 | $0.0086 |
| anthropic:claude-haiku-5-5+model | ANTHROPIC_API_KEY (or `ant auth login`) | $0.19 | $0.0107 |
| anthropic:claude-haiku-5-5+google_vision | ANTHROPIC_API_KEY (or `ant auth login`), GOOGLE_VISION_API_KEY | $0.15 | $0.0086 |
| anthropic:claude-sonnet-5-6+rapidocr | ANTHROPIC_API_KEY (or `ant auth login`) | $3.01 | $0.1728 |
| anthropic:claude-sonnet-5-6+model | ANTHROPIC_API_KEY (or `ant auth login`) | $3.71 | $0.2136 |
| anthropic:claude-opus-5-6+model | ANTHROPIC_API_KEY (or `ant auth login`) | $7.43 | $0.4271 |

Estimates count about 4 characters per token, about 1,070 tokens per 800 x 1,000 poster sent to a model, and 120 output tokens per post, at the prices in bakeoff/pricing.json. They are not measured.

## Duplicate merging (P5), local embedder, labelled fields

7 true duplicate pairs among 561 event pairs. Spec target: at least 90% of true duplicates merged and under 2% wrong merges. A pair merges when the venue matches, the starts are within 60 minutes, and title similarity reaches the threshold.

| Title similarity threshold | Duplicates merged | Wrong merges |
|---|---|---|
| 0.5 | 71.4% | 0 (0.0%) |
| 0.6 | 71.4% | 0 (0.0%) |
| 0.7 | 71.4% | 0 (0.0%) |
| 0.75 | 14.3% | 0 (0.0%) |
| 0.8 | 14.3% | 0 (0.0%) |
| 0.85 | 14.3% | 0 (0.0%) |
| 0.9 | 14.3% | 0 (0.0%) |
