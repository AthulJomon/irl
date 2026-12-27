# irl. automated tests

These are the Tester agent's suites for irl. (spec tasks T1 to T7 in "irl. MVP spec and task
list"). They sit beside the backend's and app's own unit tests and check the whole thing working
together: the real API on a real Postgres, and the app's real screens talking to that API.

| Suite | Where | What it is | Runs in CI |
| --- | --- | --- | --- |
| API integration and contract | `tests/api/` | pytest. Calls the real FastAPI app on Postgres with PostGIS and pgvector, clock frozen at exact edges | Every pull request |
| App end-to-end on the real backend | `tests/app-integration/` | Jest and React Native Testing Library. Renders the app's real screens and router, wired to a running backend over HTTP | Every pull request |
| Device flows | `tests/e2e/maestro/` | Maestro flows that drive the built app on an Android emulator or iOS simulator | By hand (see below) |
| Test data | `tests/fixtures/` | The repeatable Bengaluru set (T5): 6 venues in the 5 seed neighbourhoods, events in every status | Used by all of the above |

The workflow is `.github/workflows/tests.yml`. Nothing here changes `backend/` or `app/` code.

## How to run them

You need Python 3.12+, Node 22, and Postgres 16 with PostGIS and pgvector. The simplest
Postgres is the backend's own image:

```sh
docker build -t irl-postgres backend/docker/postgres
docker run -d --name irl-pg -p 5432:5432 -e POSTGRES_USER=irl -e POSTGRES_PASSWORD=irl -e POSTGRES_DB=irl_it irl-postgres
docker exec irl-pg createdb -U irl irl_e2e
```

Install once:

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e "backend[dev]" -r tests/requirements.txt
(cd app && npm ci)
```

**API tests** (about 30 seconds). Each test empties the database first, so use a test database.

```sh
cd tests
IRL_TEST_DATABASE_URL=postgresql+psycopg://irl:irl@localhost:5432/irl_it pytest
pytest api/test_when_windows.py          # one file
pytest -k "weekend"                      # tests whose name has "weekend"
pytest -m "not perf"                     # skip the 5,000-event performance check
```

**App end-to-end tests** (about 40 seconds). The script migrates and seeds `irl_e2e`, starts the
API on port 8765, runs Jest, and stops the API.

```sh
IRL_PYTHON=python tests/app-integration/run.sh
tests/app-integration/run.sh -t "Drop"   # only tests whose name has "Drop"
```

**Maestro flows** on a device. Build the app with `EXPO_PUBLIC_USE_MOCK_API=false` and
`EXPO_PUBLIC_API_URL` pointing at the test backend (`http://10.0.2.2:8765` from an Android
emulator), then:

```sh
tests/scripts/run_live_api.sh
python tests/e2e/maestro/code_server.py --log /tmp/irl-e2e-api.log &   # serves dev sign-in codes
maestro test tests/e2e/maestro -e CODE_URL=http://127.0.0.1:8766
```

In GitHub, run the "tests" workflow by hand and tick "Also run the Maestro flows". That job builds
an Android debug app and runs the flows on an emulator. It has not been run yet, so expect to
adjust it on its first run.

### Reading the results

- A dot or `PASSED` is a pass. `XFAIL` is a test that shows a known bug (below) and is failing as
  expected. If a bug is fixed, its test turns into `XPASS(strict)` and fails the run, which is the
  reminder to remove its `xfail` marker.
- In Jest, `it.failing` works the same way.
- No real keys are used anywhere. The secrets in `tests/api/conftest.py` and
  `tests/scripts/live_env.sh` are test values for test databases.

### How the tests are written

- Each test reads as one sentence about the product, for example
  `test_an_event_exactly_on_the_edge_is_inside`. Group names follow the spec's screens and tasks.
