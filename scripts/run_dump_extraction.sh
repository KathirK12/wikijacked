#!/bin/bash
# Stream every enwiki pages-articles part through extract_usurped.py without
# saving the dump to disk. Resumable: finished parts leave a .done marker.
# Uses 2 parallel downloads (the dumps.wikimedia.org per-IP limit).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DUMP="${DUMP:-20261201}"
UA="UsurpedCitationsDataset/0.1 (academic research dataset build; low-rate)"
BASE="https://dumps.wikimedia.org/enwiki/$DUMP"
OUT="$ROOT/data/raw/enwiki-$DUMP"
LOG="$ROOT/logs"
mkdir -p "$OUT" "$LOG"

if [ ! -s "$OUT/parts.txt" ]; then
  curl -sf -A "$UA" "$BASE/dumpstatus.json" | "$ROOT/.venv/bin/python" -c "
import json,sys
fs=json.load(sys.stdin)['jobs']['articlesdump']['files']
for k in sorted(fs):
    if k.endswith('.bz2') and 'xml-p' in k: print(k)
" > "$OUT/parts.txt"
fi

do_part() {
  part="$1"; name="${part%.bz2}"; name="${name#enwiki-$DUMP-}"
  [ -f "$OUT/$name.done" ] && exit 0
  for attempt in 1 2 3 4 5; do
    echo "$(date -u +%FT%TZ) start $part attempt $attempt"
    set -o pipefail
    if curl -sSf --connect-timeout 60 --speed-time 300 --speed-limit 10000 -A "$UA" "$BASE/$part" \
        | bzcat \
        | "$ROOT/.venv/bin/python" "$ROOT/scripts/extract_usurped.py" "$OUT/$name.jsonl.tmp" "$OUT/$name.stats.json" \
        2>>"$LOG/extract-$name.err"; then
      mv "$OUT/$name.jsonl.tmp" "$OUT/$name.jsonl"; touch "$OUT/$name.done"
      echo "$(date -u +%FT%TZ) done $part $(cat "$OUT/$name.stats.json" | tr -d '\n ')"
      exit 0
    fi
    echo "$(date -u +%FT%TZ) FAILED $part attempt $attempt; backing off"
    sleep $((60 * attempt * attempt))
  done
  echo "$(date -u +%FT%TZ) GAVE UP $part"
}
export -f do_part
export OUT LOG UA BASE ROOT DUMP

xargs -P 2 -I{} bash -c 'do_part "$@"' _ {} < "$OUT/parts.txt"
echo "$(date -u +%FT%TZ) ALL PARTS PROCESSED"
"$ROOT/.venv/bin/python" "$ROOT/scripts/summarize.py" "$OUT" "$ROOT/data/processed/enwiki-$DUMP" > "$ROOT/data/processed/summary-enwiki-$DUMP.txt" 2>&1
echo "$(date -u +%FT%TZ) summary written"
