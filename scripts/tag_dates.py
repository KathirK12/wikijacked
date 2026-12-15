#!/usr/bin/env python3
"""When was each domain's citation first marked usurped/unfit, and by whom?
For each labelled domain (most-cited first) and its top sample articles, binary-search
the article's revision history for the first revision in which a citation to the
domain carries url-status=usurped/unfit or sits inside {{Usurped}}.
Resumable. Writes data/processed/tag_dates.jsonl.
Usage: tag_dates.py PAGES_PER_DOMAIN [LIMIT]"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append  # noqa: E402

OUT = os.path.join(ROOT, "data", "processed", "tag_dates.jsonl")
API = "https://en.wikipedia.org/w/api.php"
STATUS = re.compile(r"url-?status\s*=\s*(usurped|unfit)|dead-?url\s*=\s*(usurped|unfit)", re.I)
USURPED_TPL = re.compile(r"\{\{\s*usurped", re.I)


def api(http, **params):
    http = API_HTTP
    params.update({"format": "json", "formatversion": 2, "maxlag": 5})
    for _ in range(5):
        r = http.get(API, params=params)
        d = r.json()
        if d.get("error", {}).get("code") == "maxlag":
            import time
            time.sleep(30)
            continue
        return d
    raise RuntimeError("maxlag persisted")


def tagged(text, domain):
    if not text:
        return False
    for m in re.finditer(re.escape(domain), text, re.I):
        p = m.start()
        start = text.rfind("{{", max(0, p - 2000), p)
        end = text.find("}}", p)
        if start >= 0 and end > 0 and STATUS.search(text[start:end]):
            return True
        if USURPED_TPL.search(text[max(0, p - 400):p]):
            return True
    return False


def revisions(http, page_id):
    revs, cont = [], {}
    while True:
        d = api(http, action="query", prop="revisions", pageids=page_id, rvlimit=500, rvdir="newer",
                rvprop="ids|timestamp|user|comment|flags", **cont)
        pg = d["query"]["pages"][0]
        revs += pg.get("revisions", [])
        if "continue" not in d or len(revs) > 60000:
            return revs
        cont = {"rvcontinue": d["continue"]["rvcontinue"]}


def content(http, revid):
    # index.php?action=raw is served by the CDN and is far less throttled than
    # prop=revisions&rvprop=content on the action API.
    r = http.get("https://en.wikipedia.org/w/index.php", params={"oldid": revid, "action": "raw"})
    if r is None or r.status_code != 200:
        return None  # deleted/suppressed revision
    return r.text


def current(http, page_id):
    r = http.get("https://en.wikipedia.org/w/index.php", params={"curid": page_id, "action": "raw"})
    return r.text if r is not None and r.status_code == 200 else None


def fast_path(http, page_id, domain):
    """One small API call: only GreenC bot's edits to the page (the bot that adds
    almost all usurped tags). Returns (rev, calls) or (None, calls) to fall back."""
    if not tagged(current(http, page_id), domain):
        return "not_tagged_now", 1
    d = api(http, action="query", prop="revisions", pageids=page_id, rvlimit=500, rvdir="newer",
            rvuser="GreenC bot", rvprop="ids|timestamp|user|comment|flags")
    bots = d["query"]["pages"][0].get("revisions", [])
    calls = 1
    lo, hi = 0, len(bots) - 1
    if not bots or not tagged(content(http, bots[hi]["revid"]), domain):
        return None, calls + (1 if bots else 0)
    calls += 1
    while lo < hi:
        mid = (lo + hi) // 2
        calls += 1
        if tagged(content(http, bots[mid]["revid"]), domain):
            hi = mid
        else:
            lo = mid + 1
    rev = bots[lo]
    calls += 1
    if rev.get("parentid") and not tagged(content(http, rev["parentid"]), domain):
        return rev, calls
    return None, calls


CANDIDATE = re.compile(r"usurp|judi|urlreq|waybackmedic|wayback medic|archive|dead link|link rot", re.I)


def _search(http, revs, idxs, domain):
    """First position p in idxs whose revision is tagged (assumes the last is tagged)."""
    lo, hi, calls = 0, len(idxs) - 1, 0
    while lo < hi:
        mid = (lo + hi) // 2
        calls += 1
        if tagged(content(http, revs[idxs[mid]]["revid"]), domain):
            hi = mid
        else:
            lo = mid + 1
    return idxs[lo], calls


def first_tagged(http, revs, domain):
    """Index of the first tagged revision. Tags are mostly added by link-rot bots, so
    search bot/archive edits first, confirm the revision before is untagged, and fall
    back to a full binary search when that check fails."""
    last = len(revs) - 1
    if not tagged(content(http, revs[last]["revid"]), domain):
        return None, 1, "not_tagged_now"
    calls = 1
    cands = [i for i, r in enumerate(revs)
             if "bot" in (r.get("user") or "").lower() or CANDIDATE.search(r.get("comment") or "")]
    if last not in cands:
        cands.append(last)
    i, c = _search(http, revs, cands, domain)
    calls += c
    if i == 0:
        return 0, calls, "candidate"
    calls += 1
    if not tagged(content(http, revs[i - 1]["revid"]), domain):
        return i, calls, "candidate"
    j, c = _search(http, revs, list(range(0, i)), domain)
    return j, calls + c, "full"


API_HTTP = Polite(min_gap=3.0)  # action API is throttled harder than action=raw


def main():
    per = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    http = Polite(min_gap=1.0)
    done = set()
    if os.path.exists(OUT):
        for l in open(OUT):
            r = json.loads(l)
            done.add((r["domain"], r["page_id"]))
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "domain_table.jsonl"))]
    if limit:
        rows = rows[:limit]
    if os.environ.get("DOMAINS_JSONL"):  # priority subset, e.g. the audit and lag samples
        want = [json.loads(x)["domain"] for x in open(os.environ["DOMAINS_JSONL"])]
        by = {r["domain"]: r for r in rows}
        rows = [by[d] for d in want if d in by]
    n = 0
    for row in rows:
        dom = row["domain"]
        for sp in row["sample_pages"][:per]:
            if (dom, sp["page_id"]) in done:
                continue
            rec = {"domain": dom, "rank": row["rank"], "page_id": sp["page_id"], "title": sp["title"]}
            try:
                rev, c0 = fast_path(http, sp["page_id"], dom)
                if rev == "not_tagged_now":
                    rec.update({"content_calls": c0, "method": "not_tagged_now", "tag_rev": None})
                    append(OUT, rec); n += 1
                    continue
                if rev:
                    rec.update({"content_calls": c0, "method": "greenc_fast",
                                "tag_rev": {k: rev.get(k) for k in ("revid", "timestamp", "user", "comment", "minor")},
                                "prev_rev": {"revid": rev.get("parentid")}})
                    append(OUT, rec); n += 1
                    if n % 25 == 0:
                        print(f"tag_dates: {n} pages, last rank {row['rank']}", flush=True)
                    continue
                revs = revisions(http, sp["page_id"])
                rec["n_revisions"] = len(revs)
                i, calls, how = first_tagged(http, revs, dom) if revs else (None, 0, "no_revisions")
                rec["content_calls"] = calls
                rec["method"] = how
                if i is not None:
                    r = revs[i]
                    rec["tag_rev"] = {k: r.get(k) for k in ("revid", "timestamp", "user", "comment", "minor")}
                    rec["prev_rev"] = {k: revs[i - 1].get(k) for k in ("revid", "timestamp")} if i > 0 else None
                    rec["page_created"] = revs[0]["timestamp"]
                else:
                    rec["tag_rev"] = None
            except Exception as e:
                rec["error"] = str(e)[:300]
            append(OUT, rec)
            n += 1
            if n % 25 == 0:
                print(f"tag_dates: {n} pages, last rank {row['rank']}", flush=True)
    print("tag_dates: finished", n, flush=True)


if __name__ == "__main__":
    main()
