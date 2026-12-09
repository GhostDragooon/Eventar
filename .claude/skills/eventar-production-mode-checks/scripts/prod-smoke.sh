#!/bin/bash
# Production-mode smoke probe. Run against `next start`, never `next dev`.
# Usage: prod-smoke.sh <base-url> <staff-cookie-file> [malformed-id]
set -u
H=$1
C=$(cat "$2")
BAD=${3:-not-a-uuid}
code() { curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "$@"; }

echo "## dev-preview routes (expect 404)"
for p in / /login /events; do echo "/dev-preview-uiport$p $(code "$H/dev-preview-uiport$p")"; done

echo "## security headers"
for p in / /login /events; do
  echo "-- $p"
  curl -s -D - -o /dev/null "$H$p" | tr -d '\r' | grep -i -E '^(strict-transport|x-content|x-frame|referrer|permissions|content-security|cache-control|x-powered)'
done

echo "## websocket origin in connect-src (expect wss://)"
curl -s -D - -o /dev/null "$H/" | tr -d '\r' | grep -i '^content-security' | grep -o 'wss://[^ ;]*'

echo "## signed-out staff routes (expect 307 to /login)"
for p in /dashboard /participants /settings /events/new; do echo "$p $(code "$H$p")"; done

echo "## signed-in staff routes (expect 200, no-store)"
for p in /dashboard /settings /events/new; do
  curl -s -D - -o /dev/null -H "Cookie: $C" "$H$p" | tr -d '\r' | grep -i -E '^(HTTP|cache-control)'
done

echo "## malformed id on staff routes (expect NEXT_HTTP_ERROR_FALLBACK;404, no numeric digest)"
for s in edit checkin details registrations; do
  b=$(curl -s -H "Cookie: $C" "$H/events/$BAD/$s")
  echo "/events/$BAD/$s notfound=$(grep -c 'NEXT_HTTP_ERROR_FALLBACK;404' <<<"$b") $(grep -o 'data-dgst="[^"]*"' <<<"$b" | head -1)"
done

echo "## source maps (expect 0 served)"
n=0; m=0
for s in $(curl -s "$H/" "$H/login" | grep -oE '/_next/static/[^"\\ ]+\.js' | sort -u); do
  n=$((n+1)); [ "$(curl -s -o /dev/null -w '%{http_code}' "$H$s.map")" = 200 ] && m=$((m+1))
done
echo "scripts: $n, maps served: $m"

echo "## absolute paths in HTML (expect 0)"
for p in / /login /events; do echo "$p $(curl -s "$H$p" | grep -c -E '/Users/|/private/tmp|node_modules/')"; done

echo "## CSP report endpoint (expect 204 for both)"
echo "wrong type $(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: text/plain' --data x "$H/api/security/csp-report")"
echo "right type $(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: application/csp-report' --data '{"csp-report":{}}' "$H/api/security/csp-report")"
