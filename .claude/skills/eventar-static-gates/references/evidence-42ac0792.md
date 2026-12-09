( set -o noclobber; echo "session=0cb4a592 task=B9-F1-A approval guards final started=$(date -u +%FT%TZ)" > "$LOCK" ) || { echo "LOCK HELD:"; cat "$LOCK"; exit 3; }
trap 'rm -f "$LOCK"' EXIT