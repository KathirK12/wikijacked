#!/usr/bin/env python3
"""Cross-wiki check: for each finished wiki, sample 50 unmarked links to confirmed
usurped domains (seeded) and re-check them against the live article wikitext.
Writes data/processed/xwiki_audit.jsonl and prints per-wiki presence/marking."""
import collections, glob, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite
from extract_unmarked import classify
P = os.path.join(ROOT, "data", "processed")
conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
http = Polite(min_gap=1.0)
out = open(os.path.join(P, "xwiki_audit.jsonl"), "w")
for d in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "unmarked-*wiki-*"))):
    wiki = os.path.basename(d).split("-")[1]
    if wiki == "enwiki" or not glob.glob(os.path.join(d, "*.done")):
        continue
    rows = []
    for f in glob.glob(os.path.join(d, "*.jsonl")):
        rows += [r for r in map(json.loads, open(f)) if r["domain"] in conf]
    random.seed(hash(wiki) % 1000 + 20261210)
    sample = random.sample(rows, min(50, len(rows)))
    c = collections.Counter()
    for r in sample:
        resp = http.get(f"https://{wiki[:-4]}.wikipedia.org/w/index.php", params={"curid": r["page_id"], "action": "raw"})
        txt = resp.text if resp is not None and resp.status_code == 200 else ""
        pos = txt.find(r["url"])
        r["wiki"], r["now_present"] = wiki, pos >= 0
        r["now_marked"] = classify(txt, pos)["marked"] if pos >= 0 else None
        c["present"] += r["now_present"]; c["marked"] += bool(r["now_marked"])
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(wiki, len(sample), dict(c), flush=True)
