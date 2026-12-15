"""Deeper benchmark analysis -> data/processed/bench_deep.json (+ bench_errors.jsonl).
Models (all fit on train only; thresholds and stacking via 5-fold out-of-fold predictions on train):
  LR      logistic regression on tabular features (RDAP, Wayback history, content drift, keywords, infrastructure)
  GBT     gradient-boosted trees on the same features
  TXT     TF-IDF (word + char n-grams) of the later snapshot's title/description/language -> logistic regression
  SIM     unsupervised before/after TF-IDF cosine similarity (threshold from train)
  STACK   GBT on tabular features + out-of-fold TXT score + SIM
Analyses: ablation by feature group, cross-campaign transfer, operating points (AP, recall at precision
0.90/0.95 with train-chosen thresholds), calibration (Brier, ECE), error rates by negative kind and by
positive content class, and an error list for manual analysis."""
import json, os, re, sys, math, random, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_eval import features, boot, prf, P, RULES, normalise_rdap
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline, make_union
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.metrics.pairwise import cosine_similarity

CUTOFF = os.environ.get("CUTOFF", "2025-07-01")
HOSTERS = re.compile(r"cloudflare|awsdns|domaincontrol|registrar-servers|dns\.com|gname|alidns|dnspod|parkingcrew|sedoparking|bodis|above\.com|namebright|dan\.com|afternic", re.I)
PARKNS = re.compile(r"parkingcrew|sedoparking|bodis|above\.com|dan\.com|afternic|parklogic|namebrightdns|domainnameshop", re.I)
REGS = ["godaddy", "namecheap", "gname", "dynadot", "porkbun", "namesilo", "tucows", "network solutions", "markmonitor", "csc ", "gandi", "ovh", "alibaba", "west263", "pdr"]

def infra(r):
    rd = r.get("rdap") or {}; ev = rd.get("events") or {}
    ns = " ".join(rd.get("nameservers") or []); rg = (rd.get("registrar") or "").lower()
    acc = r.get("access_date_min") or ""
    tr = (ev.get("transfer") or "")[:10]; lc = (ev.get("last changed") or "")[:10]
    f = {"ns_cloudflare": int("cloudflare" in ns.lower()), "ns_parking": int(bool(PARKNS.search(ns))),
         "ns_known_host": int(bool(HOSTERS.search(ns))),
         "transfer_after_access": int(bool(tr and acc and tr > acc)),
         "last_changed_year": int(lc[:4]) if lc else 0,
         "markmonitor_like": int(any(k in rg for k in ("markmonitor", "csc ", "safenames"))),}
    for k in REGS: f["reg_" + k.strip().replace(" ", "_")] = int(k in rg)
    return f

GROUPS = {"rdap": ["rdap_ok", "rereg_after_access", "reg_year"],
          "infra": None,  # filled from infra()
          "history": ["n_captures", "max_year_gap", "recent_non200_share", "len_ratio_last_first", "n_digests_recent"],
          "drift": ["title_jaccard", "lang_changed", "after_lang_en", "after_links", "after_bytes", "after_status_200"],
          "keywords": ["kw_gambling", "kw_adult", "kw_parking", "kw_pharma"],
          "text": ["txt_oof", "sim"]}

def snap_text(s):
    s = s or {}
    return " ".join(x for x in [s.get("title") or "", (s.get("description") or "")[:300], "lang_" + (s.get("lang") or "na")[:2]])

def load():
    rows = [json.loads(l) for l in open(os.path.join(P, "bench_raw.jsonl"))]
    rows = [normalise_rdap(r) for r in rows if not r.get("error") and r.get("series")]
    for r in rows:
        if r["kind"] == "urlreq": r["split_time"] = r["split_domain"] = "test"
        elif r["y"] == 1: r["split_time"] = "test" if (r.get("first_label") or "") >= CUTOFF else "train"
        else: r["split_time"] = r["split_domain"]
    judi = {l.split(",")[0] for l in open(os.path.join(P, "judi_domains.csv"))}
    isj = lambda r: r["domain"] in judi or r.get("registrable") in judi
    rows = [r for r in rows if r["y"] == 1 or not isj(r)]
    # positives must be confirmed usurped domains (>=3 usurped labels, >=half of links marked): URL change
    # requests that only touched some pages of a live site (moves, shutdowns) are not hijacks
    conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
    rows = [r for r in rows if r["y"] == 0 or r["domain"] in conf]
    for r in rows: r["campaign"] = int(isj(r))
    return rows

def tfidf():
    return make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30000, sublinear_tf=True),
                      TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=50000, sublinear_tf=True))

def ece(y, p, bins=10):
    y, p = np.array(y), np.array(p); e = 0
    for b in range(bins):
        m = (p >= b / bins) & (p < (b + 1) / bins + (b == bins - 1))
        if m.any(): e += m.mean() * abs(y[m].mean() - p[m].mean())
    return round(float(e), 3)

