"""What do confirmed-usurped domains serve inside Common Crawl? For each domain with an HTML 200
capture in the crawl, fetch one WARC record (shortest URL, i.e. closest to the homepage) by range
request and extract title, language, description and spam keyword counts (same signals as wayback.py)."""
import gzip, html, io, json, os, re
from polite import Polite, ROOT, append, done_keys
from wayback import TITLE, LANG, DESC, KEYWORDS
CRAWL = os.environ.get("CRAWL", "CC-MAIN-2026-47")
IN = os.path.join(ROOT, f"data/processed/cc_{CRAWL}.jsonl")
OUT = os.path.join(ROOT, f"data/processed/cc_content_{CRAWL}.jsonl")
http = Polite(min_gap=0.5)
done = done_keys(OUT, "domain")
for line in open(IN):
    r = json.loads(line)
    if r["domain"] in done or not r["samples"]: continue
    s = min(r["samples"], key=lambda x: len(x["url"]))
    off, ln = int(s["offset"]), int(s["length"])
    rec = {"domain": r["domain"], "url": s["url"], "timestamp": s["timestamp"], "cc_languages": s.get("languages")}
    try:
        resp = http.get("https://data.commoncrawl.org/" + s["filename"], headers={"Range": f"bytes={off}-{off+ln-1}"}, ok=(206, 200))
        raw = gzip.GzipFile(fileobj=io.BytesIO(resp.content)).read()
        parts = raw.split(b"\r\n\r\n", 2)  # WARC headers, HTTP headers, body
        body = parts[2][:262144] if len(parts) == 3 else b""
        m = TITLE.search(body); rec["title"] = html.unescape(m.group(1).decode("utf-8", "replace")).strip()[:300] if m else None
        m = LANG.search(body); rec["lang"] = m.group(1).decode().lower() if m else None
        m = DESC.search(body); rec["description"] = html.unescape(m.group(1).decode("utf-8", "replace"))[:300] if m else None
        low = body.lower(); rec["kw"] = {k: len(re.findall(p, low)) for k, p in KEYWORDS.items()}
        rec["bytes"] = len(body)
    except Exception as e:
        rec["error"] = repr(e)[:200]
    append(OUT, rec)
print("cc_warc_sample done", flush=True)
