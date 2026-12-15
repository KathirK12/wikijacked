#!/usr/bin/env python3
"""Recompute original_url/domain in usurped_citations.jsonl with recursive archive
unwrapping, then rewrite domains.csv and labelled_domains.txt."""
import collections, csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_usurped import original_url, domain_of
from polite import ROOT
P = os.path.join(ROOT, "data", "processed")
src = os.path.join(P, "usurped_citations.jsonl"); tmp = src + ".tmp"
doms = collections.defaultdict(collections.Counter); changed = 0
with open(tmp, "w", encoding="utf-8") as out:
    for line in open(src, encoding="utf-8"):
        r = json.loads(line)
        ou = original_url(r["url"]); d = domain_of(ou)
        if d != r["domain"]:
            changed += 1
        r["original_url"], r["domain"] = ou, d
        doms[d][r["url_status"]] += 1
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
os.replace(tmp, src)
rows = sorted(doms.items(), key=lambda kv: -sum(kv[1].values()))
with open(os.path.join(P, "domains.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["domain", "usurped", "unfit", "total"])
    for d, c in rows:
        w.writerow([d, c["usurped"], c["unfit"], sum(c.values())])
with open(os.path.join(P, "labelled_domains.txt"), "w") as f:
    for d, _ in rows:
        if d and d not in ("web.archive.org", "archive.org", "archive.today", "archive.ph", "archive.is", "webcitation.org"):
            f.write(d + "\n")
print("rows changed:", changed, "domains:", len(doms))