- Times are frozen in Bengaluru time. `at("fri", 18)` is Friday 6:00 PM in a fixed test week, so
  window edges are tested exactly. `tests/api/reference.py` writes the decided windows out
  independently of the backend, so the tests check the backend against the decision.
- Outside services (SMS, Google sign-in, Google Places, the link reader) are replaced through the
  backend's own interfaces. The Google Places stand-in answers at the HTTP level, so the
  backend's real Places client and its Bengaluru filter are tested.
- `tests/fixtures/seed.py` builds any world a test needs (`seed.event(status="pending")`), and
  `world` loads the shared Bengaluru set.

## Bugs found and fixed

The tests found these four bugs. Each is fixed, and its test now passes like any other.

| # | Bug | Fix | Spec | Test |
| --- | --- | --- | --- | --- |
| 1 | The 5-minute lifecycle job flagged an event again after an admin approved it, because it only counted flags | Approving records `events.reviewed_at` (migration 0003); only flags made after it count towards hiding the event | B9, B11 | `api/test_lifecycle.py::TestFlagTakedown::test_an_approved_event_stays_on_the_map` |
| 2 | The day picker offers the 60th day at any time, but the API counted 60 days from this minute, so an evening event on day 60 dropped in the afternoon was refused | The API compares calendar days in Bengaluru time, as the day picker does | Screen 3 AC5 | `api/test_drops_and_venues.py::TestCreate::test_sixty_days_ahead_later_in_the_day_is_accepted` |
| 3 | With Redis on, an event taken down by flags kept showing on the Tonight map for up to 60 seconds | Every status change clears the Tonight cache, once in the transaction and again after it commits | Screen 1 AC4 | `api/test_privacy_and_cache.py::TestTonightCache::test_a_flagged_event_leaves_the_map_at_once` |
| 4 | After a sign-in expired (30 days), the map stayed empty: the API answers 401 to a bad token and the app kept sending it | The app signs out when the API turns its token down and repeats the request without it | Screen 1 AC10, Q12 | `app-integration/map.e2e.test.tsx` "an expired sign-in still lets the person browse the map" |

A new bug gets a test marked `@pytest.mark.bug` with `xfail(strict=True)` (or `it.failing` in Jest)
until it is fixed, so CI stays green while it is open.

Notes that are not bugs but worth knowing:

- With Redis on, other people's going counts on the Tonight map can be up to 60 seconds old.
  The person who taps "I'm going" sees their own change at once.
- Venue search returns `{ "venues": [...] }`; the spec's contract shows a bare list. The app
  accepts both.
- The server's access log records full request URLs, including `near`. The database and Redis
  never store it (tested), but logs should drop or round it before launch.

## Acceptance criteria coverage

Covered means at least one test checks the criterion directly. Partly means some of it is
checked and the rest needs a device, a decision or code that isn't in `main` yet.
"App unit tests" are the App agent's tests in `app/__tests__`.

### Screen 1: Map

| AC | Criterion | Status | Tests |
| --- | --- | --- | --- |
| 1 | Opens on Tonight and All | Covered | `test_when_windows::test_tonight_is_the_default`, `test_map::TestFilters`, e2e map "opens on Tonight and All", Maestro 01 |
| 2 | When or category refresh within 1 s on 4G, no full reload | Partly | e2e map "a category chip refreshes the pins"; API p95 is about 25 ms at 5,000 events. The 4G timing needs a device |
| 3 | Pan and zoom fetch the new box only, no flicker | Partly | `test_map::TestBoundingBox`; flicker needs the real map on a device |
| 4 | Only live events appear | Covered (bug 3, fixed) | `test_map::TestOnlyLiveEvents`, e2e map, Maestro 01 |
| 5 | Pin colour is its category, label is the going count | Covered | `test_map::TestPinsAndCard`, e2e map "pins show the going count"; colour in app unit tests |
| 6 | Tapping a pin selects it; Details opens screen 2 | Covered | e2e map "Details opens the event"; pin tap in app unit tests |
| 7 | "I'm going" toggles, count rises by 1, tap again undoes | Covered | `test_signals_and_flags::TestGoing`, e2e map "going and undo reach the backend", Maestro 03 |
| 8 | Empty message when nothing matches | Covered | e2e map "shows the empty message", Maestro 01 |
| 9 | Drop an event button opens screen 3 | Covered | e2e map "Details opens the event, and the drop button opens screen 3" |
| 10 | Signed-out browsing; "I'm going" asks for sign-in, then completes | Covered (bug 4, fixed) | e2e map sign-in flow, `test_signals_and_flags::TestSignedOut`, Maestro 03 |
| 11 | 44 by 44 point targets and accessible labels | Not yet | Needs a layout check on a device (Maestro or an accessibility scanner) |

