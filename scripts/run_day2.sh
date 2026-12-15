#!/bin/bash
# Day 2: run RDAP, Wayback and tag-date lookups in parallel (one polite worker per
# service), most-cited domains first. Each is resumable; rerun this to continue.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PY=.venv/bin/python
$PY scripts/rdap.py        > logs/rdap.log 2>&1 &
$PY scripts/wayback.py     > logs/wayback.log 2>&1 &
$PY scripts/tag_dates.py 1 > logs/tag_dates.log 2>&1 &
wait
echo "$(date -u +%FT%TZ) day2 workers all finished" >> logs/day2.log
