#!/usr/bin/env python3
"""Benchmark features, baselines and evaluation.

Input: data/processed/bench_raw.jsonl (bench_fetch.py). Every feature uses only
evidence dated before the cutoff, and nothing from Wikipedia labels.
Baselines:
  B1 rdap_rereg   RDAP registration date is after the earliest citation access date
  B2 drift        BEFORE vs AFTER archived homepage: title token Jaccard < 0.2 or language changed
  B3 spam_kw      AFTER homepage has gambling/adult/pharma or parking keywords
  B4 gbt          gradient-boosted trees over all features (fit on the train split)
  B5 llm_judge    pluggable: reads data/processed/llm_judgements.jsonl {domain, p_hijacked}
                  if present (see llm_judge_prompt.py); skipped otherwise
Metrics: precision, recall, F1 for the positive class and macro-F1, with 95%
bootstrap CIs (1,000 resamples), on both the domain-held-out and temporal splits.
Writes data/processed/bench_features.csv and bench_results.json."""
import csv
import json
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
TOK = re.compile(r"[a-z0-9À-￿]{3,}")


def toks(s):
    return set(TOK.findall((s or "").lower()))


def jacc(a, b):
    a, b = toks(a), toks(b)
    return len(a & b) / len(a | b) if a and b else (1.0 if not a and not b else 0.0)


def normalise_rdap(r):
    """Make RDAP evidence comparable across positives and negatives, which were looked up at different
    times through different routes: keep only events/registrar/nameservers, and only for TLDs that the
    IANA RDAP bootstrap serves (otherwise treat RDAP as unavailable for every row)."""
    from polite import rdap_url
    rd = r.get("rdap") or {}
    if not rdap_url(r.get("registrable") or r["domain"]):
        r["rdap"] = {}
    else:
        r["rdap"] = {k: rd[k] for k in ("events", "registrar", "nameservers") if k in rd}
    return r


def features(r):
    ev = (r.get("rdap") or {}).get("events") or {}
    regd = (ev.get("registration") or "")[:10]
    acc = r.get("access_date_min") or ""
    series = r.get("series") or []
    b, a = r.get("before") or {}, r.get("after") or {}
    kw = a.get("kw") or {}
    lens = [int(x[4]) for x in series if x[4].isdigit()]
    years = sorted({x[0][:4] for x in series})
    gaps = [int(y2) - int(y1) for y1, y2 in zip(years, years[1:])]
    recent = [x for x in series if x[0] >= "2024"]
    f = {
        "rdap_ok": int(bool(regd)),
        "rereg_after_access": int(bool(regd and acc and regd > acc)),
        "reg_year": int(regd[:4]) if regd else 0,
        "n_captures": len(series),
        "max_year_gap": max(gaps) if gaps else 0,
        "recent_non200_share": (sum(1 for x in recent if x[1] != "200") / len(recent)) if recent else 0,
        "len_ratio_last_first": math.log((lens[-1] + 1) / (lens[0] + 1)) if lens else 0,
        "n_digests_recent": len({x[3] for x in recent}),
        "title_jaccard": jacc(b.get("title"), a.get("title")),
        "lang_changed": int(bool(b.get("lang") and a.get("lang") and b["lang"][:2] != a["lang"][:2])),
        "after_lang_en": int((a.get("lang") or "")[:2] == "en"),
        "kw_gambling": kw.get("gambling", 0), "kw_adult": kw.get("adult", 0),
        "kw_parking": kw.get("parking", 0), "kw_pharma": kw.get("pharma_loan", 0),
        "after_links": a.get("n_links", 0) or 0, "after_bytes": a.get("bytes", 0) or 0,
        "after_status_200": int(a.get("cdx_status") == "200"),
    }
    return f


RULES = {
    "B1_rdap_rereg": lambda f: f["rereg_after_access"],
    "B2_drift": lambda f: int(f["title_jaccard"] < 0.2 or f["lang_changed"]),
    "B3_spam_kw": lambda f: int(f["kw_gambling"] + f["kw_adult"] + f["kw_pharma"] >= 2 or f["kw_parking"] >= 1),
}


def prf(y, p):
    tp = sum(1 for a, b in zip(y, p) if a == 1 and b == 1)
    fp = sum(1 for a, b in zip(y, p) if a == 0 and b == 1)
    fn = sum(1 for a, b in zip(y, p) if a == 1 and b == 0)
    tn = len(y) - tp - fp - fn
    pr = tp / (tp + fp) if tp + fp else 0
    rc = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0
    npv = tn / (tn + fn) if tn + fn else 0
    spec = tn / (tn + fp) if tn + fp else 0
    f0 = 2 * npv * spec / (npv + spec) if npv + spec else 0
    return {"precision": pr, "recall": rc, "f1": f1, "macro_f1": (f1 + f0) / 2}


def boot(y, p, n=1000, seed=0):
    rnd = random.Random(seed)
    base = prf(y, p)
    stats = {k: [] for k in base}
    idx = list(range(len(y)))
    for _ in range(n):
        s = [rnd.choice(idx) for _ in idx]
        m = prf([y[i] for i in s], [p[i] for i in s])
        for k in m:
            stats[k].append(m[k])
    return {k: [round(base[k], 3), round(sorted(v)[25], 3), round(sorted(v)[974], 3)] for k, v in stats.items()}


