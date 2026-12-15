# Wikijacked: hijacked domains in Wikipedia references

When a domain cited on Wikipedia expires and someone else re-registers it, the citation
keeps pointing to it, now serving gambling, spam or a parked page. Wikipedia editors and
bots mark these citations with `url-status=usurped` (or `unfit`, or `{{Usurped}}`).
Wikijacked collects every such label in English Wikipedia and adds the context needed
to study and detect hijacked citations.

Snapshot: English Wikipedia dump of **1 Dec 2026**.

| | |
|---|---|
| Labelled citations | 345,602 (usurped 232,710; `{{Usurped}}` 90,471; unfit 22,421) |
| Articles | 219,499 |
| Labelled domains (confirmed usurped) | 50,431 (10,826) |
| Unmarked links to confirmed domains | 15,677 on enwiki; 349,030 on 15 other Wikipedias |
| `usurped` label precision (stratified audit, by citation) | 0.92 [0.87, 0.97] |

## Files
See `croissant.json` for every file with its SHA-256, and `DATASHEET.md` for how the data
was made and its known limits. Main files:

- `citations.jsonl.gz`: one record per labelled citation (URL, original URL, domain, template parameters, article, revision, section, raw wikitext).
- `domains.jsonl.gz`: one record per labelled domain, with counts, dates, report and campaign batch.
- `label_dates.jsonl.gz`, `rdap.jsonl.gz`, `wayback_cdx.jsonl.gz`, `wayback_snapshots.jsonl.gz`: label provenance and domain history.
- `exposure_enwiki.csv`, `exposure_crosswiki.jsonl`, `editor_candidates_enwiki.csv`: links that are still unmarked, and the fix each needs.
- `commoncrawl_*.jsonl.gz`: presence of the domains in Common Crawl CC-MAIN-2026-47.
- `benchmark/`: hijack-detection benchmark (features, domain and temporal splits, baseline results).
- `audit/`: stratified label audit (196 domains) and the second annotator's subset.
- `measurements/`: the numbers reported in the paper.

## Quick start
```python
import gzip, json, collections
cites = [json.loads(l) for l in gzip.open("citations.jsonl.gz", "rt")]
print(len(cites), collections.Counter(c["domain"] for c in cites).most_common(5))
```
Benchmark: train on rows with `split_domain == "train"`, report on `"test"` (and the same for `split_time`). Positives are `y == 1`. Use the features, or fetch your own evidence from the archived snapshots. Never fetch the live hijacked sites.

## Rebuild
`scripts/rebuild_monthly.sh` rebuilds everything from a new Wikimedia dump (`DUMP=YYYYMMDD PREV=YYYYMMDD`). The steps are resumable and rate-limited. One month moved 1,228 labels in and 975 out, so we plan monthly releases.

## Safety and ethics
Only public data. We never fetched the live hijacked sites, only archived copies and index metadata. Archived titles of hijacked sites can contain gambling or adult terms. Usernames appear only as they do in public revision metadata (mostly bots).

## Licence
Data CC BY-SA 4.0 (it contains Wikipedia excerpts); code MIT. See `LICENSE`.
