# Datasheet: Wikijacked, hijacked domains in Wikipedia references (draft, 14 Dec 2026)

Follows Gebru et al., "Datasheets for Datasets". Second-annotator agreement is reported in the paper.

## Motivation
- **Purpose.** Labels for *hijacked* (usurped) web citations, i.e. content takeovers: references whose domain lapsed and was re-registered by an unrelated party, so the link still resolves (HTTP 200) but serves content the citing editor never saw. Link-rot datasets and dead-link checkers do not cover this case.
- **Creators / funding.** Kathir Vel Karunamurthy, William Pence and Shaurya Singh (equal contribution), Hamilton Southeastern High School. No external funding.

## Composition
- **Instances.**
  1. `usurped_citations.jsonl`: one row per labelled citation in English Wikipedia (dump of 1 Dec 2026). There are 345,602 rows: 232,710 `url-status=usurped`, 90,471 `{{Usurped}}` and 22,421 `url-status=unfit`. They sit on 219,499 articles and 50,431 domains.
  2. `domains.jsonl`: one row per labelled domain. It holds citation counts, access and archive date ranges, the WP:URLREQ report, `campaign` (on a WP:JUDI list), `confirmed`, `label_tier` with `audit_precision_strict` / `audit_precision_lenient` (audited precision and Wilson CI for that tier), and `rdap_reregistered_after_access` / `rdap_transfer_after_access` (ownership-change evidence; 61% of confirmed domains with an RDAP record show one). RDAP records, Wayback CDX series, archived homepage snapshots and first-label revisions are in separate files keyed by domain.
  3. `unmarked_links/`: links to the 10,826 *confirmed* usurped domains (at least 3 usurped labels and at least 50% of links marked) that carry no mark. There are 15,677 on enwiki (12,275 of which still send readers to the live site; the rest are archived with url-status=dead) and 349,030 on 15 other Wikipedias. These are lower bounds: adding the 360 campaign-listed domains that fail the 50% rule adds 7,778 enwiki links.
  4. `benchmark/`: 4,130 domains with features, splits, results and a categorised error list (see below).
  5. `audit/`: the 196-domain stratified label audit. Annotator 1 is an LLM-based assistant working from the archived evidence under the written guideline; annotator 2, an author, labelled a 50-domain, adult-free subset without seeing annotator 1's labels.
- **Fields per citation.** label_source, url_status, template, url, original_url (unwrapped from nested archive links), domain, all template parameters, page_id, page_title, rev_id, rev_timestamp, section, char_offset, template_index, raw wikitext.
- **Labels.** Labels come from Wikipedia editors and bots, not from us. 84% of dated label revisions (20,012 domains) cite WP:JUDI bot batches, a campaign against online-gambling takeovers. Candidates were found by gambling-keyword scans and redirect chains, then checked by eye. The label set therefore leans toward gambling takeovers.
- **Label noise.** A stratified audit of 196 domains finds that, on decidable domains, `usurped` labels point to hijacked or parked domains for 92% of labelled citations (95% CI 87-97%; 81% [71-92%] weighted by domains, lowest for domains with 1-2 labels). 26 of 150 sampled usurped domains (17%) could not be judged from the archive; counting them all as wrong gives a lower bound of 73% by citation. The audit judges content, not ownership, so labels mark content takeovers; use the RDAP flags for ownership evidence. `unfit` is mostly page-level: only 27% [14-46%] of audited unfit domains are hijacked. The second annotator's 50-domain sample excludes domains with any adult or pharmacy signal, for annotator safety; those domains stay in the data and are classified automatically. Known failure modes:
  - single-citation editor mislabels (e.g. a live government site);
  - `usurped` used to suppress links to an unreliable but live host (ibb.co);
  - transient takeovers later restored by the original owner (printingmuseum.org).
