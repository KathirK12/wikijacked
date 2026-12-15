#!/usr/bin/env python3
"""Merge per-part JSONL into one deduplicated file and print headline counts.
Usage: summarize.py data/raw/enwiki-YYYYMMDD
Writes data/processed/usurped_citations.jsonl and domains.csv."""
import collections
import csv
import glob
import json
import os
import sys

src = sys.argv[1]
root = os.path.dirname(os.path.dirname(os.path.abspath(src)))
proc = sys.argv[2] if len(sys.argv) > 2 else os.path.join(root, "processed")
os.makedirs(proc, exist_ok=True)

parts = sorted(glob.glob(os.path.join(src, "*.jsonl")))
done = len(glob.glob(os.path.join(src, "*.done")))
total_parts = sum(1 for _ in open(os.path.join(src, "parts.txt")))
stats = collections.Counter()
for s in glob.glob(os.path.join(src, "*.stats.json")):
    for k, v in json.load(open(s)).items():
        stats[k] += v

seen = set()
by_kind = collections.Counter()
domains = collections.defaultdict(lambda: collections.Counter())
pages = set()
out_path = os.path.join(proc, "usurped_citations.jsonl")
with open(out_path, "w", encoding="utf-8") as out:
    for p in parts:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            key = (r["page_id"], r["char_offset"], r["template_index"])
            if key in seen:
                continue
            seen.add(key)
            by_kind[(r["label_source"], r["url_status"])] += 1
            domains[r["domain"]][r["url_status"]] += 1
            pages.add(r["page_id"])
            out.write(line)

with open(os.path.join(proc, "domains.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["domain", "usurped", "unfit", "total"])
    for d, c in sorted(domains.items(), key=lambda kv: -sum(kv[1].values())):
        w.writerow([d, c["usurped"], c["unfit"], sum(c.values())])

print(f"parts done: {done}/{total_parts}")
print(f"ns0 pages scanned: {stats['pages_ns0']:,}")
print(f"pages with a labelled citation: {len(pages):,}")
print(f"labelled citations: {len(seen):,}")
for k, v in by_kind.most_common():
    print(f"  {k[0]} / {k[1]}: {v:,}")
print(f"distinct domains: {len(domains):,}")
print("top 25 domains:")
for d, c in sorted(domains.items(), key=lambda kv: -sum(kv[1].values()))[:25]:
    print(f"  {d}: {sum(c.values()):,}")
print(f"parse errors: {stats['parse_errors']}")
