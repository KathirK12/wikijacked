"""Common Crawl exposure via cluster.idx + HTTP range requests on data.commoncrawl.org
(the index server index.commoncrawl.org times out for us). For every confirmed-usurped domain,
count CC-MAIN-2026-47 captures of the domain and its subdomains, statuses, MIME types and
detected languages, and keep a few WARC pointers for later content sampling."""
import bisect, collections, gzip, json, os, sys, zlib
from polite import Polite, ROOT, append, done_keys
CRAWL = os.environ.get("CRAWL", "CC-MAIN-2026-47")
BASE = f"https://data.commoncrawl.org/cc-index/collections/{CRAWL}/indexes/"
IDX = os.path.join(ROOT, f"data/raw/cc/cluster-{CRAWL}.idx")
OUT = os.path.join(ROOT, f"data/processed/cc_{CRAWL}.jsonl")
http = Polite(min_gap=0.5)
keys, meta = [], []
for line in open(IDX, encoding="utf-8", errors="replace"):
    k, rest = line.rstrip("\n").split("\t", 1)
    f, off, ln, _ = rest.split("\t")
    keys.append(k.split(" ")[0]); meta.append((f, int(off), int(ln)))
print("cluster blocks", len(keys), flush=True)
cache = collections.OrderedDict()
def block(i):
    if i in cache: cache.move_to_end(i); return cache[i]
    f, off, ln = meta[i]
    r = http.get(BASE + f, headers={"Range": f"bytes={off}-{off+ln-1}"}, ok=(206, 200))
    lines = zlib.decompress(r.content, 31).decode("utf-8", "replace").splitlines() if r is not None and r.status_code in (200, 206) else []
    cache[i] = lines
    if len(cache) > 64: cache.popitem(last=False)
    return lines
def surt(d): return ",".join(reversed(d.lower().split(".")))
domains = [d.strip() for d in open(os.path.join(ROOT, sys.argv[1] if len(sys.argv) > 1 else "data/processed/confirmed_usurped_domains.txt")) if d.strip()]
domains.sort(key=surt)  # sorted order => neighbouring domains share cached blocks
done = done_keys(OUT, "domain")
for d in domains:
    if d in done: continue
    p = surt(d)
    lo = max(0, bisect.bisect_left(keys, p) - 1); hi = bisect.bisect_left(keys, p + "-")
    rec = {"domain": d, "crawl": CRAWL, "blocks": hi - lo, "n": 0, "status": {}, "mime": {}, "lang": {}, "hosts": {}, "samples": []}
    st, mi, la, ho = (collections.Counter() for _ in range(4))
    for i in range(lo, min(hi, lo + 30)):
        for line in block(i):
            k = line.split(" ", 1)[0]
            if not (k.startswith(p + ")") or k.startswith(p + ",")): continue
            try: j = json.loads(line.split(" ", 2)[2])
            except Exception: continue
            rec["n"] += 1; st[j.get("status")] += 1; mi[j.get("mime-detected") or j.get("mime")] += 1
            for l in (j.get("languages") or "").split(","):
                if l: la[l] += 1
            ho[k.split(")", 1)[0]] += 1
            if j.get("status") == "200" and "html" in (j.get("mime-detected") or "") and len(rec["samples"]) < 5:
                rec["samples"].append({k2: j.get(k2) for k2 in ("url", "timestamp", "filename", "offset", "length", "languages")} | {"timestamp": line.split(" ")[1]})
    rec.update(status=dict(st), mime=dict(mi.most_common(5)), lang=dict(la.most_common(5)), hosts=dict(ho.most_common(5)), truncated=hi - lo > 30)
    append(OUT, rec)
print("cc_cluster done", flush=True)
