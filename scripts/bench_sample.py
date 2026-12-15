#!/usr/bin/env python3
"""Build the benchmark domain sample (seeded) -> data/processed/bench_sample.jsonl.

Positives: confirmed usurped domains with a known first-label date (tag_dates.jsonl).
Negatives, from the enwiki status-count pass (never labelled usurped/unfit anywhere):
  dead      >=3 citations url-status=dead           (dead but not hijacked)
  live      >=5 citations url-status=live, 0 dead   (live and unchanged)
  deviated  >=1 citation url-status=deviated        (content changed, not judged hijacked: hard)
Splits: domain-held-out (random 70/30 by domain) and temporal (positives first
labelled on/after 2026-01-01 form the temporal test set; negatives split randomly).
Usage: bench_sample.py [N_POS=1000]"""
import collections
import glob
import json
import os
import random
import sys

import tldextract

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
EXTRACT = tldextract.TLDExtract(cache_dir=os.path.join(ROOT, "data", "raw", "tld_cache"))
SKIP = {"web.archive.org", "archive.org", "archive.today", "archive.ph", "archive.is", "webcitation.org",
        "books.google.com", "google.com", "youtube.com", "twitter.com", "x.com", "facebook.com", "doi.org"}


def reg(d):
    e = EXTRACT(d)
    return getattr(e, "top_domain_under_public_suffix", None) or e.registered_domain


def main():
    n_pos = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    rnd = random.Random(20261213)
    labelled = set(l.split(",")[0] for l in open(os.path.join(P, "domains.csv")))
    conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
    table = {json.loads(l)["domain"]: json.loads(l) for l in open(os.path.join(P, "domain_table.jsonl"))}
    tags = {}
    for l in open(os.path.join(P, "tag_dates.jsonl")):
        r = json.loads(l)
        if r.get("tag_rev") and r["domain"] not in tags:
            tags[r["domain"]] = r["tag_rev"]["timestamp"][:10]
    pos = [d for d in conf if d in tags and d in table]
    rnd.shuffle(pos)
    pos = pos[:n_pos]

    per = collections.defaultdict(collections.Counter)
    acc = {}
    files = glob.glob(os.path.join(ROOT, "data", "raw", "statuscounts-enwiki-*", "*.json"))
    for f in files:
        d = json.load(open(f))
        for h, c in d["per_domain"].items():
            per[h].update(c)
        for h, y in d.get("access_year_min", {}).items():
            acc[h] = min(acc.get(h, y), y)
    labelled_regs = {reg(d) for d in labelled if d}
    def clean(h):
        return h not in labelled and h not in SKIP and reg(h) not in labelled_regs
    dead = [h for h, c in per.items() if c["dead"] >= 3 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h)]
    live = [h for h, c in per.items() if c["live"] >= 5 and c["dead"] == 0 and c["usurped"] == 0 and clean(h)]
    dev = [h for h, c in per.items() if c["deviated"] >= 1 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h)]
    print("pools: pos", len(pos), "dead", len(dead), "live", len(live), "deviated", len(dev), "status files", len(files))
    n_neg = {"dead": int(n_pos * 0.6), "live": int(n_pos * 0.25), "deviated": int(n_pos * 0.15)}
    rows = []
    for d in pos:
        t = table[d]
        rows.append({"domain": d, "registrable": t["registrable"], "y": 1, "kind": "usurped",
                     "first_label": tags[d], "access_date_min": t["access_date_min"],
                     "access_date_max": t["access_date_max"], "n_citations": t["n_citations"]})
    for kind, pool in (("dead", dead), ("live", live), ("deviated", dev)):
        for h in rnd.sample(pool, min(n_neg[kind], len(pool))):
            y = acc.get(h)
            rows.append({"domain": h, "registrable": reg(h), "y": 0, "kind": kind, "first_label": None,
                         "access_date_min": f"{y}-07-01" if y else None, "access_date_max": None,
                         "n_citations": sum(v for k, v in per[h].items())})
    regs = sorted({r["registrable"] for r in rows})
    rnd.shuffle(regs)
    test_regs = set(regs[: int(len(regs) * 0.3)])  # held out by registrable domain
    for r in rows:
        r["split_domain"] = "test" if r["registrable"] in test_regs else "train"
        if r["y"] == 1:
            r["split_time"] = "test" if r["first_label"] >= "2026-01-01" else "train"
        else:
            r["split_time"] = r["split_domain"]
    rnd.shuffle(rows)
    with open(os.path.join(P, "bench_sample.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("wrote", len(rows), collections.Counter((r["kind"], r["split_domain"]) for r in rows))
    print("temporal:", collections.Counter((r["y"], r["split_time"]) for r in rows))


if __name__ == "__main__":
    main()
