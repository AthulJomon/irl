#!/usr/bin/env bash
# Run the app end-to-end tests against a real backend on this machine.
# Needs: Postgres with PostGIS and pgvector (database irl_e2e), the backend installed
# (pip install -e "backend[dev]"), and app dependencies (cd app && npm ci).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$ROOT/tests/scripts/live_env.sh"
"$ROOT/tests/scripts/run_live_api.sh"
trap '"$ROOT/tests/scripts/run_live_api.sh" stop' EXIT
cd "$ROOT/app"
npx jest -c "$ROOT/tests/app-integration/jest.config.js" "$@"
