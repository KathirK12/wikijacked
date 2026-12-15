#!/usr/bin/env python3
"""Downstream exposure: for each confirmed usurped domain (most-cited first), ask the
Common Crawl URL index of the latest crawl how many pages it captured from the
domain, with their detected languages and HTTP status. Pages captured from a
hijacked domain flow into web-scale LLM training corpora.
Resumable. Writes data/processed/cc_index.jsonl.  Usage: cc_index.py [CRAWL_ID]"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
OUT = os.path.join(P, "cc_index.jsonl")
LIMIT = 200


def main():
    crawl = sys.argv[1] if len(sys.argv) > 1 else "CC-MAIN-2026-47"
    http = Polite(min_gap=3.0, timeout=180, max_tries=8)
    conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
    done = done_keys(OUT)
    n = 0
    for l in open(os.path.join(P, "domain_table.jsonl")):
        d = json.loads(l)
        dom = d["domain"]
        if dom not in conf or dom in done:
            continue
        rec = {"domain": dom, "rank": d["rank"], "crawl": crawl}
        try:
            r = http.get(f"https://index.commoncrawl.org/{crawl}-index",
                         params={"url": dom, "matchType": "domain", "output": "json", "limit": LIMIT,
                                 "fl": "url,status,mime,languages,timestamp"}, ok=(200, 404))
            rec["http_status"] = r.status_code
            caps = [json.loads(x) for x in r.text.splitlines() if x.startswith("{") and '"url"' in x]
            rec["captures"] = len(caps)  # capped at LIMIT
            rec["status"] = dict(collections.Counter(c.get("status") for c in caps))
            rec["languages"] = dict(collections.Counter((c.get("languages") or "?").split(",")[0] for c in caps))
            rec["sample_urls"] = [c["url"] for c in caps[:5]]
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(OUT, rec)
        n += 1
        if n % 50 == 0:
            print(f"cc: {n} domains, last rank {d['rank']}", flush=True)
    print("cc: finished", n, flush=True)


if __name__ == "__main__":
    main()
