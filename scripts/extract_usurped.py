#!/usr/bin/env python3
"""Stream a MediaWiki pages-articles XML dump on stdin and write one JSON line per
citation whose url-status is usurped or unfit, plus every {{Usurped}} template.

Usage: bzcat part.xml.bz2 | python extract_usurped.py OUT.jsonl STATS.json
Only namespace-0 pages are kept. Pages without the words "usurped"/"unfit" are
skipped before parsing, so the parser only runs on candidate pages.
"""
import json
import re
import sys
import time
import xml.etree.ElementTree as ET

import mwparserfromhell

STATUS_VALUES = {"usurped", "unfit"}
PREFILTER = re.compile(r"usurped|unfit", re.I)
HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.M)
BRACKET_URL = re.compile(r"\[\s*((?:https?:)?//[^\s\]]+)\s*([^\]]*)\]")
BARE_URL = re.compile(r"(?:https?:)?//[^\s\]|}<]+")

KEEP_PARAMS = [
    "url", "title", "website", "work", "publisher", "newspaper", "journal",
    "magazine", "date", "access-date", "accessdate", "archive-url", "archiveurl",
    "archive-date", "archivedate", "url-status", "dead-url", "deadurl", "language",
    "author", "last", "first",
]


def strip_ns(tag):
    return tag.rsplit("}", 1)[-1]


def section_at(headings, pos):
    sec = None
    for start, title in headings:
        if start > pos:
            break
        sec = title
    return sec


def param(tpl, name):
    if tpl.has(name):
        return str(tpl.get(name).value).strip()
    return None


def domain_of(url):
    if not url:
        return None
    m = re.match(r"^(?:[a-z][a-z0-9+.-]*:)?//([^/?#:\s]+)", url.strip(), re.I)
    if not m:
        return None
    host = m.group(1).lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


ARCHIVE_WRAP = re.compile(r"^(?:https?:)?//(?:web\.archive\.org|wayback\.archive\.org|archive\.(?:today|is|ph|org|li|vn|fo|md))/(?:web/)?(?:[0-9a-z_*]+/)?((?:https?:)?//.+|[^/]+\..+)$", re.I)


def original_url(url):
    """If url is an archive wrapper, return the archived original; else url."""
    if not url:
        return url
    url = url.strip()
    for _ in range(4):  # archives can wrap archives (archive.today -> web.archive.org -> site)
        m = ARCHIVE_WRAP.match(url)
        if not m:
            break
        inner = m.group(1)
        url = inner if "//" in inner[:8] else "http://" + inner
    return url


def extract(page, text):
    headings = [(m.start(), m.group(2)) for m in HEADING.finditer(text)]
    code = mwparserfromhell.parse(text)
    out = []
    cursor = 0
    for idx, tpl in enumerate(code.filter_templates(recursive=True)):
        name = str(tpl.name).strip()
        lname = name.lower().replace("_", " ")
        raw = str(tpl)
        pos = text.find(raw, cursor)
        if pos < 0:
            pos = text.find(raw)
        else:
            cursor = pos
        rec = None
        status = param(tpl, "url-status")
        if status is not None and status.lower() in STATUS_VALUES:
            params = {k: param(tpl, k) for k in KEEP_PARAMS if tpl.has(k)}
            rec = {
                "label_source": "url-status",
                "url_status": status.lower(),
                "template": name,
                "url": params.get("url"),
                "params": params,
            }
        elif lname in ("usurped", "usurped url"):
            inner = param(tpl, "1") or ""
            m = BRACKET_URL.search(inner) or BARE_URL.search(inner)
            url = m.group(1) if m and m.re is BRACKET_URL else (m.group(0) if m else None)
            rec = {
                "label_source": "usurped-template",
                "url_status": "usurped",
                "template": name,
                "url": url,
                "params": {k: str(p.value).strip() for k, p in ((str(p.name).strip(), p) for p in tpl.params)},
            }
        if rec is None:
            continue
        rec.update({
            "page_id": page["id"],
            "page_title": page["title"],
            "rev_id": page["rev_id"],
            "rev_timestamp": page["rev_ts"],
            "original_url": original_url(rec["url"]),
            "domain": domain_of(original_url(rec["url"])),
            "section": section_at(headings, pos) if pos >= 0 else None,
            "char_offset": pos,
            "template_index": idx,
            "raw": raw if len(raw) < 4000 else raw[:4000],
        })
        out.append(rec)
    return out


def main():
    out_path, stats_path = sys.argv[1], sys.argv[2]
    stats = {"pages_ns0": 0, "candidate_pages": 0, "pages_with_hits": 0,
             "records": 0, "parse_errors": 0, "started": time.time()}
    with open(out_path, "w", encoding="utf-8") as out:
        page = {}
        for event, elem in ET.iterparse(sys.stdin.buffer, events=("end",)):
            tag = strip_ns(elem.tag)
            if tag == "title":
                page = {"title": elem.text}
            elif tag == "ns":
                page["ns"] = elem.text
            elif tag == "id" and "id" not in page:
                page["id"] = int(elem.text)
            elif tag == "id" and "rev_id" not in page and "id" in page:
                page["rev_id"] = int(elem.text)
            elif tag == "timestamp":
                page["rev_ts"] = elem.text
            elif tag == "text":
                page["text"] = elem.text or ""
            elif tag == "page":
                if page.get("ns") == "0":
                    stats["pages_ns0"] += 1
                    text = page.get("text", "")
                    if PREFILTER.search(text):
                        stats["candidate_pages"] += 1
                        try:
                            recs = extract(page, text)
                        except Exception as e:  # keep going on odd wikitext
                            stats["parse_errors"] += 1
                            sys.stderr.write(f"parse error {page.get('title')}: {e}\n")
                            recs = []
                        if recs:
                            stats["pages_with_hits"] += 1
                            stats["records"] += len(recs)
                            for r in recs:
                                out.write(json.dumps(r, ensure_ascii=False) + "\n")
                page = {}
                elem.clear()
    stats["seconds"] = round(time.time() - stats.pop("started"), 1)
    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=1)


if __name__ == "__main__":
    main()
