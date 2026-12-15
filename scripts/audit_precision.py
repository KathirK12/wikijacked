"""Label-precision audit: Wilson CIs by source label and tier; Cohen's kappa vs second annotator if present."""
import csv, json, math, collections, pathlib
from polite import ROOT
P = pathlib.Path(ROOT) / "data/processed"
def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 3
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h
samp = {json.loads(l)["domain"]: json.loads(l) for l in open(P / "label_audit_sample.jsonl")}
lab = {r["domain"]: r for r in csv.DictReader(open(P / "label_audit_claude_labels.csv"))}
rows = []
for d, r in lab.items():
    s = samp.get(d)
    if s: rows.append((s["label"], s["tier"], r["label"], r["kind"], r["change_year"]))
out = {"n_labelled": len(rows), "n_sample": len(samp), "groups": {}}
def summarize(name, rs):
    c = collections.Counter(x[2] for x in rs); dec = [x for x in rs if x[2] != "U"]
    strict = wilson(sum(x[2] == "H" for x in dec), len(dec))
    lenient = wilson(sum(x[2] in "HP" for x in dec), len(dec))
    out["groups"][name] = {"n": len(rs), "counts": dict(c), "n_decidable": len(dec),
        "precision_strict_H": [round(v, 3) for v in strict], "precision_lenient_HP": [round(v, 3) for v in lenient]}
summarize("all", rows)
for lbl in ("usurped", "unfit"):
    summarize(lbl, [x for x in rows if x[0] == lbl])
    for t in ("1-2", "3-20", "21-200", "201-max"):
        rs = [x for x in rows if x[0] == lbl and x[1] == t]
        if rs: summarize(f"{lbl}:{t}", rs)
out["kind_counts"] = dict(collections.Counter(x[3] for x in rows if x[2] in "HP"))
out["change_year_counts"] = dict(sorted(collections.Counter(x[4] for x in rows if x[4]).items()))
wl = pathlib.Path(ROOT) / "annotation/will_labels.csv"
if wl.exists():
    w = {r["domain"]: r["label"] for r in csv.DictReader(open(wl)) if r.get("label")}
    pairs = [(lab[d]["label"], w[d]) for d in w if d in lab]
    if pairs:
        cats = sorted({a for p in pairs for a in p}); n = len(pairs)
        po = sum(a == b for a, b in pairs) / n
        pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
        out["kappa"] = {"n": n, "agreement": round(po, 3), "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None}

# Stratified estimate: weight each tier's precision by its share of the label's domains
# (tiers are sampled equally, so the raw pooled rate over-weights big domains), and also by
# its share of citations (what a reader following a random labelled citation would meet).
import csv as _csv
dt = {json.loads(l)["domain"] for l in open(P / "domain_table.jsonl")}
TIERS = {"1-2": (1, 2), "3-20": (3, 20), "21-200": (21, 200), "201-max": (201, 10**9)}
popd = collections.Counter(); popc = collections.Counter()
for r in _csv.DictReader(open(P / "domains.csv")):
    if not r["domain"] or r["domain"] not in dt: continue
    for lbl, other in (("usurped", "unfit"), ("unfit", "usurped")):
        if int(r[lbl]) > int(r[other]):
            for t, (lo, hi) in TIERS.items():
                if lo <= int(r["total"]) <= hi:
                    popd[(lbl, t)] += 1; popc[(lbl, t)] += int(r["total"])
def strat(lbl, weights, key):
    est, var = 0.0, 0.0
    W = sum(weights[(lbl, t)] for t in TIERS)
    for t in TIERS:
        rs = [x for x in rows if x[0] == lbl and x[1] == t and x[2] != "U"]
        if not rs: continue
        w = weights[(lbl, t)] / W; p = sum(x[2] in key for x in rs) / len(rs)
        est += w * p; var += w * w * p * (1 - p) / len(rs)
    return [round(est, 3), round(max(0, est - 1.96 * var ** .5), 3), round(min(1, est + 1.96 * var ** .5), 3)]
out["stratified"] = {lbl: {"by_domain_strict": strat(lbl, popd, "H"), "by_domain_lenient": strat(lbl, popd, "HP"),
                           "by_citation_strict": strat(lbl, popc, "H"), "by_citation_lenient": strat(lbl, popc, "HP"),
                           "pop_domains": {t: popd[(lbl, t)] for t in TIERS}} for lbl in ("usurped", "unfit")}
json.dump(out, open(P / "label_audit_precision.json", "w"), indent=1)
print(json.dumps(out, indent=1))
