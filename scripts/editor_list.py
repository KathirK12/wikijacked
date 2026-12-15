"""Editor worklist: unmarked enwiki links to confirmed-usurped domains, with the fix each one needs."""
import json, glob, csv, collections, pathlib
from polite import ROOT
R = pathlib.Path(ROOT)
conf = set(open(R / "data/processed/confirmed_usurped_domains.txt").read().split())
def fix(r):
    t = r["template"] or ""
    if t.startswith(("cite", "citation", "#invoke:cite")):
        if r["has_archive"]: return "set url-status=usurped"
        return "add archive-url/archive-date, then url-status=usurped"
    if not t: return "wrap in {{Usurped}} with an archived copy, or convert to a citation template"
    return "replace link with an archived copy or remove (template has no status field)"
rows = []
for f in sorted(glob.glob(str(R / "data/raw/unmarked-enwiki-20261201/*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if r["marked"] or r["domain"] not in conf: continue
        rows.append({"page_title": r["title"], "page_id": r["page_id"], "section": r["section"] or "",
                     "domain": r["domain"], "url": r["url"], "template": r["template"] or "(bare link)",
                     "has_archive": r["has_archive"], "url_status": r["url_status"] or "",
                     "in_ref": r["in_ref"], "suggested_fix": fix(r),
                     "article_url": "https://en.wikipedia.org/wiki/" + r["title"].replace(" ", "_")})
rows.sort(key=lambda x: (x["page_title"], x["domain"]))
with open(R / "release/enwiki_unmarked_candidates.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), collections.Counter(r["suggested_fix"] for r in rows).most_common())
pages = collections.Counter(r["page_title"] for r in rows)
print("pages", len(pages), pages.most_common(5))