### Screen 2: Event detail

| AC | Criterion | Status | Tests |
| --- | --- | --- | --- |
| 1 | Title, time, locality, venue, address, price; Free for 0, hidden when unknown | Covered | `test_event_detail::TestWhatItShows`, e2e detail |
| 2 | Distance only with location; own location never sent to others | Covered | `test_event_detail::TestDistance`, `test_privacy_and_cache::TestNearIsNeverStored`, e2e detail |
| 3 | Source trail grouped by platform; each row opens the post | Covered | `test_event_detail::TestSourceTrail`, e2e detail "the source trail", Maestro 02 |
| 4 | Going and Save toggle and stay in sync with the map card | Covered | e2e detail "going and save on detail stay in sync" |
| 5 | Directions opens the maps app at the venue | Partly | App unit tests check the link; opening the maps app needs a device |
| 6 | Flag asks a reason, thanks, one flag per user | Covered | `test_signals_and_flags::TestFlags`, e2e detail "flag asks for a reason" |
| 7 | Back keeps the same filters and selection | Partly | Maestro 02 and app unit tests; not yet in the e2e suite |
| 8 | Venue addresses are always the venue's | Partly | Fixtures and responses only carry venue addresses; nothing stops a person typing a home address into a drop |

### Screen 3: Drop an event

| AC | Criterion | Status | Tests |
| --- | --- | --- | --- |
| 1 | A link shows a preview within 10 s, or asks to fill it in | Partly | `test_drops_and_venues::TestPreview` (stand-in reader, 10 s limit), e2e drop fallback, Maestro 05. A real link reader comes with Pipeline P3 |
| 2 | Every auto-filled field can be edited | Partly | App unit tests; needs a real link reader for the e2e version |
| 3 | Manual mode needs name, day, time, category, place; button disabled until then | Covered | e2e drop "by hand", `test_drops_and_venues::TestCreate`, Maestro 04 |
| 4 | Pin the place: search a venue or drop a pin; shows the locality | Partly | e2e drop venue search, `TestVenueSearch`; dropping a pin needs the real map |
| 5 | Day picker refuses past dates and more than 60 days | Covered (bug 2, fixed) | `TestCreate` date tests, app unit tests |
| 6 | Submitting creates a pending event with the success text | Covered | e2e drop "by hand", `TestCreate::test_a_drop_starts_pending` |
| 7 | The same link twice links to the first event | Covered | `TestSameLinkTwice`, e2e drop "a link already on the map", Maestro 05 |
| 8 | Dropping needs sign-in | Covered | `TestCreate::test_needs_sign_in`, e2e drop "needs sign-in" |

### Shared rules and limits

