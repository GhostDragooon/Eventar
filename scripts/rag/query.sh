#!/usr/bin/env bash
# B9-S3-D: one retrieval against the RAG API. Prints the JSON response.
# Usage: RAG_STAFF_JWT=<staff access token> scripts/rag/query.sh "<query>" [use_case]
# use_case defaults to rule_lookup; families are ["body_rule_source"]. API: ${RAG_API_URL:-http://127.0.0.1:8100}.
set -euo pipefail
if [ -z "${RAG_STAFF_JWT:-}" ]; then
  echo "RAG_STAFF_JWT is not set: export a staff access token first." >&2
  exit 1
fi
if [ $# -lt 1 ]; then
  echo "usage: scripts/rag/query.sh \"<query>\" [use_case]" >&2
  exit 1
fi
body=$(python3 -I -c 'import json, sys; print(json.dumps({"query": sys.argv[1], "use_case": sys.argv[2], "document_families": ["body_rule_source"]}))' "$1" "${2:-rule_lookup}")
url="${RAG_API_URL:-http://127.0.0.1:8100}"
if ! resp=$(curl -sS -X POST "$url/retrieve" \
  -H "Authorization: Bearer $RAG_STAFF_JWT" -H "Content-Type: application/json" --data-binary "$body"); then
  echo "API not reachable at $url: start it, or set RAG_API_URL (the README Run command uses port 8000)." >&2
  exit 1
fi
printf '%s' "$resp" | python3 -I -m json.tool
