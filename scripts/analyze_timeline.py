#!/usr/bin/env python3
"""Join domain_table, rdap, tag_dates and wayback into domain_timeline.csv and print
time-to-detection statistics.

Takeover date estimate = RDAP registration date, when it falls after the domain's
earliest archive date (i.e. the current registration is not the original one).
Detection date = first revision that marked the sample article's citation.
Lag = detection - takeover (days)."""
import csv
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT  # noqa: E402

P = os.path.join(ROOT, "data", "processed")


def load(name, key):
    out = {}
    f = os.path.join(P, name)
    if os.path.exists(f):
        for l in open(f):
            r = json.loads(l)
            out.setdefault(r[key], r)
    return out


def main():
    rd = load("rdap.jsonl", "registrable")
    td = load("tag_dates.jsonl", "domain")
    wb = load("wayback.jsonl", "domain")
    conf = set(open(os.path.join(P, "confirmed_usurped_domains.txt")).read().split()) \
        if os.path.exists(os.path.join(P, "confirmed_usurped_domains.txt")) else set()
    rows = []
    for l in open(os.path.join(P, "domain_table.jsonl")):
        d = json.loads(l)
        r = rd.get(d["registrable"], {})
        reg = ((r.get("events") or {}).get("registration") or "")[:10] or None
        t = td.get(d["domain"], {})
        tag = ((t.get("tag_rev") or {}).get("timestamp") or "")[:10] or None
        first_arch = d["archive_date_min"]
        rereg = bool(reg and first_arch and reg > first_arch)
        snaps = (wb.get(d["domain"]) or {}).get("snapshots") or []
        last = max(snaps, key=lambda s: s["ts"]) if snaps else {}
        first = min(snaps, key=lambda s: s["ts"]) if snaps else {}
        lag = None
        if rereg and tag:
            from datetime import date
            lag = (date.fromisoformat(tag) - date.fromisoformat(reg)).days
        rows.append({
            "rank": d["rank"], "domain": d["domain"], "confirmed": d["domain"] in conf,
            "n_citations": d["n_citations"], "n_pages": d["n_pages"],
            "access_max": d["access_date_max"], "archive_min": first_arch,
            "rdap_registration": reg, "rdap_last_changed": ((r.get("events") or {}).get("last changed") or "")[:10] or None,
            "registrar": r.get("registrar"), "reregistered": rereg,
            "urlreq_date": (d.get("urlreq_report") or {}).get("date"),
            "tag_date": tag, "tag_user": (t.get("tag_rev") or {}).get("user"),
            "lag_days": lag,
            "first_title": first.get("title"), "first_lang": first.get("lang"),
            "last_title": last.get("title"), "last_lang": last.get("lang"), "last_ts": last.get("ts"),
            "last_kw": json.dumps(last.get("kw")) if last else None,
        })
    with open(os.path.join(P, "domain_timeline.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    have = [r for r in rows if r["rdap_registration"]]
    lags = [r["lag_days"] for r in rows if r["lag_days"] is not None]
    print(f"domains with RDAP: {len(have)}; re-registered after first archive: {sum(r['reregistered'] for r in have)} "
          f"({sum(r['reregistered'] for r in have) / max(len(have), 1):.0%})")
    print(f"domains with tag date: {sum(1 for r in rows if r['tag_date'])}")
    if lags:
        pos = [x for x in lags if x >= 0]
        q = statistics.quantiles(pos, n=4) if len(pos) > 3 else None
        print(f"lag (tag - re-registration), n={len(lags)}, >=0: {len(pos)}; median {statistics.median(pos) if pos else None} days; "
              f"quartiles {q}; mean {statistics.mean(pos) / 365:.1f} years" if pos else "")
    for r in rows[:8]:
        print(r["domain"], r["rdap_registration"], r["reregistered"], r["tag_date"], r["lag_days"], (r["last_title"] or "")[:50])


if __name__ == "__main__":
    main()
