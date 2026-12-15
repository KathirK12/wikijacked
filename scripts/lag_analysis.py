"""Detection lag: takeover change point (Wayback) -> URL change request report -> bot tag.
Two change-point sources: (a) automatic bisection (lag_changes.jsonl), (b) manual audit change year (H labels).
Output: data/processed/lag_summary.json"""
import csv, json, statistics as st, datetime as dt, collections, pathlib
P = pathlib.Path(__file__).resolve().parent.parent / "data/processed"
def d(s):
    s = str(s)
    return dt.date(int(s[:4]), int(s[4:6]) if len(s) >= 6 and s[4:6].isdigit() else 7, 15 if len(s) >= 6 else 1)
def iso(s): return dt.date.fromisoformat(s[:10])
def yrs(a, b): return (b - a).days / 365.25
tag = {}
for l in open(P / "tag_dates.jsonl"):
    r = json.loads(l)
    if r.get("tag_rev"):
        t = iso(r["tag_rev"]["timestamp"]); tag[r["domain"]] = min(t, tag.get(r["domain"], t))
rep = {}
for l in open(P / "urlreq_usurped_requests.jsonl"):
    r = json.loads(l)
    try: t = dt.datetime.strptime(r["first_signature"], "%H:%M, %d %B %Y").date()
    except Exception: continue
    for dom in r["domains"]: rep[dom] = min(t, rep.get(dom, t))
judi = {r["domain"]: r["archive"] for r in csv.DictReader(open(P / "judi_domains.csv"))}
def summ(xs):
    xs = sorted(xs)
    if not xs: return {"n": 0}
    q = st.quantiles(xs, n=4) if len(xs) > 1 else [xs[0]] * 3
    return {"n": len(xs), "median": round(st.median(xs), 2), "q1": round(q[0], 2), "q3": round(q[2], 2),
            "mean": round(st.mean(xs), 2), "share_neg": round(sum(x < 0 for x in xs) / len(xs), 3),
            "share_gt1y": round(sum(x > 1 for x in xs) / len(xs), 3), "share_gt3y": round(sum(x > 3 for x in xs) / len(xs), 3)}
out = {}
# (a) automatic
auto = [json.loads(l) for l in open(P / "lag_changes.jsonl")]
out["auto_result_counts"] = dict(collections.Counter(r.get("result") for r in auto))
cp_auto = {r["domain"]: d(r["first_diff_ts"][:6]) for r in auto if r.get("result") == "change"}
# (b) manual
cp_man = {}
for r in csv.DictReader(open(P / "label_audit_claude_labels.csv")):
    if r["label"] == "H" and r["change_year"]: cp_man[r["domain"]] = dt.date(int(r["change_year"]), 7, 1)
for name, cp in (("auto", cp_auto), ("manual", cp_man)):
    to_tag = [yrs(cp[x], tag[x]) for x in cp if x in tag]
    to_rep = [yrs(cp[x], rep[x]) for x in cp if x in rep]
    j = [yrs(cp[x], tag[x]) for x in cp if x in tag and x in judi]
    nj = [yrs(cp[x], tag[x]) for x in cp if x in tag and x not in judi]
    out[name] = {"n_changepoints": len(cp), "change_to_tag": summ(to_tag), "change_to_report": summ(to_rep),
                 "change_to_tag_judi": summ(j), "change_to_tag_nonjudi": summ(nj),
                 "change_year_hist": dict(sorted(collections.Counter(v.year for v in cp.values()).items()))}
out["report_to_tag"] = summ([yrs(rep[x], tag[x]) for x in rep if x in tag])
out["n_reported_domains"] = len(rep); out["n_tagged_domains"] = len(tag)
# agreement auto vs manual
both = [x for x in cp_auto if x in cp_man]
out["auto_vs_manual"] = {"n": len(both), "abs_diff_years_median": round(st.median([abs(yrs(cp_auto[x], cp_man[x])) for x in both]), 2) if both else None,
                         "within_1y": sum(abs(yrs(cp_auto[x], cp_man[x])) <= 1 for x in both)}
json.dump(out, open(P / "lag_summary.json", "w"), indent=1); print(json.dumps(out, indent=1))