def thr_for_precision(y, s, target):
    order = np.argsort(-np.array(s)); y = np.array(y)[order]; s = np.array(s)[order]
    tp = np.cumsum(y); prec = tp / np.arange(1, len(y) + 1); best = None
    for i in range(len(y)):
        if prec[i] >= target and i >= 9: best = s[i]
    return best

def run_split(rows, split, out, errs):
    tr = [r for r in rows if r[split] == "train"]; te = [r for r in rows if r[split] == "test"]
    ytr = np.array([r["y"] for r in tr]); yte = np.array([r["y"] for r in te])
    # text model with out-of-fold scores on train
    Ttr = [snap_text(r.get("after")) for r in tr]; Tte = [snap_text(r.get("after")) for r in te]
    oof = np.zeros(len(tr)); skf = StratifiedKFold(5, shuffle=True, random_state=0)
    for a, b in skf.split(Ttr, ytr):
        m = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)); m.fit([Ttr[i] for i in a], ytr[a])
        oof[b] = m.predict_proba([Ttr[i] for i in b])[:, 1]
    txt = make_pipeline(tfidf(), LogisticRegression(max_iter=2000, C=4)).fit(Ttr, ytr)
    txt_te = txt.predict_proba(Tte)[:, 1]
    # before/after similarity
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    def sims(rs):
        B = [snap_text(r.get("before")) for r in rs]; A = [snap_text(r.get("after")) for r in rs]
        vec.fit(B + A); return np.array([cosine_similarity(vec.transform([b]), vec.transform([a]))[0, 0] for b, a in zip(B, A)])
    sim_tr, sim_te = sims(tr), sims(te)
    def F(rs, t, s):
        X = []
        for r, ti, si in zip(rs, t, s):
            f = features(r); f.update(infra(r)); f["txt_oof"] = ti; f["sim"] = si; X.append(f)
        return X
    Ftr, Fte = F(tr, oof, sim_tr), F(te, txt_te, sim_te)
    cols_all = list(Ftr[0]); GROUPS["infra"] = list(infra(tr[0]))
    tab = [c for c in cols_all if c not in ("txt_oof", "sim")]
    M = lambda X, cols: np.array([[x[c] for c in cols] for x in X], dtype=float)
    res = {"n_train": len(tr), "n_test": len(te), "pos_test": int(yte.sum()),
           "pos_test_noncampaign": int(sum(r["y"] == 1 and not r["campaign"] for r in te))}
    scores = {}
    def fit_gbt(cols):
        g = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, random_state=0)
        g.fit(M(Ftr, cols), ytr); oofg = np.zeros(len(tr))
        for a, b in skf.split(Ftr, ytr):
            gg = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, random_state=0).fit(M(Ftr, cols)[a], ytr[a])
            oofg[b] = gg.predict_proba(M(Ftr, cols)[b])[:, 1]
        return g.predict_proba(M(Fte, cols))[:, 1], oofg
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000, C=1)).fit(M(Ftr, tab), ytr)
    lr_oof = np.zeros(len(tr))
    for a, b in skf.split(Ftr, ytr):
        lr_oof[b] = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)).fit(M(Ftr, tab)[a], ytr[a]).predict_proba(M(Ftr, tab)[b])[:, 1]
    scores["LR"] = (lr.predict_proba(M(Fte, tab))[:, 1], lr_oof)
    scores["GBT"] = fit_gbt(tab)
    scores["TXT"] = (txt_te, oof)
    scores["SIM"] = (1 - sim_te, 1 - sim_tr)
    scores["STACK"] = fit_gbt(cols_all)
    for name, (s, so) in scores.items():
        t = 0.5 if name != "SIM" else float(np.quantile(so, 1 - ytr.mean()))
        pred = (s >= t).astype(int)
        b = boot(list(yte), list(pred)); b["AP"] = round(float(average_precision_score(yte, s)), 3)
        b["AUROC"] = round(float(roc_auc_score(yte, s)), 3)
        if name != "SIM":
            b["brier"] = round(float(brier_score_loss(yte, s)), 3); b["ece"] = ece(yte, s)
        for tgt in (0.9, 0.95):
            th = thr_for_precision(ytr, so, tgt)
            if th is not None:
                pr = (s >= th).astype(int); m = prf(list(yte), list(pr))
                b[f"at_train_p{int(tgt*100)}"] = {"thr": round(float(th), 3), "test_precision": round(m["precision"], 3), "test_recall": round(m["recall"], 3)}
        pos = [i for i, r in enumerate(te) if r["y"] == 1]
        b["recall_campaign"] = round(float(np.mean([pred[i] for i in pos if te[i]["campaign"]])), 3)
        b["recall_noncampaign"] = round(float(np.mean([pred[i] for i in pos if not te[i]["campaign"]])), 3) if any(not te[i]["campaign"] for i in pos) else None
        b["fpr_by_kind"] = {k: round(float(np.mean([pred[i] for i, r in enumerate(te) if r["kind"] == k])), 3) for k in ("dead", "live", "deviated") if any(r["kind"] == k for r in te)}
        res[name] = b
    # ablation: STACK minus one group
    res["ablation_drop_group"] = {}
    for g, cs in GROUPS.items():
        keep = [c for c in cols_all if c not in set(cs)]
        s, _ = fit_gbt(keep); pred = (s >= 0.5).astype(int); m = prf(list(yte), list(pred))
        res["ablation_drop_group"][g] = {"f1": round(m["f1"], 3), "AP": round(float(average_precision_score(yte, s)), 3)}
    res["ablation_only_group"] = {}
    for g, cs in GROUPS.items():
        s, _ = fit_gbt(cs); pred = (s >= 0.5).astype(int); m = prf(list(yte), list(pred))
        res["ablation_only_group"][g] = {"f1": round(m["f1"], 3), "AP": round(float(average_precision_score(yte, s)), 3)}
    # positive recall by later-content class (STACK)
    s = scores["STACK"][0]; pred = (s >= 0.5).astype(int)
    def cls(r):
        kw = (r.get("after") or {}).get("kw") or {}
        if kw.get("gambling", 0) >= 3: return "gambling"
        if kw.get("adult", 0) + kw.get("pharma_loan", 0) >= 3: return "adult/pharma"
        if kw.get("parking", 0) >= 2: return "parked"
        if ((r.get("after") or {}).get("bytes") or 0) < 1500: return "empty"
        return "other"
    byc = collections.defaultdict(list)
    for i, r in enumerate(te):
        if r["y"] == 1: byc[cls(r)].append(pred[i])
    res["STACK_recall_by_content"] = {k: {"n": len(v), "recall": round(float(np.mean(v)), 3)} for k, v in byc.items()}
    for i, r in enumerate(te):
        if pred[i] != r["y"]:
            errs.append({"split": split, "domain": r["domain"], "y": r["y"], "kind": r["kind"], "campaign": r["campaign"], "score": round(float(s[i]), 3),
                         "before": (r.get("before") or {}).get("title"), "after": (r.get("after") or {}).get("title"), "content": cls(r)})
    out[split] = res