def main():
    rows = [json.loads(l) for l in open(os.path.join(P, "bench_raw.jsonl"))]
    rows = [normalise_rdap(r) for r in rows if not r.get("error") and r.get("series")]
    # temporal split: positives first labelled on/after CUTOFF are test; negatives keep the
    # registrable-domain hash split so the two splits share negatives' assignment
    cutoff = os.environ.get("CUTOFF", "2025-07-01")
    for r in rows:
        if r["kind"] == "urlreq":  # non-JUDI URLREQ reports: always held-out test
            r["split_time"] = r["split_domain"] = "test"
        elif r["y"] == 1:
            r["split_time"] = "test" if (r.get("first_label") or "") >= cutoff else "train"
        else:
            r["split_time"] = r["split_domain"]
    judi = set()
    jf = os.path.join(P, "judi_domains.csv")
    if os.path.exists(jf):
        judi = {l.split(",")[0] for l in open(jf)}
    # a negative on the WP:JUDI report list is a probable unlabelled positive: drop it
    rows = [r for r in rows if r["y"] == 1 or not (r["domain"] in judi or r.get("registrable") in judi)]
    # positives must be confirmed usurped domains (>=3 usurped labels, >=half of links marked): URL change
    # requests that only touched some pages of a live site (moves, shutdowns) are not hijacks
    conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
    rows = [r for r in rows if r["y"] == 0 or r["domain"] in conf]
    X = [features(r) for r in rows]
    isj = lambda r: r["domain"] in judi or r.get("registrable") in judi
    cols = list(X[0])
    with open(os.path.join(P, "bench_features.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["domain", "y", "kind", "split_domain", "split_time"] + cols)
        for r, x in zip(rows, X):
            w.writerow([r["domain"], r["y"], r["kind"], r["split_domain"], r["split_time"]] + [x[c] for c in cols])
    llm = {}  # model -> {domain: p}; one file per model from llm_judge.py
    import glob
    for lf in sorted(glob.glob(os.path.join(P, "llm_judgements*.jsonl"))):
        for l in open(lf):
            j = json.loads(l)
            if j.get("p_hijacked") is not None:
                llm.setdefault(j.get("model", "llm"), {})[j["domain"]] = j["p_hijacked"]
    from sklearn.ensemble import HistGradientBoostingClassifier
    results = {"n": len(rows), "cutoff": cutoff, "by_kind": {}}
    for k in ("usurped", "dead", "live", "deviated"):
        results["by_kind"][k] = sum(1 for r in rows if r["kind"] == k)
    for split in ("split_domain", "split_time"):
        tr = [i for i, r in enumerate(rows) if r[split] == "train"]
        te = [i for i, r in enumerate(rows) if r[split] == "test"]
        y = [rows[i]["y"] for i in te]
        res = {"n_train": len(tr), "n_test": len(te), "pos_test": sum(y)}
        for name, rule in RULES.items():
            res[name] = boot(y, [rule(X[i]) for i in te])
        clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=0)
        clf.fit([[X[i][c] for c in cols] for i in tr], [rows[i]["y"] for i in tr])
        res["B4_gbt"] = boot(y, list(clf.predict([[X[i][c] for c in cols] for i in te])))
        for model, jm in llm.items():
            cover = [i for i in te if rows[i]["domain"] in jm]
            if len(cover) < 0.9 * len(te):
                continue  # incomplete run: do not report on a biased subset
            k = "B5_llm:" + model
            res[k] = boot([rows[i]["y"] for i in cover], [int(jm[rows[i]["domain"]] >= 0.5) for i in cover])
            res[k]["n"] = len(cover)
            pos = [i for i in cover if rows[i]["y"] == 1]
            res[k]["recall_judi"] = round(sum(jm[rows[i]["domain"]] >= 0.5 for i in pos if isj(rows[i])) / max(1, sum(isj(rows[i]) for i in pos)), 3)
            res[k]["recall_non_judi"] = round(sum(jm[rows[i]["domain"]] >= 0.5 for i in pos if not isj(rows[i])) / max(1, sum(not isj(rows[i]) for i in pos)), 3)
        # per-negative-kind false positive rate for the learned model
        pred = dict(zip(te, clf.predict([[X[i][c] for c in cols] for i in te])))
        res["gbt_fpr_by_kind"] = {k: round(sum(pred[i] for i in te if rows[i]["kind"] == k) /
                                           max(1, sum(1 for i in te if rows[i]["kind"] == k)), 3)
                                  for k in ("dead", "live", "deviated")}
        # recall on JUDI-campaign positives vs the rest (keyword baselines are partly circular on JUDI)
        for grp, sel in (("judi", lambda r: r["domain"] in judi or r.get("registrable") in judi),
                         ("non_judi", lambda r: not (r["domain"] in judi or r.get("registrable") in judi))):
            pos = [i for i in te if rows[i]["y"] == 1 and sel(rows[i])]
            res["recall_" + grp] = {"n": len(pos), **{name: round(sum(rule(X[i]) for i in pos) / max(1, len(pos)), 3)
                                                     for name, rule in RULES.items()},
                                    "B4_gbt": round(sum(pred[i] for i in pos) / max(1, len(pos)), 3)}
        results[split] = res
    json.dump(results, open(os.path.join(P, "bench_results.json"), "w"), indent=1)
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
