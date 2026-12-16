#!/usr/bin/env python3
"""Side experiment: can detection of non-campaign (non-gambling-list) hijacks improve?

Same rows, splits and STACK construction as scripts/bench_deep.py. Variants:
  STACK          the paper's model
  +LLM           STACK plus DeepSeek and Llama judge probabilities as features (judged on train and test rows)
  W              STACK with non-campaign positives up-weighted so they carry as much weight as campaign ones
  +LLM+W         both
  -KW            STACK without the keyword group (less gambling-specific)
Threshold 0.5 throughout, as in the paper. Writes experiments/noncampaign.json. Does not touch paper files."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from bench_deep import load, snap_text, tfidf, infra, GROUPS  # noqa: E402
from bench_eval import features, boot, P  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402
from sklearn.metrics.pairwise import cosine_similarity  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

LLM = {"llm_deepseek": "deepseek_deepseek_v4_1_flash_1017", "llm_llama": "meta_llama_llama_4_maverick"}
judge = {}
for k, tag in LLM.items():
    judge[k] = {}
    for l in open(os.path.join(P, f"llm_judgements_{tag}.jsonl")):
        j = json.loads(l)
        if j.get("p_hijacked") is not None: judge[k][j["domain"]] = j["p_hijacked"]

rows = load()
out = {}
for split in ("split_domain", "split_time"):
    tr = [r for r in rows if r[split] == "train"]; te = [r for r in rows if r[split] == "test"]
    ytr = np.array([r["y"] for r in tr]); yte = np.array([r["y"] for r in te])
    cov = {k: (sum(r["domain"] in v for r in tr) / len(tr), sum(r["domain"] in v for r in te) / len(te)) for k, v in judge.items()}
    skf = StratifiedKFold(5, shuffle=True, random_state=0)
    Ttr = [snap_text(r.get("after")) for r in tr]; Tte = [snap_text(r.get("after")) for r in te]
    oof = np.zeros(len(tr))
    for a, b in skf.split(Ttr, ytr):
        m = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)).fit([Ttr[i] for i in a], ytr[a])
        oof[b] = m.predict_proba([Ttr[i] for i in b])[:, 1]
    txt_te = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)).fit(Ttr, ytr).predict_proba(Tte)[:, 1]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    def sims(rs):
        B = [snap_text(r.get("before")) for r in rs]; A = [snap_text(r.get("after")) for r in rs]
        vec.fit(B + A); return np.array([cosine_similarity(vec.transform([b]), vec.transform([a]))[0, 0] for b, a in zip(B, A)])
    def F(rs, t, s):
        X = []
        for r, ti, si in zip(rs, t, s):
            f = features(r); f.update(infra(r)); f["txt_oof"] = ti; f["sim"] = si
            for k, v in judge.items(): f[k] = v.get(r["domain"], np.nan)  # GBT handles missing
            X.append(f)
        return X
    Ftr, Fte = F(tr, oof, sims(tr)), F(te, txt_te, sims(te))
    base = [c for c in Ftr[0] if c not in LLM]
    M = lambda X, cols: np.array([[x[c] for c in cols] for x in X], dtype=float)
    camp_tr = np.array([r["campaign"] for r in tr])
    w_nc = (ytr == 1) & (camp_tr == 0)
    wt = np.ones(len(tr)); wt[w_nc] = ((ytr == 1) & (camp_tr == 1)).sum() / max(1, w_nc.sum())
    variants = {"STACK": (base, None), "+LLM": (base + list(LLM), None), "W": (base, wt), "+LLM+W": (base + list(LLM), wt),
                "-KW": ([c for c in base if c not in GROUPS["keywords"]], None)}
    res = {"n_test": len(te), "llm_coverage_train_test": cov}
    for name, (cols, w) in variants.items():
        g = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, random_state=0).fit(M(Ftr, cols), ytr, sample_weight=w)
        s = g.predict_proba(M(Fte, cols))[:, 1]; pred = (s >= 0.5).astype(int)
        b = boot(list(yte), list(pred)); b["AP"] = round(float(average_precision_score(yte, s)), 3)
        pos = [i for i, r in enumerate(te) if r["y"] == 1]
        b["recall_campaign"] = round(float(np.mean([pred[i] for i in pos if te[i]["campaign"]])), 3)
        b["recall_other"] = round(float(np.mean([pred[i] for i in pos if not te[i]["campaign"]])), 3)
        b["n_other"] = sum(1 for i in pos if not te[i]["campaign"])
        b["fpr"] = {k: round(float(np.mean([pred[i] for i, r in enumerate(te) if r["y"] == 0 and r["kind"] == k])), 3) for k in ("dead", "live", "deviated")}
        res[name] = b
        print(split, name, "F1", b["f1"], "P", b["precision"][0], "AP", b["AP"], "rec camp/other", b["recall_campaign"], b["recall_other"], "fpr", b["fpr"], flush=True)
    out[split] = res
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "noncampaign.json"), "w"), indent=1)
