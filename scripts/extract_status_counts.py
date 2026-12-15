#!/usr/bin/env python3
"""Third dump pass: per-domain counts of every CS1/2 url-status value (live, dead,
usurped, unfit, deviated, none) across all citations. Used for (a) the base rate of
usurped among all cited domains and (b) a negative set of dead-but-not-hijacked
domains for the benchmark. Regex only (no full parse) so it keeps up with bzcat.

Usage: bzcat part.xml.bz2 | extract_status_counts.py OUT.json"""
import collections
import json
import re
import sys
import xml.etree.ElementTree as ET

CITE = re.compile(r"\{\{\s*(?:cite|citation)[^{}]*?(?:\{\{[^{}]*\}\}[^{}]*?)*\}\}", re.I | re.S)
URLP = re.compile(r"\|\s*url\s*=\s*((?:https?:)?//[^\s|}]+)", re.I)
STATUS = re.compile(r"\|\s*url-?status\s*=\s*([a-z-]+)", re.I)
ACCESS = re.compile(r"\|\s*access-?date\s*=\s*[^|}]*?((?:19|20)\d\d)", re.I)
HOST = re.compile(r"^(?:https?:)?//(?:[^@/]*@)?([^/?#:]+)", re.I)


def host(u):
    m = HOST.match(u)
    if not m:
        return None
    h = m.group(1).lower().rstrip(".")
    return h[4:] if h.startswith("www.") else h


def main():
    per = collections.defaultdict(collections.Counter)
    acc_min = {}
    totals = collections.Counter()
    page = {}
    for _, elem in ET.iterparse(sys.stdin.buffer, events=("end",)):
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "ns":
            page["ns"] = elem.text
        elif tag == "text":
            page["text"] = elem.text or ""
        elif tag == "page":
            if page.get("ns") == "0":
                totals["pages"] += 1
                for m in CITE.finditer(page.get("text", "")):
                    t = m.group(0)
                    u = URLP.search(t)
                    if not u:
                        continue
                    h = host(u.group(1))
                    if not h:
                        continue
                    st = STATUS.search(t)
                    st = st.group(1).lower() if st else "none"
                    per[h][st] += 1
                    a = ACCESS.search(t)
                    if a and (h not in acc_min or a.group(1) < acc_min[h]):
                        acc_min[h] = a.group(1)
                    totals["citations"] += 1
                    totals["status_" + st] += 1
            page = {}
            elem.clear()
    json.dump({"totals": totals, "per_domain": per, "access_year_min": acc_min}, open(sys.argv[1], "w"))


if __name__ == "__main__":
    main()