- **Missing data.** Citations the bot deleted because no archive existed (at least 4,371) are absent. So are labels on non-article namespaces. Wayback and RDAP coverage is partial (fields are null when unavailable).
- **Confidential or offensive content.** Archived snapshot *metadata* (titles, descriptions) of hijacked sites can contain gambling or adult terms. We store no page bodies and no live-site fetches. Editor usernames appear only as they do in public revision metadata (mostly bots).

## Collection process
- Wikimedia XML dumps (enwiki 1 Nov and 1 Dec 2026; 15 other wikis 1 Dec 2026), streamed and parsed with mwparserfromhell.
- Wikipedia revision API and `index.php?action=raw` for first-label revisions. All requests use a descriptive User-Agent at 1 request per 1-3 s.
- Wayback CDX and `id_` raw captures of homepages (first 256 KB parsed for title, language, description and keyword counts). RDAP via the IANA bootstrap registry servers (early lookups for some ccTLDs via rdap.org; the benchmark normalises fields across both routes).
- Common Crawl CC-MAIN-2026-47 through its cluster index plus range requests; one WARC record per domain is parsed the same way as Wayback captures.
- We never fetch the live hijacked sites.

## Preprocessing
- `www.` is stripped. Archive wrappers (web.archive.org, archive.today, webcitation, ...) are unwrapped up to 4 levels to recover the original URL.
- The "confirmed" domain rule removes large legitimate hosts that carry a few stray labels (e.g. nytimes.com).

## Uses
- Tools that flag hijacked citations for editors (`enwiki_unmarked_candidates.csv`, with the fix each one needs).
- Source filtering for retrieval-augmented generation and for LLM pre-training corpora: 6,147 of the 10,826 confirmed-usurped domains appear in Common Crawl CC-MAIN-2026-47 and 3,796 (35%) still serve HTTP 200 pages (418k pages); 41% of parsed homepages serve gambling.
- Web-archiving priorities, residual-trust and drop-catching research, and benchmarking content-change detectors.
- **Not for** judging the original publishers, and not as a blocklist without review: labels are domain-level and can be stale.

## Benchmark
- Task: given a domain cited on Wikipedia (citation access date, archived homepage near that date, later archived state, RDAP, CDX history up to a cutoff), decide whether it has been taken over.
- Positives: 2,055 confirmed usurped domains (1,803 on campaign lists, 252 not).
- Negatives: 2,075 domains never labelled usurped or unfit:
  - 889 dead;
  - 442 live and unchanged;
  - 744 `url-status=deviated` (content changed, not judged hijacked).
- Negatives on the campaign lists are dropped. A manual check of 60 random negatives found 2 probable unlabelled hijacks (3%, 95% CI 1-11%).
- Splits:
  - held out by registrable domain (random, 30% test);
  - temporal (positives first labelled on or after 1 Jul 2025 are test).
- Leak controls: RDAP fields are normalised across lookup routes, and URL-change requests that were moves or shutdowns are excluded.
- Best model (STACK): F1 0.87 on the domain split and 0.82 on the temporal split. Recall is 0.97 on gambling takeovers and 0.75 on others. The test sets are about half positive, so precision will be lower at real-world hijack rates.

## Distribution and licence
- CC BY-SA 4.0 (Wikipedia text and metadata are CC BY-SA). Code under MIT.
- Released on Zenodo (DOI 10.5281/zenodo.25224297) and GitHub (see README), with Croissant metadata. Derived RDAP, Wayback and Common Crawl fields are metadata released under the same licence.

## Maintenance
- `scripts/rebuild_monthly.sh` rebuilds everything from a new dump. We plan monthly versions with a change log through at least 2027, all under one Zenodo concept DOI. If updates stop, the script still rebuilds any month from public dumps.
- Wrong labels can be reported as GitHub issues and fixed on Wikipedia; corrections reach the next release.
- Before release, the enwiki worklist is shared with WP:URLREQ maintainers.
- Monthly churn is large: from 1 Nov to 1 Dec 2026, 1,228 labels were added and 975 removed, and 399 domains were newly labelled.
- Planned monthly releases follow the Wikimedia dump cycle. Corrections go through GitHub issues.
