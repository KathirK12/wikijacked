#!/usr/bin/env python3
"""Paired bootstrap: v2 variant minus the paper's STACK (base_t0.5, no fallback) on the same test rows.
The v2 variant is the one with the best out-of-fold F1 on gold training rows (no test-set selection).
Usage: compare.py   (reads results_v2.json and results_v2_ag.json)"""
import json, os
import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score
H = os.path.dirname(os.path.abspath(__file__))
base = json.load(open(os.path.join(H, "results_v2.json"))); ag = json.load(open(os.path.join(H, "results_v2_ag.json")))
out = {}
for sp in ("split_domain", "split_time"):
    y = np.array(base[sp]["y_test"]); c = np.array(base[sp]["camp_test"])
    p0 = np.array(base[sp]["base_t0.5"]["pred"])
    cands = {("ag", k): v for k, v in ag[sp].items() if isinstance(v, dict) and "pred" in v and k.endswith("t0.5")}
    cands.update({("noag", k): v for k, v in base[sp].items() if isinstance(v, dict) and "pred" in v and k.endswith("t0.5")})
    sel = max(cands, key=lambda k: cands[k]["oof_f1_gold"]); p1 = np.array(cands[sel]["pred"])
    fixed = ("ag", "base_t0.5"); p2 = np.array(ag[sp]["base_t0.5"]["pred"])
    rng = np.random.default_rng(0); n = len(y); R = {}
    for name, p in (("oof_selected:" + "/".join(sel), p1), ("fallback_only", p2)):
        d = []; dnc = []
        nc = ~((y == 1) & (c == 1))
        for _ in range(2000):
            i = rng.integers(0, n, n); j = i[nc[i]]
            d.append(f1_score(y[i], p[i]) - f1_score(y[i], p0[i]))
            dnc.append(recall_score(y[j], p[j]) - recall_score(y[j], p0[j]))
        R[name] = {"dF1": round(f1_score(y, p) - f1_score(y, p0), 4), "dF1_CI": [round(float(np.percentile(d, q)), 4) for q in (2.5, 97.5)],
                   "dRecall_noncampaign": round(recall_score(y[nc], p[nc]) - recall_score(y[nc], p0[nc]), 4),
                   "dRecall_nc_CI": [round(float(np.percentile(dnc, q)), 4) for q in (2.5, 97.5)],
                   "dPrecision": round(precision_score(y, p) - precision_score(y, p0), 4)}
    out[sp] = R; print(sp, json.dumps(R))
json.dump(out, open(os.path.join(H, "compare.json"), "w"), indent=1)
