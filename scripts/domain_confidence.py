"""Add audit-based confidence to every labelled domain -> data/processed/domain_table_release.jsonl.
Fields: label (majority of usurped/unfit), label_tier (by number of labelled citations, the audit strata),
audit_precision_strict / audit_precision_lenient ([point, lo, hi] Wilson 95% CI for that label and tier),
confirmed (in confirmed_usurped_domains.txt), campaign (listed in WP:JUDI archives),
rdap_reregistered_after_access / rdap_transfer_after_access (ownership-change evidence; None if no RDAP record)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT
P = os.path.join(ROOT, "data", "processed")
prec = json.load(open(os.path.join(P, "label_audit_precision.json")))["groups"]
conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split())
judi = {l.split(",")[0] for l in open(os.path.join(P, "judi_domains.csv"))}
rdap = {}
for l in open(os.path.join(P, "rdap.jsonl")):
    x = json.loads(l); rdap[x["registrable"]] = x.get("events") or {}
TIERS = [("1-2", 1, 2), ("3-20", 3, 20), ("21-200", 21, 200), ("201-max", 201, 10**12)]
n = 0
with open(os.path.join(P, "domain_table_release.jsonl"), "w") as f:
    for l in open(os.path.join(P, "domain_table.jsonl")):
        r = json.loads(l); us = r.get("url_status") or {}
        lab = "usurped" if us.get("usurped", 0) >= us.get("unfit", 0) else "unfit"
        tier = next(t for t, lo, hi in TIERS if lo <= r["n_citations"] <= hi) if r["n_citations"] >= 1 else "1-2"
        g = prec.get(f"{lab}:{tier}", {})
        r.update(label=lab, label_tier=tier, audit_precision_strict=g.get("precision_strict_H"),
                 audit_precision_lenient=g.get("precision_lenient_HP"), confirmed=r["domain"] in conf,
                 campaign=r["domain"] in judi or r.get("registrable") in judi)
        ev = rdap.get(r.get("registrable") or r["domain"]); acc = (r.get("access_date_min") or "")[:10]
        r["rdap_reregistered_after_access"] = None if not ev or not acc else bool((ev.get("registration") or "")[:10] > acc)
        r["rdap_transfer_after_access"] = None if not ev or not acc else bool((ev.get("transfer") or "")[:10] > acc)
        f.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1
print("wrote", n)
