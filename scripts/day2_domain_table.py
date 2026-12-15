#!/usr/bin/env python3
"""Build data/processed/domain_table.jsonl: one row per labelled domain with
citation counts, sample articles/URLs, access-date and archive-date ranges, the
registrable domain (for RDAP) and the first WP:URLREQ report that names it."""
import collections
import json
import os
import re
import sys
from datetime import datetime

import tldextract
from dateutil import parser as dparser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, domain_list  # noqa: E402

PROC = os.path.join(ROOT, "data", "processed")
EXTRACT = tldextract.TLDExtract(cache_dir=os.path.join(ROOT, "data", "raw", "tld_cache"))
WB_TS = re.compile(r"web\.archive\.org/web/(\d{8})")


def pdate(s):
    if not s:
        return None
    s = re.sub(r"<!--.*?-->|\{\{.*?\}\}|\[\[|\]\]", "", s).strip()
    if not s:
        return None
    try:
        d = dparser.parse(s, default=datetime(1900, 1, 1), fuzzy=True)
        if 1995 <= d.year <= 2027:
            return d.date().isoformat()
    except Exception:
        pass
    m = re.search(r"(199\d|20[0-2]\d)", s)
    return f"{m.group(1)}-01-01" if m else None


def sig_date(s):
    try:
        return dparser.parse(s.replace(" (UTC)", "")).date().isoformat()
    except Exception:
        return None


def main():
    # URLREQ reports: domain -> earliest report date
    reports = {}
    for line in open(os.path.join(PROC, "urlreq_usurped_requests.jsonl")):
        r = json.loads(line)
        if not r["mentions_usurp"]:
            continue
        d = sig_date(r["first_signature"]) if r["first_signature"] else None
        for dom in r["domains"]:
            if dom.endswith("toolforge.org"):
                continue
            prev = reports.get(dom)
            if d and (prev is None or d < prev["date"]):
                reports[dom] = {"date": d, "heading": r["heading"], "page": r["source_page"]}
            elif prev is None:
                reports[dom] = {"date": d, "heading": r["heading"], "page": r["source_page"]}

    agg = collections.defaultdict(lambda: {
        "n": 0, "pages": collections.Counter(), "urls": [], "access": [], "archive": [],
        "status": collections.Counter(), "source": collections.Counter(), "page_titles": {}})
    for line in open(os.path.join(PROC, "usurped_citations.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        a = agg[r["domain"]]
        a["n"] += 1
        a["pages"][r["page_id"]] += 1
        a["page_titles"].setdefault(r["page_id"], r["page_title"])
        if len(a["urls"]) < 10:
            a["urls"].append(r["original_url"])
        p = r["params"]
        ad = pdate(p.get("access-date") or p.get("accessdate"))
        if ad:
            a["access"].append(ad)
        arch = p.get("archive-date") or p.get("archivedate")
        ard = pdate(arch)
        if not ard:
            m = WB_TS.search(p.get("archive-url") or p.get("archiveurl") or r["url"] or "")
            if m:
                ard = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:8]}"
        if ard:
            a["archive"].append(ard)
        a["status"][r["url_status"]] += 1
        a["source"][r["label_source"]] += 1

    out = os.path.join(PROC, "domain_table.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for rank, row in enumerate(domain_list(), 1):
            dom = row["domain"]
            a = agg.get(dom)
            if not a:
                continue
            ext = EXTRACT(dom)
            reg = ext.top_domain_under_public_suffix if hasattr(ext, "top_domain_under_public_suffix") else ext.registered_domain
            rep = reports.get(dom) or reports.get(reg)
            acc = sorted(a["access"])
            arc = sorted(a["archive"])
            f.write(json.dumps({
                "rank": rank, "domain": dom, "registrable": reg, "suffix": ext.suffix,
                "n_citations": a["n"], "n_pages": len(a["pages"]),
                "url_status": dict(a["status"]), "label_source": dict(a["source"]),
                "access_date_min": acc[0] if acc else None, "access_date_max": acc[-1] if acc else None,
                "archive_date_min": arc[0] if arc else None, "archive_date_max": arc[-1] if arc else None,
                "urlreq_report": rep,
                "sample_pages": [{"page_id": pid, "title": a["page_titles"][pid]} for pid, _ in a["pages"].most_common(5)],
                "sample_urls": a["urls"],
            }, ensure_ascii=False) + "\n")
    print("domains:", len(agg), "with URLREQ report:", sum(1 for d in agg if d in reports))


if __name__ == "__main__":
    main()