def cross_campaign(rows, out):
    """Train on campaign positives + train negatives; test on held-out non-campaign positives vs test negatives, and vice versa."""
    neg_tr = [r for r in rows if r["y"] == 0 and r["split_domain"] == "train"]; neg_te = [r for r in rows if r["y"] == 0 and r["split_domain"] == "test"]
    camp = [r for r in rows if r["y"] == 1 and r["campaign"]]; non = [r for r in rows if r["y"] == 1 and not r["campaign"]]
    rnd = random.Random(0); rnd.shuffle(camp)
    camp_tr = camp[: int(0.7 * len(camp))]; camp_te = camp[int(0.7 * len(camp)):]
    def F(rs): return [dict(features(r), **infra(r)) for r in rs]
    res = {}
    for name, trp, tep in (("camp_to_noncamp", camp_tr, non), ("camp_to_camp", camp_tr, camp_te)):
        tr = trp + neg_tr; te = tep + neg_te
        Xtr, Xte = F(tr), F(te); cols = list(Xtr[0])
        g = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, random_state=0)
        g.fit([[x[c] for c in cols] for x in Xtr], [r["y"] for r in tr])
        s = g.predict_proba([[x[c] for c in cols] for x in Xte])[:, 1]; y = [r["y"] for r in te]
        m = prf(y, list((s >= 0.5).astype(int)))
        res[name] = {"n_pos_test": len(tep), "recall": round(m["recall"], 3), "precision": round(m["precision"], 3), "AP": round(float(average_precision_score(y, s)), 3)}
    out["cross_campaign"] = res

if __name__ == "__main__":
    rows = load(); out = {"n": len(rows), "by_kind": dict(collections.Counter(r["kind"] for r in rows)),
                          "pos_campaign": sum(r["y"] == 1 and r["campaign"] for r in rows), "pos_noncampaign": sum(r["y"] == 1 and not r["campaign"] for r in rows)}
    errs = []
    for sp in ("split_domain", "split_time"): run_split(rows, sp, out, errs)
    cross_campaign(rows, out)
    json.dump(out, open(os.path.join(P, "bench_deep.json"), "w"), indent=1)
    with open(os.path.join(P, "bench_errors.jsonl"), "w") as f:
        for e in errs: f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=1)[:6000])
