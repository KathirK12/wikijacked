#!/usr/bin/env python3
"""RDAP lookup per registrable domain, in domain_table order (most-cited first).
Resumable. Writes data/processed/rdap.jsonl.
Usage: rdap.py [LIMIT]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT, Polite, append, done_keys, rdap_url  # noqa: E402

OUT = os.path.join(ROOT, "data", "processed", "rdap.jsonl")


def vcard_name(ent):
    for item in (ent.get("vcardArray") or [None, []])[1]:
        if item and item[0] == "fn":
            return item[3]
    return None


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    http = Polite(min_gap=1.5)
    done = done_keys(OUT, "registrable")
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "domain_table.jsonl"))]
    if limit:
        rows = rows[:limit]
    n = 0
    for row in rows:
        reg = row["registrable"]
        if not reg or reg in done:
            continue
        done.add(reg)
        rec = {"registrable": reg, "first_rank": row["rank"]}
        try:
            r = http.get(rdap_url(reg)) if rdap_url(reg) else None
            rec["http_status"] = r.status_code if r is not None else "no_rdap_service"
            if r is not None and r.status_code == 200:
                d = r.json()
                rec["events"] = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", [])}
                rec["status"] = d.get("status")
                rec["registrar"] = next((vcard_name(e) for e in d.get("entities", []) if "registrar" in (e.get("roles") or [])), None)
                rec["nameservers"] = sorted((ns.get("ldhName") or "").lower() for ns in d.get("nameservers", []))
                rec["rdap_server"] = r.url.split("/domain/")[0]
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(OUT, rec)
        n += 1
        if n % 100 == 0:
            print(f"rdap: {n} new lookups, last rank {row['rank']}", flush=True)
    print("rdap: finished", n, flush=True)


if __name__ == "__main__":
    main()
