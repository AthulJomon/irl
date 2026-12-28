# irl.

A live map of what's on in Bengaluru tonight.

| Folder | What it is |
| --- | --- |
| [`app/`](app/README.md) | The React Native (Expo) app |
| [`backend/`](backend/README.md) | The FastAPI API, Postgres and Celery |
| [`pipeline/`](pipeline/README.md) | Turns posts and listings into pins |
| [`tests/`](tests/README.md) | API, contract and app end-to-end tests |

To run it with real keys instead of stand-in data, follow [docs/SETUP.md](docs/SETUP.md).

## How it's tested

Every pull request runs three GitHub Actions workflows: `backend`, `pipeline` and `tests`.

| Suite | What it checks | Tools |
| --- | --- | --- |
| API integration and contract | The real FastAPI app on a real Postgres with PostGIS and pgvector, with the clock frozen at exact edges | pytest |
| App end-to-end on the real backend | The app's real screens and router talking to a running backend over HTTP | Jest, React Native Testing Library |
| Device flows | The built app driven on an Android emulator or iOS simulator (run by hand for now) | Maestro |

The repeatable Bengaluru test data and the details of each suite are in [`tests/README.md`](tests/README.md).

## Stack

FastAPI · Celery · Redis · Postgres (PostGIS, pgvector) · React Native with Expo · Google Places · Docker · GitHub Actions
