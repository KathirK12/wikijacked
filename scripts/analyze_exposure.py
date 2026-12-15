#!/usr/bin/env python3
"""Aggregate the exposure pass. A domain counts as *confirmed usurped* when editors
marked at least MIN_MARKED of its enwiki links usurped and at least MIN_SHARE of all
its enwiki links are marked (so a domain marked once by mistake, e.g. a big news site,
does not count). Unmarked links to confirmed domains are the "still exposed" set.

Usage: analyze_exposure.py [wiki ...]   (default: enwiki plus any other finished wikis)
Writes data/processed/exposure_domains.csv and prints headline numbers."""
import collections
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT  # noqa: E402

MIN_MARKED, MIN_SHARE = 3, 0.5
P = os.path.join(ROOT, "data", "processed")
RAW = os.path.join(ROOT, "data", "raw")


def per_domain(dirpath):
    agg = collections.defaultdict(collections.Counter)
    parts = glob.glob(os.path.join(dirpath, "*.stats.json"))
    for f in parts:
        for d, c in json.load(open(f))["per_domain"].items():
            agg[d].update(c)
    return agg, len(parts)


def main():
    usurped = collections.Counter()
    for row in csv.DictReader(open(os.path.join(P, "domains.csv"))):
        usurped[row["domain"]] = int(row["usurped"])
    dirs = sorted(glob.glob(os.path.join(RAW, "unmarked-*wiki-*")))
    en = [d for d in dirs if "unmarked-enwiki-" in d][0]
    en_agg, n = per_domain(en)
    confirmed = {d for d, c in en_agg.items()
                 if usurped[d] >= MIN_MARKED and c["marked"] / max(c["links"], 1) >= MIN_SHARE}
    print(f"enwiki parts: {n}; domains seen: {len(en_agg)}; confirmed usurped domains: {len(confirmed)}")
    rows = []
    for dpath in dirs:
        wiki = os.path.basename(dpath).split("-")[1]
        agg, n = per_domain(dpath)
        links = sum(agg[d]["links"] for d in confirmed)
        marked = sum(agg[d]["marked"] for d in confirmed)
        un = links - marked
        in_ref = sum(agg[d]["unmarked_in_ref"] for d in confirmed)
        live = sum(agg[d]["unmarked_status_live"] for d in confirmed)
        doms = sum(1 for d in confirmed if agg[d]["unmarked"])
        print(f"{wiki}: parts {n}; links to confirmed domains {links:,}; unmarked {un:,} "
              f"({un / max(links, 1):.1%}); unmarked in refs {in_ref:,}; unmarked with url-status=live {live:,}; "
              f"confirmed domains with >=1 unmarked link {doms:,}")
        for d in confirmed:
            c = agg[d]
            if c["links"]:
                rows.append([wiki, d, c["links"], c["marked"], c["unmarked"], c["unmarked_in_ref"],
                             c["unmarked_with_archive"], c["unmarked_status_live"]])
    with open(os.path.join(P, "exposure_domains.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["wiki", "domain", "links", "marked", "unmarked", "unmarked_in_ref",
                    "unmarked_with_archive", "unmarked_status_live"])
        w.writerows(sorted(rows, key=lambda r: (r[0], -r[4])))
    with open(os.path.join(P, "confirmed_usurped_domains.txt"), "w") as f:
        f.write("\n".join(sorted(confirmed)) + "\n")


if __name__ == "__main__":
    main()
