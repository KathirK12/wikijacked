"""Nov->Dec 2026 maintenance delta: which labelled citations appeared, disappeared, or persisted."""
import json, sys, collections
from polite import ROOT
import pathlib; P = pathlib.Path(ROOT) / "data/processed"
def load(path):
    keys, dom, pages = {}, collections.Counter(), set()
    for line in open(path):
        r = json.loads(line)
        k = (r["page_id"], r["original_url"], r["label_source"], r["url_status"])
        keys[k] = r["domain"]; pages.add(r["page_id"])
    return keys, pages
PREV = sys.argv[1] if len(sys.argv) > 1 else "20261101"  # usage: dump_delta.py PREV_DUMP
nov, novp = load(P / f"enwiki-{PREV}/usurped_citations.jsonl")
dec, decp = load(P / "usurped_citations.jsonl")
new = set(dec) - set(nov); gone = set(nov) - set(dec)
newdom = collections.Counter(dec[k] for k in new); gonedom = collections.Counter(nov[k] for k in gone)
novd, decd = set(nov.values()), set(dec.values())
# of gone keys: page still has some label for same url with other status? page deleted?
gone_page_missing = sum(1 for k in gone if k[0] not in decp)
gone_url_still = {(k[0], k[1]) for k in gone} & {(k[0], k[1]) for k in dec}
out = {
 "nov_citations": len(nov), "dec_citations": len(dec),
 "added": len(new), "removed": len(gone), "persisted": len(set(nov) & set(dec)),
 "removed_page_absent_in_dec": gone_page_missing,
 "removed_but_same_url_relabelled": len(gone_url_still),
 "nov_domains": len(novd), "dec_domains": len(decd),
 "new_domains": len(decd - novd), "dropped_domains": len(novd - decd),
 "added_by_status": collections.Counter(f"{k[2]}/{k[3]}" for k in new).most_common(),
 "top_added_domains": newdom.most_common(20), "top_removed_domains": gonedom.most_common(20),
 "new_domain_list_sample": sorted(decd - novd)[:50],
}
json.dump(out, open(P / ("delta_nov_dec.json" if PREV == "20261101" else f"delta_{PREV}.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "new_domain_list_sample"}, indent=1))
