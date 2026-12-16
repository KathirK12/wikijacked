#!/usr/bin/env python3
"""v2 experiment: does more (silver) non-campaign training data help detect non-campaign hijacks?
Test sets are exactly the paper's (bench_deep.load() splits); extra rows from experiments/v2/raw_extra.jsonl
are added to TRAIN only. Variants vary silver weight, LLM-judge features and the decision threshold
(0.5, or the F1-best threshold on out-of-fold training scores). Writes experiments/v2/results_v2.json."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))
from bench_deep import load, snap_text, tfidf, infra, normalise_rdap  # noqa: E402
from bench_eval import features, boot, P  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.metrics import average_precision_score, f1_score  # noqa: E402
from sklearn.metrics.pairwise import cosine_similarity  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

LLM = {"llm_deepseek": "deepseek_deepseek_v4_1_flash_1017", "llm_llama": "meta_llama_llama_4_maverick"}
judge = {k: {} for k in LLM}
for k, tag in LLM.items():
    for l in open(os.path.join(P, f"llm_judgements_{tag}.jsonl")):
        j = json.loads(l)
        if j.get("p_hijacked") is not None: judge[k][j["domain"]] = j["p_hijacked"]
rows = load()
extra = []
import glob
for f in sorted(glob.glob(os.path.join(HERE, "raw_extra*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if r.get("error") or not r.get("series"): continue
        r = normalise_rdap(r); r["campaign"] = 0; r["split_domain"] = r["split_time"] = "train"; extra.append(r)
AG = os.environ.get("AG") == "1"  # substitute the latest usable capture when the latest one is empty
def _empty(x):
    x = x or {}
    return not (x.get("title") or x.get("description")) or x.get("status") not in (200, None) or (x.get("bytes") or 0) < 500
ag = {}
if AG and os.path.exists(os.path.join(HERE, "after_good.jsonl")):
    for l in open(os.path.join(HERE, "after_good.jsonl")):
        j = json.loads(l)
        if not _empty(j["after_good"]): ag[j["domain"]] = j["after_good"]
for r in rows + extra:
    r["after_fallback"] = 0
    if AG and _empty(r.get("after")) and r["domain"] in ag:
        g = dict(ag[r["domain"]]); g["cdx_status"] = "200"; r["after"] = g; r["after_fallback"] = 1
print("after_good used", sum(r["after_fallback"] for r in rows + extra))
print("extra rows", len(extra), "silver pos", sum(r["y"] for r in extra), flush=True)

def run(split):
    base_tr = [r for r in rows if r[split] == "train"]; te = [r for r in rows if r[split] == "test"]
    tr = base_tr + extra
    ytr = np.array([r["y"] for r in tr]); yte = np.array([r["y"] for r in te])
    is_x = np.array([i >= len(base_tr) for i in range(len(tr))])
    skf = StratifiedKFold(5, shuffle=True, random_state=0)
    Ttr = [snap_text(r.get("after")) for r in tr]; Tte = [snap_text(r.get("after")) for r in te]
    def txt_scores(mask):  # text model trained on the masked train rows; OOF within them
        idx = np.where(mask)[0]; oof = np.full(len(tr), np.nan)
        for a, b in skf.split(idx, ytr[idx]):
            m = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)).fit([Ttr[i] for i in idx[a]], ytr[idx[a]])
            oof[idx[b]] = m.predict_proba([Ttr[i] for i in idx[b]])[:, 1]
        m = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)).fit([Ttr[i] for i in idx], ytr[idx])
        return oof, m.predict_proba(Tte)[:, 1]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    def sims(rs):
        B = [snap_text(r.get("before")) for r in rs]; A = [snap_text(r.get("after")) for r in rs]
        vec.fit(B + A); return np.array([cosine_similarity(vec.transform([b]), vec.transform([a]))[0, 0] for b, a in zip(B, A)])
    s_tr, s_te = sims(tr), sims(te)
    M = lambda X, cols: np.array([[x[c] for c in cols] for x in X], dtype=float)
    res = {"n_train_base": len(base_tr), "n_extra": int(is_x.sum()), "n_test": len(te)}
    for use_x in (False, True):
        if use_x and not is_x.any(): continue
        mask = np.ones(len(tr), bool) if use_x else ~is_x
        oof, t_te = txt_scores(mask)
        def F(rs, t, s):
            X = []
            for r, ti, si in zip(rs, t, s):
                f = features(r); f.update(infra(r)); f["txt_oof"] = ti; f["sim"] = si; f["after_fallback"] = r["after_fallback"]
                for k, v in judge.items(): f[k] = v.get(r["domain"], np.nan)
                X.append(f)
            return X
        Ftr = [x for x, m in zip(F(tr, oof, s_tr), mask) if m]; Fte = F(te, t_te, s_te)
        y = ytr[mask]; silver = is_x[mask] & (y == 1)
        base = [c for c in Fte[0] if c not in LLM]
        for llm in (False, True):
            cols = base + (list(LLM) if llm else [])
            for sw in ((1.0,) if not use_x else (0.3, 0.6, 1.0)):
                w = np.where(silver, sw, 1.0)
                mk = lambda: HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, random_state=0)
                X = M(Ftr, cols); s = mk().fit(X, y, sample_weight=w).predict_proba(M(Fte, cols))[:, 1]
                o = np.zeros(len(y))
                for a, b in skf.split(X, y): o[b] = mk().fit(X[a], y[a], sample_weight=w[a]).predict_proba(X[b])[:, 1]
                gold = ~is_x[mask]  # choose threshold on gold training rows only
                ths = np.linspace(0.2, 0.8, 25); tbest = float(ths[np.argmax([f1_score(y[gold], o[gold] >= t) for t in ths])])
                oof_f1 = round(float(f1_score(y[gold], o[gold] >= 0.5)), 4)  # model selection uses training data only
                for tn, t in (("t0.5", 0.5), ("tOOF", tbest)):
                    pred = (s >= t).astype(int); b = boot(list(yte), list(pred))
                    b["AP"] = round(float(average_precision_score(yte, s)), 3); b["threshold"] = round(t, 3)
                    pos = [i for i, r in enumerate(te) if r["y"] == 1]
                    b["recall_campaign"] = round(float(np.mean([pred[i] for i in pos if te[i]["campaign"]])), 3)
                    b["recall_other"] = round(float(np.mean([pred[i] for i in pos if not te[i]["campaign"]])), 3)
                    nc = [i for i, r in enumerate(te) if not (r["y"] == 1 and r["campaign"])]  # non-campaign view
                    b["f1_noncampaign"] = round(float(f1_score(yte[nc], pred[nc])), 3)
                    b["fpr"] = {k: round(float(np.mean([pred[i] for i, r in enumerate(te) if r["y"] == 0 and r["kind"] == k])), 3) for k in ("dead", "live", "deviated")}
                    name = f"{'X' if use_x else 'base'}{'+LLM' if llm else ''}{f'_w{sw}' if use_x else ''}_{tn}"
                    b["oof_f1_gold"] = oof_f1; b["pred"] = pred.tolist(); res[name] = b
                    print(split, name, "F1", b["f1"], "P", b["precision"][0], "AP", b["AP"], "rec c/o", b["recall_campaign"], b["recall_other"], "F1nc", b["f1_noncampaign"], "fpr", b["fpr"], flush=True)
    res["y_test"] = yte.tolist(); res["camp_test"] = [r["campaign"] for r in te]
    return res

out = {s: run(s) for s in ("split_domain", "split_time")}
json.dump(out, open(os.path.join(HERE, f"results_v2{'_ag' if AG else ''}.json"), "w"), indent=1)
