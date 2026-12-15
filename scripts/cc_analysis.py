"""Common Crawl CC-MAIN-2026-47 exposure + what the confirmed-usurped domains serve there.
Output: data/processed/cc_summary.json"""
import json, re, collections, pathlib
P = pathlib.Path(__file__).resolve().parent.parent / "data/processed"
GAMB = re.compile(r"slot|togel|casino|kasino|judi|gacor|bet|poker|baccarat|bacara|toto|sbobet|gambl|lottery|jackpot|카지노|토토|슬롯|바카라|博彩|彩票|赛车|娱乐|カジノ|bandar|qq|maxwin|สล็อต|บาคาร่า|แทง", re.I)
ADULT = re.compile(r"porn|sex|xxx|escort|adult|nude|hentai|camgirl", re.I)
PHARMA = re.compile(r"viagra|cialis|pharma|steroid|cbd|kratom|loan|payday|crypto", re.I)
PARK = re.compile(r"for sale|domain|parked|buy this|expired|hugedomains|dan\.com|sedo|afternic|coming soon|under construction|index of", re.I)
def cls(r):
    t = (r.get("title") or "") + " " + (r.get("description") or ""); kw = r.get("kw") or {}
    if kw.get("gambling", 0) >= 3 or GAMB.search(t): return "gambling"
    if kw.get("adult", 0) >= 3 or ADULT.search(t): return "adult"
    if kw.get("pharma_loan", 0) >= 3 or PHARMA.search(t): return "pharma/loan/crypto"
    if kw.get("parking", 0) >= 2 or PARK.search(t): return "parked/for sale"
    if (r.get("bytes") or 0) < 1500 or not t.strip(): return "empty/minimal"
    return "other content"
idx = [json.loads(l) for l in open(P / "cc_CC-MAIN-2026-47.jsonl")]
con = [json.loads(l) for l in open(P / "cc_content_CC-MAIN-2026-47.jsonl")]
s = collections.Counter(); pages = collections.Counter(); langs = collections.Counter()
for r in idx:
    s["domains"] += 1
    if r["n"]: s["with_captures"] += 1
    if r["status"].get("200"): s["with_200"] += 1; pages["200"] += r["status"]["200"]
    pages["all"] += r["n"]; s["truncated"] += r.get("truncated", False)
    for k, v in r["lang"].items(): langs[k] += v
c = collections.Counter(cls(r) for r in con)
lang_content = collections.Counter((r.get("cc_languages") or "?").split(",")[0] for r in con)
ex = {k: [r["domain"] + " | " + (r.get("title") or "")[:70] for r in con if cls(r) == k][:6] for k in c}
out = {"crawl": "CC-MAIN-2026-47", "coverage": dict(s), "captures": dict(pages), "top_langs_captures": langs.most_common(12),
       "n_homepages_parsed": len(con), "content_class": dict(c.most_common()),
       "content_class_share": {k: round(v / len(con), 3) for k, v in c.most_common()},
       "homepage_lang": lang_content.most_common(12), "examples": ex}
json.dump(out, open(P / "cc_summary.json", "w"), indent=1, ensure_ascii=False); print(json.dumps(out, indent=1, ensure_ascii=False)[:4000])
