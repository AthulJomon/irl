# irl. pipeline

The ingestion pipeline from the MVP spec (tasks P1 to P8): it turns posts and listings into pins.

| Stage | What it does | Code |
|---|---|---|
| 1. Sources | Accounts and feeds we read, with a reputation, set by hand in Phase 0 | `irl_pipeline/sources.py` |
| 2. Collect | Official APIs and partner feeds only, into `raw_posts`; partners every 30 min, the rest every 2 h | `irl_pipeline/collectors/` |
| 3. Extract | Caption plus poster text into a checked JSON draft; dates resolved in Asia/Kolkata | `irl_pipeline/extract/` |
| 4. Place and merge | Venue via Google Places (Bengaluru only), then attach to an event or make a pending one | `place.py`, `merge.py` |
| 5. Trust and publish | Score from source reputation, mentions, verification, confirms and flags; live at 0.7 | `trust.py` |
| Feedback | Going and confirm raise a source's reputation, upheld flags lower it | `feedback.py` |

Each stage reads what the previous one wrote in Postgres and writes its own, so any stage can be re-run alone.
The jobs run on the API's Celery app (`irl_api.worker`), so one worker runs the pipeline and the API's lifecycle job.

## Run it

```bash
pip install -e backend -e "pipeline[dev,ocr]"
cd backend && alembic upgrade head          # includes migration 0002 for the pipeline
python -m irl_pipeline.sources load ../pipeline/sources.sample.json
celery -A irl_pipeline.worker worker --beat --loglevel=info
```

Or with Docker, from the repository root:
`docker compose -f backend/docker-compose.yml -f pipeline/docker-compose.pipeline.yml up --build`.

Useful commands (run from `backend/`, where the API's `.env` lives):

- `python -m irl_pipeline.sources list`: each source's health, last run and last error.
- `python -m irl_pipeline.sources collect reddit r/bangalore`: one collect now, without the queue.
- `python -m irl_pipeline.deadletter` and `... retry <id>`: jobs that failed 3 times.

## What Athul needs to provide

Nothing is required to run the tests or the free baseline. For real use:

| What | Where it goes | Needed for |
|---|---|---|
| Extractor choice (Q4) after the bake-off | `EXTRACTOR`, `EXTRACTOR_MODEL`, `OCR` | Stage 3 with a model |
| `ANTHROPIC_API_KEY` (or `ant auth login` on the server), and/or OpenAI or Gemini keys | `.env` | Model extraction and the paid bake-off runs |
| `GOOGLE_VISION_API_KEY` (optional) | `.env` | The Google Vision poster reader |
| `GOOGLE_PLACES_API_KEY` | `backend/.env` | Stage 4 (without it, posts wait as `unplaced`) |
| Reddit app client id and secret, and a contact in the User-Agent | `.env` | The Reddit collector |
| Each partner's Instagram user id and long-lived token (from Meta's Instagram API, after the partner grants access) | token in an env var, named in the source's `token_env` | Partner Instagram |
| Partner listing feed URLs (.ics, schema.org page or JSON) that the partner agreed to share | the source's `config.feed_url` | Listings |
| `X_BEARER_TOKEN` (paid; the spec puts X later) | `.env` | X |

Keys never go in the database or the repository: a source's config names the environment variable that holds its token.

## The model bake-off (Q4)

`python bakeoff/run.py` compares extractors and poster readers on labelled posts and writes `bakeoff/results/report.md`.
See `bakeoff/README.md`.

## Decisions and defaults in the code

- **Model and OCR not chosen.** `EXTRACTOR=rules` is a free regex baseline, not for production. Claude, OpenAI and
  Gemini sit behind the same interface (`extract/models.py`); poster readers are none, RapidOCR (free, local),
  Google Vision, or the model reading the poster image itself.
- **Valid JSON.** Every reply is checked against one fixed schema (`extract/schema.py`), retried once, and
  marked `failed` rather than stored if it still does not match. Claude uses structured outputs.
- **Not events:** model says so, no date, or the start is already past. Confidence under 0.6 keeps the event
  pending for review.
- **Merging thresholds** (150 m, 60 min, title similarity 0.85) are the spec's starting values, in config. With the
  free local embedder, the bake-off shows 0.85 misses most duplicates; see the report.
- **Trust score:** best source reputation + 0.1 per extra distinct source (max +0.3) + 0.4 if verified + 0.1 per
  confirm (max +0.3) − 0.15 per flag, clamped to 0 to 1. Publish at 0.7 (Q9 default). All weights in config.
  User drops keep the API's own rule (2 confirms or host verification).
- **Upheld flag** means the event is in `flagged` status. If an admin puts it back, the penalty is given back.
- **Drop previews:** the API uses `LinkExtractor` (`api_hook.py`) when the pipeline is installed: it fetches the one
  link a user pasted (public http(s) addresses only), uses schema.org Event data when the page has it, and otherwise
  sends the page text to the chosen extractor.
