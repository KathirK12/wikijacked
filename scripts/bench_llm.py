#!/usr/bin/env python3
"""Score the LLM judges (llm_judge.py outputs) on the same rows and splits as bench_deep.py.

For each model with judgements covering >=90% of a split's test set: F1 at p>=0.5 with bootstrap CI,
AP, recall on campaign vs other positives, FPR per negative kind, unparsed share, and how many test
rows the judge could not score. Missing or unparsed judgements count as p=0.5-1e-9 (i.e. negative)
for F1 and rank in the middle for AP, so a model is not rewarded for skipping hard rows.
Writes data/processed/bench_llm.json."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_deep import load  # noqa: E402
from bench_eval import boot, P  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

rows = load()
out = {}
for f in sorted(glob.glob(os.path.join(P, "llm_judgements_*.jsonl"))):
    js = [json.loads(l) for l in open(f)]
    if not js: continue
    model = js[0]["model"]; jm = {j["domain"]: j["p_hijacked"] for j in js}
    res = {"reasoning": any(j.get("reasoning") for j in js)}
    for split in ("split_domain", "split_time"):
        te = [r for r in rows if r[split] == "test"]
        cov = sum(r["domain"] in jm for r in te)
        if cov < 0.9 * len(te):
            res[split] = {"incomplete": f"{cov}/{len(te)}"}; continue
        p = [jm.get(r["domain"]) for r in te]
        unparsed = sum(x is None for x in p)
        s = [0.5 - 1e-9 if x is None else x for x in p]
        y = [r["y"] for r in te]
        b = boot(y, [int(x >= 0.5) for x in s])
        pos = [(r, x) for r, x in zip(te, s) if r["y"] == 1]
        rec = lambda g: round(sum(x >= 0.5 for r, x in pos if r["campaign"] == g) / max(1, sum(r["campaign"] == g for r, _ in pos)), 3)
        fpr = {k: round(sum(x >= 0.5 for r, x in zip(te, s) if r["y"] == 0 and r["kind"] == k) /
                        max(1, sum(r["y"] == 0 and r["kind"] == k for r in te)), 3) for k in ("dead", "live", "deviated")}
        res[split] = {"n": len(te), "covered": cov, "unparsed": unparsed, **b,
                      "ap": round(average_precision_score(y, s), 3),
                      "recall_campaign": rec(1), "recall_other": rec(0), "fpr_by_kind": fpr}
    out[model] = res
json.dump(out, open(os.path.join(P, "bench_llm.json"), "w"), indent=1)
for m, r in out.items():
    d, t = r.get("split_domain", {}), r.get("split_time", {})
    print(m, "| dom F1", d.get("f1"), "AP", d.get("ap"), "rec", d.get("recall_campaign"), d.get("recall_other"),
          "fpr", d.get("fpr_by_kind"), "unparsed", d.get("unparsed"), "| time F1", t.get("f1"), "AP", t.get("ap"), d.get("incomplete", ""))
