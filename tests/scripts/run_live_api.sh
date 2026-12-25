#!/usr/bin/env bash
# Start the real backend for the app end-to-end tests: migrate the test database, seed it and run
# the API in the background. Writes the seed file the tests read and the server log they read
# sign-in codes from.
#   tests/scripts/run_live_api.sh          # start
#   tests/scripts/run_live_api.sh stop     # stop
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$HERE/live_env.sh"
PIDFILE=/tmp/irl-e2e-api.pid

if [[ "${1:-}" == "stop" ]]; then
  [[ -f $PIDFILE ]] && kill "$(cat $PIDFILE)" 2>/dev/null || true
  rm -f $PIDFILE
  exit 0
fi

cd "$ROOT/backend"
alembic upgrade head
python "$ROOT/tests/scripts/seed_live.py" --out "$ROOT/tests/app-integration/.seed.json"
: > "$IRL_API_LOG"
uvicorn irl_api.main:app --host 127.0.0.1 --port "$IRL_API_PORT" >>"$IRL_API_LOG" 2>&1 &
echo $! > $PIDFILE
for _ in $(seq 1 40); do
  if curl -fs "$IRL_API_URL/v1/health" >/dev/null; then
    echo "irl. API is up at $IRL_API_URL (log: $IRL_API_LOG)"
    exit 0
  fi
  sleep 0.5
done
echo "The API did not start. Last lines of its log:" >&2
tail -30 "$IRL_API_LOG" >&2
exit 1
