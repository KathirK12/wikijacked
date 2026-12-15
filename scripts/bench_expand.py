"""Append more benchmark domains to bench_sample.jsonl (existing rows untouched; bench_fetch resumes).
Adds positives (all non-campaign confirmed domains with a label date first, then campaign ones) and
more negatives, weighted toward the hard 'deviated' kind. Splits: a registrable domain keeps its
existing split; new registrables are held out with probability 0.3 (seeded).
Usage: bench_expand.py N_POS N_DEV N_DEAD N_LIVE"""
import json, os, random, sys, collections, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_sample import reg, SKIP, P, ROOT
n_pos, n_dev, n_dead, n_live = (int(x) for x in sys.argv[1:5])
rnd = random.Random(20261214)
old = [json.loads(l) for l in open(os.path.join(P, "bench_sample.jsonl"))]
have = {r["domain"] for r in old}; split = {r["registrable"]: r["split_domain"] for r in old}
judi = {l.split(",")[0] for l in open(os.path.join(P, "judi_domains.csv"))}
labelled = set(l.split(",")[0] for l in open(os.path.join(P, "domains.csv")))
conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
table = {json.loads(l)["domain"]: json.loads(l) for l in open(os.path.join(P, "domain_table.jsonl"))}
tags = {}
for l in open(os.path.join(P, "tag_dates.jsonl")):
    r = json.loads(l)
    if r.get("tag_rev") and r["domain"] not in tags: tags[r["domain"]] = r["tag_rev"]["timestamp"][:10]
pos = [d for d in conf if d in tags and d in table and d not in have]
nonj = [d for d in pos if d not in judi and table[d]["registrable"] not in judi]; rnd.shuffle(nonj)
j = [d for d in pos if d not in set(nonj)]; rnd.shuffle(j)
pos = (nonj + j)[:n_pos]
per = collections.defaultdict(collections.Counter); acc = {}
for f in glob.glob(os.path.join(ROOT, "data", "raw", "statuscounts-enwiki-*", "*.json")):
    d = json.load(open(f))
    for h, c in d["per_domain"].items(): per[h].update(c)
    for h, y in d.get("access_year_min", {}).items(): acc[h] = min(acc.get(h, y), y)
lregs = {reg(d) for d in labelled if d}
clean = lambda h: h not in labelled and h not in SKIP and h not in have and reg(h) not in lregs and h not in judi
pools = {"dead": [h for h, c in per.items() if c["dead"] >= 3 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h)],
         "live": [h for h, c in per.items() if c["live"] >= 5 and c["dead"] == 0 and c["usurped"] == 0 and clean(h)],
         "deviated": [h for h, c in per.items() if c["deviated"] >= 1 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h)]}
print("pools", {k: len(v) for k, v in pools.items()}, "pos avail", len(pos), "non-campaign", len(nonj))
def sp(rg):
    if rg not in split: split[rg] = "test" if rnd.random() < 0.3 else "train"
    return split[rg]
new = []
for d in pos:
    t = table[d]
    new.append({"domain": d, "registrable": t["registrable"], "y": 1, "kind": "usurped", "first_label": tags[d],
                "access_date_min": t["access_date_min"], "access_date_max": t["access_date_max"], "n_citations": t["n_citations"]})
for kind, n in (("deviated", n_dev), ("dead", n_dead), ("live", n_live)):
    for h in rnd.sample(pools[kind], min(n, len(pools[kind]))):
        y = acc.get(h)
        new.append({"domain": h, "registrable": reg(h), "y": 0, "kind": kind, "first_label": None,
                    "access_date_min": f"{y}-07-01" if y else None, "access_date_max": None, "n_citations": sum(per[h].values())})
for r in new:
    r["split_domain"] = sp(r["registrable"]); r["split_time"] = r["split_domain"]; r["batch"] = "expand1"
rnd.shuffle(new)
with open(os.path.join(P, "bench_sample.jsonl"), "a") as f:
    for r in new: f.write(json.dumps(r) + "\n")
print("appended", len(new), collections.Counter(r["kind"] for r in new), "non-campaign pos", sum(1 for r in new if r["y"] == 1 and r["domain"] in set(nonj)))
