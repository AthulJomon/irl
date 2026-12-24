"""Seed a running irl. backend's database for the app end-to-end tests, and write what the tests
need to know (event ids, a sign-in token, a known sign-in code) to a JSON file.

    python tests/scripts/seed_live.py --out tests/app-integration/.seed.json

It empties the database first, so point DATABASE_URL at a test database, never a real one.
The backend server must use the same JWT_SECRET as this script, because the sign-in token is
made here. tests/scripts/live_env.sh sets it for both.
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # tests/, for fixtures.seed

from fixtures.seed import Seeder, load_bengaluru, wipe  # noqa: E402
from irl_api import clock  # noqa: E402
from irl_api.db import get_engine  # noqa: E402
from irl_api.services import windows  # noqa: E402

# The phone number the end-to-end tests sign in with. In ENV=dev the server writes the code to
# its log instead of sending an SMS, and the tests read it from there.
E2E_PHONE = "+919800000001"


def tonight_fit(now):
    """The fixtures put tonight's events 1 to 3 hours from now. Late at night (after about
    midnight) that would fall after 4 AM, outside the Tonight window, so squeeze those starts into
    the time left before 4 AM. Everything else keeps its offset."""
    end = windows.window("tonight", now)[1]
    hours_left = (end - now).total_seconds() / 3600
    squeeze = min(1.0, max(hours_left - 0.25, 0.05) / 4.0)

    def fit(h: float) -> float:
        return h * squeeze if 0 < h < 6 else h

    return fit


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    args = p.parse_args()

    if os.environ.get("ENV") == "prod":
        sys.exit("Refusing to wipe a production database.")

    engine = get_engine()
    wipe(engine)
    now = clock.now()
    seeder = Seeder(engine, now)
    world = load_bengaluru(
        seeder, going={"indie_gig": 212, "food_walk": 46, "night_run": 12}, start_hours=tonight_fit(now)
    )
    signed_in = seeder.user("E2E tester")
    out = {
        "events": world.events,
        "venues": world.venues,
        "token": signed_in.token,
        "dropper_token": world.dropper.token,
        "phone_local": E2E_PHONE.removeprefix("+91"),
    }
    Path(args.out).write_text(json.dumps(out, indent=2))
    print(f"Seeded {len(world.events)} events; wrote {args.out}")


if __name__ == "__main__":
    main()
