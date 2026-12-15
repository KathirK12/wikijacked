"""Why did the bot miss them? Breakdown of unmarked links to confirmed-usurped domains (enwiki Dec 2026)."""
import json, glob, collections, pathlib
from polite import ROOT
R = pathlib.Path(ROOT)
conf = set(open(R / "data/processed/confirmed_usurped_domains.txt").read().split())
c = collections.Counter(); tmpl = collections.Counter(); doms = collections.Counter(); n = 0
for f in glob.glob(str(R / "data/raw/unmarked-enwiki-20261201/*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["marked"] or r["domain"] not in conf: continue
        n += 1
        t = r["template"] or "(bare link)"
        kind = ("cs1/2 template" if t.startswith(("cite", "citation")) else "bare/external link" if t == "(bare link)" else "other template")
        c[(kind, "archive" if r["has_archive"] else "no-archive", "ref" if r["in_ref"] else "body/ext-links", r["url_status"] or "-")] += 1
        tmpl[t] += 1; doms[r["domain"]] += 1
out = {"n_unmarked": n, "by_kind": [[list(k), v] for k, v in c.most_common()],
       "top_templates": tmpl.most_common(25), "top_domains": doms.most_common(25)}
json.dump(out, open(R / "data/processed/unmarked_why.json", "w"), indent=1)
print(n); [print(v, k) for k, v in c.most_common(20)]; print(tmpl.most_common(15)); print(doms.most_common(10))
