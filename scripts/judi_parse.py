"""Parse WP:Long-term abuse/Judi (WP:JUDI): bot batch statistics and the reported-domain archives."""
import re, json, glob, csv, pathlib, collections
from polite import ROOT
R = pathlib.Path(ROOT); U = R / "data/raw/urlreq"
txt = open(U / "Wikipedia_LTA_Judi.wikitext").read()
num = lambda s: int(s.replace(",", ""))
batches = []
for m in re.finditer(r"'''Batch (\d+(?:[, \-]+\d+)*)(?::\s*(\d{4}-\d{2}-\d{2}))?\s*(?:''')?(.*?)(?=\n'''Batch|\{\{collapse end\}\})", txt, re.S):
    b = {"batch": m.group(1).strip(), "date": m.group(2)}
    body = m.group(3)
    for key, pat in [("domains", r"\*\s*([\d,]+) domains"), ("pages_edited", r"Edit ([\d,]+) pages"),
                     ("archive_urls_added", r"Add ([\d,]+) archive URLs"), ("status_to_usurped", r"Change ([\d,]+) \{\{para\|url-status"),
                     ("citations_deleted", r"Delete ([\d,]+) citations"), ("webarchive_converted", r"Convert ([\d,]+) \{\{tlx\|webarchive")]:
        mm = re.search(pat, body); b[key] = num(mm.group(1)) if mm else None
    batches.append(b)
dom = {}
for f in sorted(glob.glob(str(U / "Wikipedia_LTA_Judi_DomainArchive*.wikitext"))) + [str(U / "Wikipedia_LTA_Judi.wikitext")]:
    arch = re.search(r"DomainArchive(\d)", f); arch = arch.group(1) if arch else "current"
    head = open(f).readline().strip()
    for line in open(f):
        mm = re.match(r"^:\*\s*([A-Za-z0-9.\-]+\.[A-Za-z]{2,}|\d+\.\d+\.\d+\.\d+)\s*$", line.strip())
        if mm:
            d = mm.group(1).lower(); d = d[4:] if d.startswith("www.") else d
            dom.setdefault(d, arch)
json.dump(batches, open(R / "data/processed/judi_batches.json", "w"), indent=1)
with open(R / "data/processed/judi_domains.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["domain", "archive"]); w.writerows(sorted(dom.items()))
lab = set(open(R / "data/processed/labelled_domains.txt").read().split())
conf = set(open(R / "data/processed/confirmed_usurped_domains.txt").read().split())
tot = {k: sum(b[k] or 0 for b in batches) for k in ("domains", "pages_edited", "archive_urls_added", "status_to_usurped", "citations_deleted")}
print("batches", len(batches), tot)
print("JUDI domains", len(dom), collections.Counter(dom.values()))
print("labelled enwiki domains in JUDI", len(lab & set(dom)), "of", len(lab), "; confirmed in JUDI", len(conf & set(dom)), "of", len(conf))
for b in batches: print(b)
