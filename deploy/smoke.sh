#!/usr/bin/env bash
# Builds both images, starts the production compose file on https://localhost:8443 with a
# self-signed certificate, and checks: readiness, sign-up, create-user and sign-in, a goal,
# the SPA and its headers, and that the login limiter sees real client addresses (not
# Caddy's, not spoofed), and the landing page.
# Tears everything down afterwards. Usage: deploy/smoke.sh   (or: make ci-smoke)
set -euo pipefail
cd "$(dirname "$0")"

PROJECT=wayfarer-smoke
compose() { docker compose -p "$PROJECT" --env-file .env.smoke -f docker-compose.prod.yml "$@"; }
BASE=https://localhost:8443
JAR=$(mktemp)
ok=0
cleanup() {
  if [ "$ok" != 1 ]; then compose logs --no-color --tail 40 api worker caddy migrate >&2 || true; fi
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$JAR"
}
trap cleanup EXIT
fail() { echo "SMOKE FAIL: $*" >&2; exit 1; }
json() { curl -sk -o /dev/null -w '%{http_code}' -H 'content-type: application/json' "$@"; }

TAG_SHA=$(git rev-parse --short HEAD 2>/dev/null || echo smoke)
compose build --build-arg GIT_SHA="$TAG_SHA" >/dev/null
compose up -d >/dev/null 2>&1

for _ in $(seq 1 90); do
  curl -fsk "$BASE/api/health/ready" >/dev/null 2>&1 && break
  sleep 2
done
curl -fsk "$BASE/api/health/ready" | grep -q '"status":"ok"' || fail "not ready"
echo "ready"

email="smoke-$RANDOM$RANDOM@example.com"
# Sign-up only sends a link (to a Postmark that doesn't exist here), so it always says 202.
code=$(json -d "{\"email\":\"$email\",\"display_name\":\"Smoke\"}" "$BASE/api/auth/register")
[ "$code" = 202 ] || fail "register returned $code"
# The account itself comes from the operator command; the password goes in on stdin.
echo 'smoke-password-123' | compose exec -T api python -m app.cli create-user --email "$email" --name Smoke \
  >/dev/null || fail "create-user failed"
code=$(json -c "$JAR" -d "{\"email\":\"$email\",\"password\":\"smoke-password-123\"}" "$BASE/api/auth/login")
[ "$code" = 200 ] || fail "login returned $code"
group=$(curl -fsk -b "$JAR" -H 'content-type: application/json' -d '{"name":"Smoke"}' "$BASE/api/groups" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
code=$(json -b "$JAR" -d "{\"group_id\":\"$group\",\"title\":\"Smoke goal\",\"kind\":\"milestone\"}" "$BASE/api/goals")
[ "$code" = 201 ] || fail "create goal returned $code"
echo "signed up, created the account, signed in and created a goal"

curl -fsk "$BASE/" | grep -q '<div id="root">' || fail "index.html not served"
[ "$(curl -sk -o /dev/null -w '%{http_code}' "$BASE/goals/deep/link")" = 200 ] || fail "SPA fallback"
headers=$(curl -skI "$BASE/")
grep -qi '^strict-transport-security:' <<<"$headers" || fail "no HSTS"
grep -qi "^content-security-policy:.*default-src 'self'" <<<"$headers" || fail "no CSP"
grep -q 'fonts.googleapis' <(curl -fsk "$BASE/") && fail "index.html still loads Google Fonts"
curl -fsk "$BASE/api/meta" | grep -q "tree/$TAG_SHA" || fail "/meta source_url lacks the version"
echo "web app, headers and /meta ok"

# The landing page is in the same image, on its own host (SITE_DOMAIN, plain HTTP here).
SITE="http://localhost:${HTTP_PORT:-8080}"
site=$(curl -fs -H 'Host: site.localhost' "$SITE/") || fail "landing page not served"
grep -q 'Find out what actually moves your goals' <<<"$site" || fail "landing page content"
grep -q "href=\"https://localhost:8443/register\"" <<<"$site" || fail "landing page app links"
curl -fsI -H 'Host: site.localhost' "$SITE/" | grep -qi "^content-security-policy:.*default-src 'self'" \
  || fail "landing page CSP"
echo "landing page ok"

victim='{"email":"victim@example.com","password":"wrong-password-1"}'
for _ in $(seq 1 10); do json -d "$victim" "$BASE/api/auth/login" >/dev/null; done
[ "$(json -d "$victim" "$BASE/api/auth/login")" = 429 ] || fail "limiter did not lock this client"
[ "$(json -H 'X-Forwarded-For: 198.51.100.9' -d "$victim" "$BASE/api/auth/login")" = 429 ] \
  || fail "a spoofed X-Forwarded-For escaped the limiter"
# Same email from another address (a container on the compose network): not locked, so the
# key is the real client address rather than Caddy's.
other=$(docker run --rm --quiet --network "${PROJECT}_internal" curlimages/curl:8.11.1 -sk -o /dev/null \
  -w '%{http_code}' --resolve localhost:443:172.30.0.10 -H 'content-type: application/json' \
  -d "$victim" https://localhost/api/auth/login)
[ "$other" = 401 ] || fail "another client was locked too ($other): the API sees Caddy's address"
echo "limiter keys on the real client address"

ok=1
echo "SMOKE OK"
