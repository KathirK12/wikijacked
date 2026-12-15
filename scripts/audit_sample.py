#!/usr/bin/env python3
"""Draw a random sample of unmarked links to confirmed usurped domains (seeded), and
re-check each against the article's current wikitext (is the link still there, still
unmarked?). Writes data/processed/audit_sample.jsonl and audit_domains.txt.
Usage: audit_sample.py [N]"""
import glob, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite
from extract_unmarked import classify
P = os.path.join(ROOT, "data", "processed")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
rows = []
for f in glob.glob(os.path.join(ROOT, "data", "raw", "unmarked-enwiki-*", "*.jsonl")):
    rows += [r for r in map(json.loads, open(f)) if r["domain"] in conf]
random.seed(20261210)
sample = random.sample(rows, N)
http = Polite(min_gap=1.0)
with open(os.path.join(P, "audit_sample.jsonl"), "w") as out:
    for r in sample:
        resp = http.get("https://en.wikipedia.org/w/index.php", params={"curid": r["page_id"], "action": "raw"})
        txt = resp.text if resp is not None and resp.status_code == 200 else ""
        pos = txt.find(r["url"])
        r["now_present"] = pos >= 0
        r["now_marked"] = classify(txt, pos)["marked"] if pos >= 0 else None
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
open(os.path.join(P, "audit_domains.txt"), "w").write("\n".join(sorted({r["domain"] for r in sample})) + "\n")
print("sample", N, "still present", sum(r["now_present"] for r in sample),
      "present and now marked", sum(1 for r in sample if r["now_marked"]), "domains", len({r["domain"] for r in sample}))
