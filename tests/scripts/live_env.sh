# Settings shared by the live test server and the seed script. Test values only, never real keys.
# Usage: source tests/scripts/live_env.sh
export ENV=dev                      # dev: sign-in codes go to the server log, not SMS
export SMS_PROVIDER=console
export DATABASE_URL="${IRL_LIVE_DATABASE_URL:-postgresql+psycopg://irl:irl@localhost:5432/irl_e2e}"
export REDIS_URL=""                 # no cache, so each test sees fresh data
export JWT_SECRET="e2e-test-secret-that-is-at-least-32-bytes"
export OTP_PEPPER="e2e-test-pepper"
export ADMIN_API_KEY="e2e-test-admin"
export GOOGLE_PLACES_API_KEY=""
export IRL_API_PORT="${IRL_API_PORT:-8765}"
export IRL_API_URL="http://127.0.0.1:${IRL_API_PORT}"
export IRL_API_LOG="${IRL_API_LOG:-/tmp/irl-e2e-api.log}"
