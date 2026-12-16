#!/usr/bin/env python3
"""Fetch benchmark evidence for every domain in data/processed/bench_sample.jsonl:
RDAP record, Wayback CDX monthly homepage series, and two archived homepage
snapshots: BEFORE = the capture nearest the domain's earliest citation access date
(what the editor saw) and AFTER = the latest capture before the benchmark cutoff.
Reuses rdap.jsonl / wayback_cdx.jsonl when they already cover the domain.
Resumable. Writes data/processed/bench_raw.jsonl.  Usage: bench_fetch.py [CUTOFF=20261201]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys, rdap_url  # noqa: E402
from wayback import cdx_series, snapshot  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
OUT = os.environ.get("BENCH_OUT") or os.path.join(P, "bench_raw.jsonl")
SAMPLE = os.environ.get("BENCH_SAMPLE") or os.path.join(P, "bench_sample.jsonl")


def load(name, key):
    out = {}
    f = os.path.join(P, name)
    if os.path.exists(f):
        for l in open(f):
            r = json.loads(l)
            out[r[key]] = r
    return out


def main():
    cutoff = sys.argv[1] if len(sys.argv) > 1 else "20261201"
    wb = Polite(min_gap=2.0, timeout=90)
    rd_http = Polite(min_gap=1.5)
    rdap = load("rdap.jsonl", "registrable")
    cdx = {k: v for k, v in load("wayback_cdx.jsonl", "domain").items() if v.get("cdx_status") == 200}
    done = done_keys(OUT)
    from rdap import vcard_name
    for l in open(SAMPLE):
        s = json.loads(l)
        dom = s["domain"]
        if dom in done:
            continue
        rec = dict(s)
        try:
            reg = s.get("registrable") or dom
            if reg in rdap:
                rec["rdap"] = rdap[reg]
            else:
                rr = {"registrable": reg}
                try:
                    r = rd_http.get(rdap_url(reg)) if rdap_url(reg) else None
                    rr["http_status"] = r.status_code if r is not None else "no_rdap_service"
                    if r is not None and r.status_code == 200:
                        d = r.json()
                        rr["events"] = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", [])}
                        rr["registrar"] = next((vcard_name(e) for e in d.get("entities", []) if "registrar" in (e.get("roles") or [])), None)
                        rr["status"] = d.get("status") or []
                        rr["nameservers"] = sorted((ns.get("ldhName") or "").lower() for ns in d.get("nameservers", []))
                except Exception as e:
                    rr["error"] = str(e)[:200]
                rec["rdap"] = rr
            series = cdx[dom]["series"] if dom in cdx else cdx_series(wb, dom)[0]
            series = sorted((x for x in series if x[0] < cutoff), key=lambda x: x[0])
            rec["series"] = series
            good = [x for x in series if x[1] == "200" and "html" in x[2]]
            anyc = good or series
            if anyc:
                target = (s.get("access_date_min") or s.get("access_date_max") or "").replace("-", "")
                before = min(anyc, key=lambda x: abs(int(x[0][:8]) - int(target))) if target else anyc[0]
                after = series[-1]
                rec["before"] = snapshot(wb, dom, before[0])
                rec["after"] = snapshot(wb, dom, after[0]) if after[0] != before[0] else rec["before"]
                rec["after"]["cdx_status"] = after[1]
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(OUT, rec)
        print("bench", dom, flush=True)


if __name__ == "__main__":
    main()
