#!/usr/bin/env bash
# The hosted service on this machine, to click through by hand (make dev-hosted): billing on
# against the local fake Stripe (frontend/e2e/support/fake-stripe.mjs, never the internet),
# invite-only sign-up and the feedback link. It uses its own ports, so it runs beside
# `make dev-api` / `make dev-web` and the E2E suites, and the same dev database. Ctrl-C stops it.
#
#   HOSTED_API_PORT (8030)  HOSTED_WEB_PORT (5180)  HOSTED_STRIPE_PORT (8793)
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
api_port=${HOSTED_API_PORT:-8030}
web_port=${HOSTED_WEB_PORT:-5180}
stripe_port=${HOSTED_STRIPE_PORT:-8793}
web_url="http://localhost:$web_port"
api_url="http://localhost:$api_port"
stripe_url="http://localhost:$stripe_port"
logs="$root/.dev-hosted"
secret=whsec_dev_hosted

for port in "$api_port" "$web_port" "$stripe_port"; do
  if lsof -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use. Stop what runs there or set HOSTED_*_PORT." >&2
    exit 1
  fi
done
mkdir -p "$logs"

# Postgres and storage come from `make db-up` (Docker); say so instead of a migration traceback.
for port in 5432 9000; do
  if ! nc -z localhost "$port" >/dev/null 2>&1; then
    echo "Nothing answers on localhost:$port (Postgres :5432, storage :9000)." >&2
    echo "Start Docker, then run: make db-up" >&2
    exit 1
  fi
done

echo "Migrating the dev database and allowing $web_url to upload files..."
(cd "$root/backend" && uv run alembic upgrade head >/dev/null 2>&1 && uv run python -m app.core.modules migrate >/dev/null 2>&1) \
  || { echo "Migrations failed; run make migrate to see why." >&2; exit 1; }
# The bucket's CORS rule is replaced as a whole: keep the dev server and E2E origins in it.
(cd "$root/backend" && CORS_ORIGINS="http://localhost:5173,http://localhost:5199,$web_url" \
  uv run python -m scripts.init_storage >/dev/null)

export EMAIL_BACKEND=file EMAIL_OUTBOX_DIR="$root/backend/.outbox"
export PUBLIC_BASE_URL="$web_url" CORS_ORIGINS="$web_url"
export BILLING=stripe STRIPE_BACKEND=http STRIPE_API_BASE="$stripe_url"
export STRIPE_SECRET_KEY=sk_test_dev_hosted STRIPE_WEBHOOK_SECRET="$secret"
export STRIPE_PRICE_PLUS_MONTHLY=price_dev_monthly STRIPE_PRICE_PLUS_YEARLY=price_dev_yearly
export STRIPE_PRICE_FOUNDER=price_dev_founder
export INVITE_ONLY=true FEEDBACK_URL="${FEEDBACK_URL:-mailto:feedback@example.com}"

pids=()
cleanup() {
  trap - EXIT INT TERM
  if [ ${#pids[@]} -gt 0 ]; then
    kill "${pids[@]}" 2>/dev/null || true
    wait 2>/dev/null || true
  fi
  echo "Stopped."
}
trap cleanup EXIT INT TERM

(cd "$root/frontend" && FAKE_STRIPE_PORT="$stripe_port" WEBHOOK_URL="$api_url/api/billing/webhook" \
  exec node e2e/support/fake-stripe.mjs) >"$logs/stripe.log" 2>&1 &
pids+=($!)
(cd "$root/backend" && exec uv run uvicorn app.main:app --port "$api_port") >"$logs/api.log" 2>&1 &
pids+=($!)
(cd "$root/backend" && exec uv run python -m app.jobs worker) >"$logs/worker.log" 2>&1 &
pids+=($!)
(cd "$root/frontend" && API_PROXY_TARGET="$api_url" \
  exec ./node_modules/.bin/vite --port "$web_port" --strictPort) >"$logs/web.log" 2>&1 &
pids+=($!)

wait_for() {
  for _ in $(seq 1 90); do
    curl -sf -o /dev/null "$1" && return 0
    sleep 1
  done
  echo "$2 did not start; see $logs/" >&2
  exit 1
}
wait_for "$stripe_url/health" "Fake Stripe"
wait_for "$api_url/api/health" "API"
wait_for "$web_url" "Web app"

invite=$(cd "$root/backend" && uv run python -m app.cli invites create --count 1 --uses 50 \
  --days 7 --note dev-hosted | tail -n 1)

cat <<INFO

Hosted Wayfarer is running (billing on, fake Stripe, closed beta)

  App           $web_url
  Invite code   $invite   (50 sign-ups, 7 days)
  Emails        backend/.outbox/  (open the confirm link from the newest file)
  Fake Stripe   $stripe_url  (its checkout and portal pages have a Pay / Cancel button)
  Logs          .dev-hosted/{api,worker,web,stripe}.log

  End a trial (account moves to Free):
    cd backend && uv run python -m app.cli billing-dev --end-trial you@example.com
  Make the next renewal fail:
    curl -X POST $stripe_url/test/fail-payment -d email=you@example.com
  Founder seats unsold again:
    cd backend && uv run python -m app.cli billing-dev --reset-founders
  Landing page pointing here (another terminal):
    make dev-site

Ctrl-C stops everything.
INFO

# Stop everything when any one of them exits (bash 3.2 has no wait -n).
while true; do
  for pid in "${pids[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "A process exited; see $logs/" >&2
      exit 1
    fi
  done
  sleep 2
done
