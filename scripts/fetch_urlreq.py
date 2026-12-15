#!/usr/bin/env python3
"""Download WP:URLREQ (current + archives) and related usurpation pages, then pull
out every request section that mentions usurpation, with the domains named and the
earliest signature date. These give domain-level report dates (for time-to-detection).

Writes data/raw/urlreq/*.wikitext and data/processed/urlreq_usurped_requests.jsonl
"""
import json
import os
import re
import time
import urllib.parse

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "urlreq")
PROC = os.path.join(ROOT, "data", "processed")
os.makedirs(RAW, exist_ok=True)
os.makedirs(PROC, exist_ok=True)
API = "https://en.wikipedia.org/w/api.php"
S = requests.Session()
S.headers["User-Agent"] = "UsurpedCitationsDataset/0.1 (academic research dataset build; low-rate)"

EXTRA = ["Wikipedia:Link rot/Usurpations", "Wikipedia:Reliable sources/Usurped sources",
         "Wikipedia:JUDI", "Wikipedia:Link rot/Cases/Squatters"]


def get(params, tries=6):
    params = {**params, "format": "json", "formatversion": 2, "maxlag": 5}
    for i in range(tries):
        try:
            r = S.get(API, params=params, timeout=60)
            if r.status_code == 200:
                d = r.json()
                if d.get("error", {}).get("code") == "maxlag":
                    raise RuntimeError("maxlag")
                return d
        except Exception as e:
            print("retry", i, e)
        time.sleep(2 ** i * 5)
    raise RuntimeError(f"failed {params}")


def titles():
    d = get({"action": "query", "list": "allpages", "apnamespace": 4,
             "apprefix": "Link rot/URL change requests", "aplimit": 500})
    return [p["title"] for p in d["query"]["allpages"]] + EXTRA


def wikitext(title):
    d = get({"action": "query", "prop": "revisions", "rvprop": "content|timestamp|ids",
             "rvslots": "main", "titles": title, "redirects": 1})
    pg = d["query"]["pages"][0]
    if "revisions" not in pg:
        return None
    return pg["revisions"][0]["slots"]["main"]["content"]


SECTION = re.compile(r"^==\s*([^=].*?)\s*==\s*$", re.M)
SIG_DATE = re.compile(r"(\d{1,2}:\d{2}, \d{1,2} [A-Z][a-z]+ \d{4}) \(UTC\)")
DOMAIN = re.compile(r"\b((?:[a-z0-9-]+\.)+(?:com|net|org|info|biz|co|uk|au|ca|de|fr|in|us|tv|me|io|nz|za|jp|ru|it|es|nl|eu|asia|ie|br|pl|se|no|dk|fi|be|ch|at|cz|mx|ar|cl|hk|sg|my|ph|id|tw|kr|cn|news|online|site|xyz|club|top|edu|gov)(?:\.[a-z]{2})?)\b", re.I)
NOT_DOMAINS = {"web.archive.org", "archive.org", "en.wikipedia.org", "wikipedia.org", "archive.today",
               "archive.ph", "archive.is", "webcitation.org", "ghostarchive.org", "toolforge.org"}


def main():
    reqs = []
    for t in titles():
        fn = os.path.join(RAW, re.sub(r"[^A-Za-z0-9]+", "_", t) + ".wikitext")
        if os.path.exists(fn):
            txt = open(fn, encoding="utf-8").read()
        else:
            txt = wikitext(t)
            time.sleep(1.5)
            if txt is None:
                print("missing", t)
                continue
            open(fn, "w", encoding="utf-8").write(txt)
        heads = list(SECTION.finditer(txt))
        for i, h in enumerate(heads):
            body = urllib.parse.unquote(txt[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(txt)])
            if not re.search(r"usurp|hijack|squat|gambl|casino|spam", h.group(1) + body, re.I):
                continue
            doms = sorted({d.lower().removeprefix("www.") for d in DOMAIN.findall(h.group(1) + "\n" + body)} - NOT_DOMAINS)
            dates = SIG_DATE.findall(body)
            reqs.append({
                "source_page": t, "heading": h.group(1),
                "mentions_usurp": bool(re.search(r"usurp", h.group(1) + body, re.I)),
                "first_signature": dates[0] if dates else None,
                "last_signature": dates[-1] if dates else None,
                "domains": doms, "body_chars": len(body),
            })
        print(t, "sections so far:", len(reqs))
    with open(os.path.join(PROC, "urlreq_usurped_requests.jsonl"), "w") as f:
        for r in reqs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("total request sections:", len(reqs), "mentioning usurp:", sum(r["mentions_usurp"] for r in reqs))


if __name__ == "__main__":
    main()
