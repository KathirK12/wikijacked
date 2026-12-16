#!/usr/bin/env python3
"""For benchmark rows whose latest archived homepage is empty/error but an earlier capture returned HTML,
fetch that latest good capture ('after_good'). Covers bench_raw.jsonl and experiments/v2/raw_extra.jsonl.
Resumable; writes experiments/v2/after_good.jsonl ({domain, after_good})."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))
from polite import Polite, append, done_keys  # noqa: E402
from wayback import snapshot  # noqa: E402
P = os.path.join(HERE, "..", "..", "data", "processed")
OUT = os.path.join(HERE, "after_good.jsonl")

def empty(s):
    s = s or {}
    return not (s.get("title") or s.get("description")) or s.get("status") not in (200, None) or (s.get("bytes") or 0) < 500

def rows():
    for f in (os.path.join(P, "bench_raw.jsonl"), os.path.join(HERE, "raw_extra.jsonl"), os.path.join(HERE, "raw_extra_2.jsonl")):
        if os.path.exists(f):
            for l in open(f): yield json.loads(l)

wb = Polite(min_gap=3.0, timeout=90); done = done_keys(OUT)
for r in rows():
    if r["domain"] in done or r.get("error") or not r.get("series"): continue
    a = r.get("after") or {}
    good = [x for x in r["series"] if x[1] == "200" and "html" in x[2]]
    if not empty(a) or not good or good[-1][0] == a.get("ts"): continue
    try: s = snapshot(wb, r["domain"], good[-1][0])
    except Exception as e: s = {"error": str(e)[:200]}
    append(OUT, {"domain": r["domain"], "after_good": s}); done.add(r["domain"])
    print("ag", r["domain"], flush=True)
