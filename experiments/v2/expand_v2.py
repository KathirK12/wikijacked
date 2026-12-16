#!/usr/bin/env python3
"""Training-only extra rows for the v2 non-campaign experiment (the paper's test set is untouched).
Silver positives: non-campaign domains with 1-2 usurped labels and >=50% of their enwiki links marked
(below the paper's confirmed threshold of 3 labels; the audit puts this stratum's precision near .7-.8).
Extra negatives: hard 'deviated' and 'dead' domains. Every row is forced into train, and any domain whose
registrable is already in the paper's test split is skipped. Writes experiments/v2/sample_extra.jsonl.
Usage: expand_v2.py N_DEV N_DEAD"""
import collections, csv, glob, json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))
from bench_sample import reg, SKIP, P, ROOT  # noqa: E402
import analyze_exposure as A  # noqa: E402
n_dev, n_dead = int(sys.argv[1]), int(sys.argv[2])
rnd = random.Random(20261216)
old = [json.loads(l) for l in open(os.path.join(P, "bench_sample.jsonl"))]
have = {r["domain"] for r in old}; test_regs = {r["registrable"] for r in old if r["split_domain"] == "test"}
judi = {l.split(",")[0] for l in open(os.path.join(P, "judi_domains.csv"))}
conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
table = {json.loads(l)["domain"]: json.loads(l) for l in open(os.path.join(P, "domain_table.jsonl"))}
en = [d for d in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "unmarked-*wiki-*"))) if "unmarked-enwiki-" in d][0]
agg, _ = A.per_domain(en)
ok = lambda d: d not in have and d not in judi and reg(d) not in judi and reg(d) not in test_regs and d not in SKIP
new = []
for r in csv.DictReader(open(os.path.join(P, "domains.csv"))):
    d = r["domain"]
    if not d or d in conf or d not in table or not ok(d) or int(r["usurped"]) < 1 or int(r["unfit"]) > 0: continue
    a = agg.get(d)
    if not a or a["marked"] / max(a["links"], 1) < 0.5: continue
    t = table[d]
    new.append({"domain": d, "registrable": t["registrable"], "y": 1, "kind": "usurped", "silver": 1, "first_label": None,
                "access_date_min": t["access_date_min"], "access_date_max": t["access_date_max"], "n_citations": t["n_citations"]})
labelled = set(l.split(",")[0] for l in open(os.path.join(P, "domains.csv")))
per = collections.defaultdict(collections.Counter); acc = {}
for f in glob.glob(os.path.join(ROOT, "data", "raw", "statuscounts-enwiki-*", "*.json")):
    d = json.load(open(f))
    for h, c in d["per_domain"].items(): per[h].update(c)
    for h, y in d.get("access_year_min", {}).items(): acc[h] = min(acc.get(h, y), y)
clean = lambda h: ok(h) and h not in labelled
pools = {"dead": sorted(h for h, c in per.items() if c["dead"] >= 3 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h)),
         "deviated": sorted(h for h, c in per.items() if c["deviated"] >= 1 and c["usurped"] == 0 and c["unfit"] == 0 and clean(h))}
for kind, n in (("deviated", n_dev), ("dead", n_dead)):
    for h in rnd.sample(pools[kind], min(n, len(pools[kind]))):
        y = acc.get(h)
        new.append({"domain": h, "registrable": reg(h), "y": 0, "kind": kind, "first_label": None,
                    "access_date_min": f"{y}-07-01" if y else None, "access_date_max": None, "n_citations": sum(per[h].values())})
for r in new: r["split_domain"] = r["split_time"] = "train"; r["batch"] = "v2"
rnd.shuffle(new)
with open(os.path.join(HERE, "sample_extra.jsonl"), "w") as f:
    for r in new: f.write(json.dumps(r) + "\n")
print("wrote", len(new), collections.Counter(r["kind"] for r in new))
