#!/usr/bin/env python3
"""Second dump pass (Day 3 exposure): find every link in article wikitext whose host
is one of the labelled (usurped/unfit) domains, and record whether that particular
link is marked. Unmarked links to labelled domains are the "still exposed" set.

Usage: bzcat part.xml.bz2 | extract_unmarked.py DOMAINS.txt OUT.jsonl STATS.json
STATS.json holds exact per-domain counts; OUT.jsonl holds unmarked links only, capped
at ROW_CAP per domain per dump part so very common hosts cannot flood the disk."""
import collections
import json
import re
import sys
import time
import xml.etree.ElementTree as ET

URL = re.compile(r"(?:https?:)?//[^\s\[\]|{}<>\"']+", re.I)
HOST = re.compile(r"^(?:https?:)?//(?:[^@/]*@)?([^/?#:]+)", re.I)
STATUS = re.compile(r"url-?status\s*=\s*([a-z-]+)", re.I)
ARCHIVE = re.compile(r"archive-?url\s*=\s*\S", re.I)
USURPED_TPL = re.compile(r"\{\{\s*usurped", re.I)
TPL_NAME = re.compile(r"\{\{\s*([^|}\n]+)")
HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.M)


def host(u):
    m = HOST.match(u)
    if not m:
        return None
    h = m.group(1).lower().rstrip(".")
    return h[4:] if h.startswith("www.") else h


def classify(text, pos):
    start = text.rfind("{{", max(0, pos - 2000), pos)
    close_before = text.rfind("}}", max(0, pos - 2000), pos)
    in_tpl = start >= 0 and start > close_before
    rec = {"template": None, "url_status": None, "has_archive": False}
    if in_tpl:
        end = text.find("}}", pos)
        body = text[start:end if end > 0 else pos + 2000]
        m = TPL_NAME.match(body)
        rec["template"] = m.group(1).strip().lower() if m else None
        m = STATUS.search(body)
        rec["url_status"] = m.group(1).lower() if m else None
        rec["has_archive"] = bool(ARCHIVE.search(body))
    if USURPED_TPL.search(text[max(0, pos - 400):pos]):
        rec["template"] = rec["template"] or "usurped"
        rec["url_status"] = "usurped"
    last_open, last_close = text.rfind("<ref", 0, pos), text.rfind("</ref", 0, pos)
    rec["in_ref"] = last_open > last_close
    rec["marked"] = rec["url_status"] in ("usurped", "unfit")
    return rec


ROW_CAP = 200


def main():
    domains = {l.strip() for l in open(sys.argv[1]) if l.strip()}
    out_path, stats_path = sys.argv[2], sys.argv[3]
    per = collections.defaultdict(collections.Counter)
    st = {"pages_ns0": 0, "pages_with_links": 0, "links": 0, "unmarked": 0, "t0": time.time()}
    with open(out_path, "w", encoding="utf-8") as out:
        page = {}
        for _, elem in ET.iterparse(sys.stdin.buffer, events=("end",)):
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag == "title":
                page = {"title": elem.text}
            elif tag == "ns":
                page["ns"] = elem.text
            elif tag == "id" and "id" not in page:
                page["id"] = int(elem.text)
            elif tag == "text":
                page["text"] = elem.text or ""
            elif tag == "page":
                if page.get("ns") == "0":
                    st["pages_ns0"] += 1
                    text = page.get("text", "")
                    heads = None
                    hit = False
                    for m in URL.finditer(text):
                        h = host(m.group(0))
                        if h not in domains:
                            continue
                        if heads is None:
                            heads = [(x.start(), x.group(2)) for x in HEADING.finditer(text)]
                        sec = None
                        for s, t in heads:
                            if s > m.start():
                                break
                            sec = t
                        c = classify(text, m.start())
                        k = per[h]
                        k["links"] += 1
                        st["links"] += 1
                        if c["marked"]:
                            k["marked"] += 1
                            continue
                        st["unmarked"] += 1
                        k["unmarked"] += 1
                        k["unmarked_in_ref"] += c["in_ref"]
                        k["unmarked_with_archive"] += c["has_archive"]
                        k["unmarked_status_" + str(c["url_status"])] += 1
                        k["unmarked_pages"] += 0
                        if k["rows"] < ROW_CAP:
                            k["rows"] += 1
                            c.update({"page_id": page["id"], "title": page["title"], "domain": h,
                                      "url": m.group(0)[:500], "section": sec, "pos": m.start()})
                            out.write(json.dumps(c, ensure_ascii=False) + "\n")
                        hit = True
                    st["pages_with_links"] += hit
                page = {}
                elem.clear()
    st["seconds"] = round(time.time() - st.pop("t0"), 1)
    st["per_domain"] = per
    json.dump(st, open(stats_path, "w"), indent=1)


if __name__ == "__main__":
    main()