| Rule | Status | Tests |
| --- | --- | --- |
| Confirm is offered on pending events near the user | Partly | API confirm rules in `TestConfirm`; the app prompt is switched off until Q15 is decided |
| A drop goes live after 2 confirms or host verification | Covered | `test_lifecycle::TestTwoConfirmsGoLive`, `TestHostVerification` |
| Bottom nav shows only Map and Saved | Covered | App unit tests |
| When windows (Q2): Tonight to 4 AM, weekend Fri 6 PM to Sun midnight, Anytime 30 days, IST | Covered | `test_when_windows.py` (every edge, 33 frozen times) |
| 10 drops and 20 flags per user per day | Covered | `TestCreate::test_ten_drops_a_day_then_rate_limited`, `TestFlags::test_twenty_flags_a_day_then_rate_limited` |
| Errors are `{ "error", "message" }` with the right status | Covered | `test_contract.py` checks every error response |
| Redis caches Tonight by tile for 60 s and holds nothing not in Postgres | Covered (bug 3, fixed) | `test_privacy_and_cache::TestTonightCache` |

### Task acceptance criteria

| Task | Status | Tests |
| --- | --- | --- |
| B1 Scaffold, health, CI | Partly | `test_smoke`, `test_contract::test_health`; `docker compose up` is not run by these suites |
| B2 Migrations apply and roll back; spatial index | Covered | `test_schema.py` |
| B3 Codes expire in 5 min, 5 tries, 3 sends per 10 min; Google tokens checked | Covered | `test_auth.py` (Google with a stand-in verifier) |
| B4 Live only, box and window, by rank; p95 under 300 ms at 5,000 events | Covered | `test_map.py`, `test_when_windows.py`, `test_performance.py` |
| B5 Sources by platform; distance only with near; 404 for pending or flagged | Covered | `test_event_detail.py` |
| B6 Idempotent signals; going_count equals going signals; one flag per user | Covered | `test_signals_and_flags.py` (including 12 people going at once) |
| B7 Preview with a 10 s limit; duplicate link gives existing_event_id | Covered | `TestPreview`, `TestSameLinkTwice` |
| B8 Bengaluru only, known venues first, key never sent | Covered | `TestVenueSearch` |
| B9 2 confirms or host verify; end 4 h after start; flag threshold | Covered (bug 1, fixed) | `test_lifecycle.py` |
| B10 OpenAPI file validates, matches the contract, served at /v1/openapi.json | Covered | `test_contract.py` (every operation's success and error responses) |
| B11 Seed script and admin review endpoints | Partly | Admin endpoints in `test_lifecycle.py` and `test_contract.py`; the Phase 0 seed script is not tested |
| A1 to A8 App tasks | Partly | The e2e suite covers A3 to A7 against the real backend; A2 sign-in by phone code; A8 location consent only in app unit tests |
| P1 to P8 Pipeline tasks | Not yet | The pipeline is not in `main` yet |
| T1 CI on every pull request; a failing test blocks merge | Partly | `tests.yml` runs on every pull request. Blocking a merge needs the checks marked required in the repository's branch settings |
| T2 Contract tests from the OpenAPI file | Covered | `test_contract.py` |
| T3 Window edges, bbox edges, idempotent signals, 2-confirm go-live, auto-expire | Covered | `test_when_windows.py`, `test_map.py`, `test_signals_and_flags.py`, `test_lifecycle.py` |
| T4 Pipeline tests and evaluation run | Not yet | Waits for the pipeline code and the labelled evaluation set (P8) |
| T5 Seed fixtures for the 5 neighbourhoods | Covered | `tests/fixtures/` |
| T6 App end-to-end tests for the three screens on Android and iOS | Partly | 21 Jest tests run on every pull request; Maestro flows are written but not yet run on a device |
| T7 No response shows another user's location or phone; map p95 under 300 ms | Covered | `test_privacy_and_cache.py`, `test_performance.py` |

## What's left

1. Run the Maestro job once on an emulator and fix what it finds (needs a GitHub run).
2. T4 pipeline tests once the Pipeline agent's work is in `main`, including tuning the duplicate
   matching threshold (0.85 in the spec) on the evaluation set.
3. Tap-target and accessibility checks for Screen 1 AC11, and the device-only parts above.
4. Mark the `tests` checks as required in the repository's branch protection, so a failing test
   blocks a merge.
