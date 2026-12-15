#!/bin/bash
# Exposure pass on other Wikipedias: links to enwiki-labelled domains, marked or not.
# Usage: run_dump_unmarked_wikis.sh de fr es ...   (latest finished dump of each)
# Resumable per part; 2 parallel downloads.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UA="UsurpedCitationsDataset/0.1 (academic research dataset build; low-rate)"
LOG="$ROOT/logs"; mkdir -p "$LOG"
PY="$ROOT/.venv/bin/python"

do_part() {
  wiki="$1"; dump="$2"; part="$3"
  OUT="$ROOT/data/raw/unmarked-$wiki-$dump"
  name="${part%.bz2}"; name="${name#$wiki-$dump-}"
  [ -f "$OUT/$name.done" ] && exit 0
  for attempt in 1 2 3 4 5; do
    echo "$(date -u +%FT%TZ) start $part attempt $attempt"
    set -o pipefail
    if curl -sSf --connect-timeout 60 --speed-time 300 --speed-limit 10000 -A "$UA" "https://dumps.wikimedia.org/$wiki/$dump/$part" \
        | bzcat \
        | "$PY" "$ROOT/scripts/extract_unmarked.py" "$ROOT/data/processed/labelled_domains.txt" "$OUT/$name.jsonl.tmp" "$OUT/$name.stats.json" \
        2>>"$LOG/unmarked-$wiki-$name.err"; then
      mv "$OUT/$name.jsonl.tmp" "$OUT/$name.jsonl"; touch "$OUT/$name.done"
      echo "$(date -u +%FT%TZ) done $part"
      exit 0
    fi
    echo "$(date -u +%FT%TZ) FAILED $part attempt $attempt; backing off"
    sleep $((60 * attempt * attempt))
  done
  echo "$(date -u +%FT%TZ) GAVE UP $part"
}
export -f do_part; export ROOT UA LOG PY

jobs_file="$ROOT/data/raw/unmarked-wikis-jobs.txt"; : > "$jobs_file"
for wiki in "$@"; do
  wiki="${wiki}wiki"
  # newest dump whose articles job is done
  dump=$(curl -sf -A "$UA" "https://dumps.wikimedia.org/$wiki/" | grep -o 'href="[0-9]\{8\}/"' | grep -o '[0-9]\{8\}' | sort -r | while read d; do
           s=$(curl -sf -A "$UA" "https://dumps.wikimedia.org/$wiki/$d/dumpstatus.json" | "$PY" -c "import json,sys;print(json.load(sys.stdin)['jobs']['articlesdump']['status'])" 2>/dev/null)
           [ "$s" = "done" ] && { echo $d; break; }; sleep 1; done)
  [ -z "$dump" ] && { echo "no finished dump for $wiki"; continue; }
  mkdir -p "$ROOT/data/raw/unmarked-$wiki-$dump"
  curl -sf -A "$UA" "https://dumps.wikimedia.org/$wiki/$dump/dumpstatus.json" | "$PY" -c "
import json,sys
fs=json.load(sys.stdin)['jobs']['articlesdump']['files']
parts=[k for k in sorted(fs) if k.endswith('.bz2') and 'xml-p' in k]
parts=parts or [k for k in fs if k.endswith('pages-articles.xml.bz2')]
for k in parts: print('$wiki', '$dump', k)
" >> "$jobs_file"
  echo "$(date -u +%FT%TZ) queued $wiki $dump"
done
xargs -P 2 -L 1 bash -c 'do_part "$@"' _ < "$jobs_file"
echo "$(date -u +%FT%TZ) ALL WIKIS PROCESSED"
