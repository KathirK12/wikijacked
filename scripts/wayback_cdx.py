#!/usr/bin/env python3
"""Fast pass: Wayback CDX monthly homepage series only, for every labelled domain in
rank order. Resumable. Writes data/processed/wayback_cdx.jsonl. wayback.py reuses it."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys  # noqa: E402
from wayback import cdx_series, CDX_FILE  # noqa: E402

def main():
    http = Polite(min_gap=1.5, timeout=90)
    done = done_keys(CDX_FILE)
    n = 0
    for line in open(os.path.join(ROOT, "data", "processed", "domain_table.jsonl")):
        row = json.loads(line)
        if row["domain"] in done:
            continue
        rec = {"domain": row["domain"], "rank": row["rank"]}
        try:
            rec["series"], rec["cdx_status"] = cdx_series(http, row["domain"])
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(CDX_FILE, rec)
        n += 1
        if n % 100 == 0:
            print(f"cdx: {n} domains, last rank {row['rank']}", flush=True)
    print("cdx: finished", n, flush=True)

if __name__ == "__main__":
    main()
