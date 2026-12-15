"""Print compact yearly evidence for audit domains I have not labelled yet."""
import csv, json, sys, os
from polite import ROOT
P = os.path.join(ROOT, "data/processed")
done = {r["domain"] for r in csv.DictReader(open(os.path.join(P, "label_audit_claude_labels.csv")))}
samp = {json.loads(l)["domain"]: json.loads(l) for l in open(os.path.join(P, "label_audit_sample.jsonl"))}
i = len(done)
for l in open(os.path.join(P, sys.argv[1] if len(sys.argv) > 1 else "label_audit_snapshots.jsonl")):
    r = json.loads(l); d = r["domain"]
    if d in done: continue
    i += 1; s = samp.get(d, {})
    print(f"## {i}. {d} | {s.get('label')} {s.get('tier')} | acc {s.get('access_date_min')} | urls: {(s.get('sample_urls') or [''])[0][:70]}")
    for x in r.get("snapshots", []):
        kw = {k: v for k, v in (x.get("kw") or {}).items() if v}
        print(f"  {x['ts'][:6]} {x.get('status')} {x.get('lang') or '-'} | {(x.get('title') or '')[:75]} | {(x.get('description') or '')[:60]} {kw if kw else ''}")
    if r.get("error"): print("  ERROR", r["error"][:100])
