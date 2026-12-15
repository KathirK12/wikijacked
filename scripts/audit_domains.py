#!/usr/bin/env python3
"""Label-precision audit of tagged domains.

1) sample: draw a seeded stratified sample of labelled domains: 150 usurped-dominant
   and 50 unfit-dominant, each split evenly over citation-count tiers
   (1-2, 3-20, 21-200, >200). Writes data/processed/label_audit_sample.jsonl.
2) fetch: for each sampled domain, get the monthly CDX homepage series, then the
   homepage title/lang/keywords for one capture per calendar year plus the capture
   nearest the median citation access-date ("before") and the latest ("after").
   Writes data/processed/label_audit_snapshots.jsonl (resumable).

Usage: audit_domains.py sample | fetch"""
import collections
import csv
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys  # noqa: E402
from wayback import cdx_series, snapshot  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
SAMPLE = os.path.join(P, "label_audit_sample.jsonl")
SNAPS = os.path.join(P, "label_audit_snapshots.jsonl")
TIERS = [(1, 2), (3, 20), (21, 200), (201, 10**9)]


def sample():
    table = {json.loads(l)["domain"]: json.loads(l) for l in open(os.path.join(P, "domain_table.jsonl"))}
    acc = collections.defaultdict(list)
    for l in open(os.path.join(P, "usurped_citations.jsonl")):
        r = json.loads(l)
        a = r["params"].get("access-date") or r["params"].get("accessdate")
        if a:
            acc[r["domain"]].append(a)
    rows = list(csv.DictReader(open(os.path.join(P, "domains.csv"))))
    rnd = random.Random(20261210)
    out = []
    for label, n in (("usurped", 150), ("unfit", 50)):
        pool = [r for r in rows if r["domain"] and r["domain"] in table
                and int(r[label]) > int(r["usurped" if label == "unfit" else "unfit"])]
        per = n // len(TIERS)
        extra = n - per * len(TIERS)
        for i, (lo, hi) in enumerate(TIERS):
            tier = [r for r in pool if lo <= int(r["total"]) <= hi]
            k = min(len(tier), per + (1 if i < extra else 0))
            for r in rnd.sample(tier, k):
                t = table[r["domain"]]
                out.append({"domain": r["domain"], "label": label, "tier": f"{lo}-{hi if hi < 10**9 else 'max'}",
                            "n_citations": int(r["total"]), "rank": t["rank"],
                            "access_date_min": t["access_date_min"], "access_date_max": t["access_date_max"],
                            "sample_urls": t["sample_urls"][:3], "sample_pages": t["sample_pages"][:3]})
    with open(SAMPLE, "w") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("sampled", len(out), collections.Counter((r["label"], r["tier"]) for r in out))


def fetch(sample_path=SAMPLE, out_path=SNAPS):
    http = Polite(min_gap=2.0, timeout=90)
    done = done_keys(out_path)
    for l in open(sample_path):
        s = json.loads(l)
        dom = s["domain"]
        if dom in done:
            continue
        rec = {"domain": dom}
        try:
            series, st = cdx_series(http, dom)
            rec["cdx_status"], rec["series"] = st, series
            good = sorted((x for x in series if x[1] == "200" and "html" in x[2]), key=lambda x: x[0])
            if not good:  # fall back to any capture (redirects, parked pages)
                good = sorted(series, key=lambda x: x[0])
            picks = {}
            for x in good:
                picks.setdefault(x[0][:4], x[0])  # first capture of each year
            mid = None
            if s["access_date_max"]:
                target = (s["access_date_min"] or s["access_date_max"]).replace("-", "")
                mid = min(good, key=lambda x: abs(int(x[0][:8]) - int(target)))[0] if good else None
            years = sorted(picks)
            # cap at ~10 fetches: every year in the last 6 with captures, plus up to 3
            # evenly spaced earlier years (takeovers are mostly recent)
            recent, early = years[-6:], years[:-6]
            if len(early) > 3:
                early = [early[round(i * (len(early) - 1) / 2)] for i in range(3)]
            want = sorted({picks[y] for y in recent + early} | ({mid} if mid else set())
                          | ({good[-1][0]} if good else set()))
            rec["before_ts"], rec["after_ts"] = mid, (good[-1][0] if good else None)
            rec["snapshots"] = [snapshot(http, dom, ts) for ts in want]
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(out_path, rec)
        print("audit fetch", dom, len(rec.get("snapshots", [])), flush=True)


def lag_sample():
    """Domains with a WP:URLREQ usurpation report (for report-vs-bot-tag lag)."""
    out = os.path.join(P, "lag_sample.jsonl")
    seen = {json.loads(l)["domain"] for l in open(SAMPLE)}
    n = 0
    with open(out, "w") as f:
        for l in open(os.path.join(P, "domain_table.jsonl")):
            t = json.loads(l)
            if t.get("urlreq_report") and t["domain"] not in seen:
                f.write(json.dumps({k: t[k] for k in ("domain", "rank", "access_date_min", "access_date_max",
                                                       "sample_urls", "sample_pages", "urlreq_report")}) + "\n")
                n += 1
    print("lag sample", n)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "sample":
        sample()
    elif cmd == "lag_sample":
        lag_sample()
    elif cmd == "fetch":
        fetch()
    elif cmd == "fetch_lag":
        fetch(os.path.join(P, "lag_sample.jsonl"), os.path.join(P, "lag_snapshots.jsonl"))
