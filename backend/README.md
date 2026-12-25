# irl. backend

The API behind irl., a live map of what's on in Bengaluru tonight. FastAPI on Postgres
(PostGIS + pgvector) with Redis and Celery. It implements the Backend tasks B1 to B11 of the
"irl. MVP spec and task list".

## Run it

With Docker:

```sh
cd backend
cp .env.example .env          # fill in what you have; see "Keys and secrets" below
docker compose up --build     # Postgres, Redis, the API on :8000 and the Celery worker
curl localhost:8000/v1/health
docker compose exec api python -m irl_api.seed seed/phase0.sample.json --demo
```

Without Docker (Postgres 16 with PostGIS and pgvector, and Redis, running locally):

```sh
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export DATABASE_URL=postgresql+psycopg://irl:irl@localhost:5432/irl
alembic upgrade head
python -m irl_api.seed seed/phase0.sample.json --demo   # sample venues and 5 live demo events
uvicorn irl_api.main:app --reload                        # http://localhost:8000/v1/docs
celery -A irl_api.worker worker --beat --loglevel=info   # status lifecycle every 5 minutes
```

## Tests

```sh
createdb irl_test   # any empty database you can create extensions in
TEST_DATABASE_URL=postgresql+psycopg://irl:irl@localhost:5432/irl_test pytest -q
ruff check . && ruff format --check .
```

The tests migrate the test database down and up on each run, so migrations are checked too.
`tests/test_perf.py` loads 5,000 events and checks the map query's p95 stays under 300 ms.
CI runs all of this on every pull request that touches `backend/` (`.github/workflows/backend.yml`).

## API contract

The OpenAPI file is served at `/v1/openapi.json` (docs at `/v1/docs`) and committed as
`backend/openapi.json` for the App and Tester agents. After changing the API, regenerate it with
`python -m irl_api.export_openapi`; a test fails if the committed file is out of date.

## Keys and secrets

Nothing real is committed. Set these in `.env` or the deploy environment. Where to get each one, step by step: [docs/SETUP.md](../docs/SETUP.md).

| Variable | What it is |
| --- | --- |
| `JWT_SECRET` | Long random string that signs sign-in tokens |
| `OTP_PEPPER` | Long random string used to hash sign-in codes |
| `ADMIN_API_KEY` | Key for the Phase 0 review endpoints and page at `/v1/admin` |
| `GOOGLE_CLIENT_IDS` | Google OAuth client IDs for the iOS, Android and web apps (comma separated) |
| `GOOGLE_PLACES_API_KEY` | Google Places API (New) key, server side only |
| `SMS_PROVIDER` | Not chosen yet (open question Q5, see [docs/sms-providers.md](../docs/sms-providers.md)). `console` logs codes in dev only |
| `CORS_ORIGINS` | Browser origins allowed to call the API, as a JSON list. Only needed for web |

Outside `ENV=dev` the API refuses to start with placeholder secrets.

## Where things are

- `irl_api/routers/` the endpoints; `irl_api/auth/` sign-in
- `irl_api/services/windows.py` Tonight, This weekend and Anytime (Q2)
- `irl_api/services/ranking.py` map ranking, weights in config (Q6)
- `irl_api/services/lifecycle.py` pending to live, ended and flagged (B9)
- `irl_api/services/extractor.py` the interface the Pipeline agent's extraction (P3) plugs into
- `irl_api/services/geocoder.py` Google Places, shared with venue matching (P4)
- `irl_api/worker.py` the Celery app the pipeline stages can register on
- `migrations/` the schema from the spec, with additions marked `ADDED`
