#!/bin/bash
# Sequential dump queue (keeps dumps.wikimedia.org at 2 connections):
# 1) enwiki status counts  2) other-wiki exposure (resumes)  3) 1 Nov enwiki rerun.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
bash scripts/run_dump_status.sh >> logs/dump_status.log 2>&1
bash scripts/run_dump_unmarked_wikis.sh de fr es it ja ru pt zh pl nl ko id fa uk vi >> logs/dump_unmarked_wikis.log 2>&1
DUMP=20261101 bash scripts/run_dump_extraction.sh >> logs/dump_extraction_nov.log 2>&1
echo "$(date -u +%FT%TZ) dump queue finished" >> logs/dump_queue.log
