#!/usr/bin/env python3
"""Per labelled domain (most-cited first):
  A) Wayback CDX monthly series of the homepage (status, mime, digest, length);
  B) up to 4 archived homepage snapshots (first, last, and the pair around the biggest size jump) (raw id_ mode, first 256 KB only) with
     title, html lang, meta description and spam/parking keyword hits.
Nothing is fetched from the live domain, only from archive.org.
Resumable. Writes data/processed/wayback.jsonl.  Usage: wayback.py [LIMIT]"""
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys  # noqa: E402

OUT = os.path.join(ROOT, "data", "processed", "wayback.jsonl")
CDX = "https://web.archive.org/cdx/search/cdx"
TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)
LANG = re.compile(rb"<html[^>]*\blang=[\"']?([A-Za-z-]+)", re.I)
DESC = re.compile(rb"<meta[^>]+name=[\"']description[\"'][^>]*content=[\"']([^\"']*)", re.I)
KEYWORDS = {
    "gambling": rb"casino|slot\s?gacor|slot online|judi|togel|sportsbook|betting|bet365|poker online|toto|baccarat|situs",
    "adult": rb"porn|xxx|escort|sex cam|onlyfans",
    "parking": rb"domain (?:is )?for sale|buy this domain|parked|sedo|afternic|dan\.com|hugedomains|this domain may be for sale|godaddy",
    "pharma_loan": rb"viagra|cialis|payday loan|crypto casino|forex",
}
MAX_BYTES = 256 * 1024


def cdx_series(http, domain):
    r = http.get(CDX, params={"url": domain + "/", "output": "json", "collapse": "timestamp:6",
                              "fl": "timestamp,statuscode,mimetype,digest,length"})
    if r is None or r.status_code != 200 or not r.text.strip():
        return [], (r.status_code if r is not None else None)
    rows = r.json()
    return rows[1:] if rows else [], 200


def pick(series, k=4):
    """Earliest and latest good homepage captures, plus the pair around the largest
    jump in page size between consecutive good captures (a takeover candidate)."""
    import math
    good = sorted((s for s in series if s[1] == "200" and "html" in s[2] and s[4].isdigit()), key=lambda s: s[0])
    if not good:
        return []
    chosen = [good[0], good[-1]]
    best, at = 0.0, None
    for i in range(1, len(good)):
        jump = abs(math.log(int(good[i][4]) + 1) - math.log(int(good[i - 1][4]) + 1))
        if good[i][3] != good[i - 1][3] and jump > best:
            best, at = jump, i
    if at is not None:
        chosen += [good[at - 1], good[at]]
    out = []
    for s in sorted(chosen, key=lambda s: s[0]):
        if s not in out:
            out.append(s)
    return out[:k]


def snapshot(http, domain, ts):
    url = f"https://web.archive.org/web/{ts}id_/http://{domain}/"
    # a single capture that keeps returning 503 is usually broken, not rate limiting:
    # give up after 3 tries instead of backing off for ~20 minutes
    tries, http.max_tries = http.max_tries, min(3, http.max_tries)
    try:
        r = http.get(url, stream=True)
    except RuntimeError:
        return {"ts": ts, "error": "gave_up_503"}
    finally:
        http.max_tries = tries
    if r is None:
        return {"ts": ts, "error": "none"}
    body = b""
    try:
        for chunk in r.iter_content(16384):
            body += chunk
            if len(body) >= MAX_BYTES:
                break
    finally:
        r.close()
    rec = {"ts": ts, "status": r.status_code, "bytes": len(body)}
    m = TITLE.search(body)
    rec["title"] = html.unescape(m.group(1).decode("utf-8", "replace")).strip()[:300] if m else None
    m = LANG.search(body)
    rec["lang"] = m.group(1).decode().lower() if m else None
    m = DESC.search(body)
    rec["description"] = html.unescape(m.group(1).decode("utf-8", "replace"))[:300] if m else None
    low = body.lower()
    rec["kw"] = {k: len(re.findall(p, low)) for k, p in KEYWORDS.items()}
    rec["n_links"] = low.count(b"<a ")
    return rec


CDX_FILE = os.path.join(ROOT, "data", "processed", "wayback_cdx.jsonl")
CDX_CACHE = {}


def load_cache():
    if os.path.exists(CDX_FILE):
        for line in open(CDX_FILE):
            r = json.loads(line)
            CDX_CACHE[r["domain"]] = (r.get("series") or [], r.get("cdx_status"))


def cached_series(dom):
    """Wait for wayback_cdx.py (the only CDX caller) to reach this domain, so the
    two workers never hit the CDX API at the same time."""
    import time
    while dom not in CDX_CACHE:
        time.sleep(60)
        load_cache()
    return CDX_CACHE[dom]


def main():
    # wayback.py [LIMIT]  or  wayback.py --domains FILE  (priority list; queries CDX itself)
    only = None
    limit = None
    if len(sys.argv) > 2 and sys.argv[1] == "--domains":
        only = [l.strip() for l in open(sys.argv[2]) if l.strip()]
    elif len(sys.argv) > 1:
        limit = int(sys.argv[1])
    http = Polite(min_gap=1.5, timeout=90)
    done = done_keys(OUT)
    load_cache()
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "domain_table.jsonl"))]
    if limit:
        rows = rows[:limit]
    if only is not None:
        by = {r["domain"]: r for r in rows}
        rows = [by.get(d, {"domain": d, "rank": None}) for d in only]
    n = 0
    for row in rows:
        dom = row["domain"]
        if dom in done:
            continue
        rec = {"domain": dom, "rank": row["rank"]}
        try:
            if only is not None and dom not in CDX_CACHE:
                series, st = cdx_series(http, dom)
            else:
                series, st = cached_series(dom)
            rec["cdx_status"] = st
            rec["series"] = series
            rec["snapshots"] = [snapshot(http, dom, s[0]) for s in pick(series)]
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(OUT, rec)
        n += 1
        if n % 25 == 0:
            print(f"wayback: {n} domains, last rank {row['rank']}", flush=True)
    print("wayback: finished", n, flush=True)


if __name__ == "__main__":
    main()
