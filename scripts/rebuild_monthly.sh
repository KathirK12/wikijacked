#!/bin/bash
# Monthly rebuild of Wikijacked from a new enwiki dump (default: the 1st of this month).
# Every step is resumable and polite (generic UA, per-service rate limits, backoff).
#   DUMP=20270101 scripts/rebuild_monthly.sh
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
export DUMP="${DUMP:-$(date -u +%Y%m01)}"
PREV="${PREV:-}"   # previous dump id, for the monthly delta
PY=.venv/bin/python
# keep last month's citations for the delta
[ -n "$PREV" ] && [ -f data/processed/usurped_citations.jsonl ] && mkdir -p "data/processed/enwiki-$PREV" && cp data/processed/usurped_citations.jsonl data/processed/domains.csv "data/processed/enwiki-$PREV/"
echo "== labels from enwiki-$DUMP";        scripts/run_dump_extraction.sh
$PY scripts/summarize.py "data/raw/enwiki-$DUMP"
echo "== unmarked exposure";               scripts/run_dump_unmarked.sh
$PY scripts/analyze_exposure.py; $PY scripts/unmarked_why.py; $PY scripts/editor_list.py
echo "== RDAP, Wayback, label dates (new domains only; resumable)"; scripts/run_day2.sh
$PY scripts/wayback_cdx.py; $PY scripts/judi_parse.py; $PY scripts/fetch_urlreq.py
[ -n "$PREV" ] && (cd scripts && ../$PY dump_delta.py "$PREV")
echo "== measurements";                    $PY scripts/lag_analysis.py; $PY scripts/cc_analysis.py
echo "== benchmark";                       $PY scripts/bench_eval.py
echo "== confidence";                      $PY scripts/domain_confidence.py
echo "== package";                         $PY scripts/build_release.py "$DUMP"
