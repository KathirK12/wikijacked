"""Package the Wikijacked release into release/wikijacked-<dump>/ with checksums and Croissant metadata.
Usage: build_release.py [DUMP]   (default 20261201)"""
import gzip, hashlib, json, shutil, sys, pathlib, csv
R = pathlib.Path(__file__).resolve().parent.parent; P = R / "data/processed"
DUMP = sys.argv[1] if len(sys.argv) > 1 else "20261201"
OUT = R / "release" / f"wikijacked-{DUMP}"
FILES = [  # (source, release path, description)
    ("usurped_citations.jsonl", "citations.jsonl.gz", "Every usurped/unfit-labelled citation in English Wikipedia: URL, original URL, domain, template parameters, page, revision, section, raw wikitext."),
    ("domain_table_release.jsonl", "domains.jsonl.gz", "One row per labelled domain: citation and page counts, access/archive date ranges, URL change request report, campaign flag, and audit-based confidence (label tier with strict/lenient precision and Wilson CI)."),
    ("tag_dates.jsonl", "label_dates.jsonl.gz", "First revision carrying the label on a sample article per domain (timestamp, user, edit summary)."),
    ("rdap.jsonl", "rdap.jsonl.gz", "RDAP registration events, registrar and nameservers per domain."),
    ("wayback_cdx.jsonl", "wayback_cdx.jsonl.gz", "Monthly Wayback Machine CDX series of each domain's homepage."),
    ("wayback.jsonl", "wayback_snapshots.jsonl.gz", "Before/after archived homepage metadata (title, language, description, spam/parking keyword counts)."),
    ("exposure_domains.csv", "exposure_enwiki.csv", "Per confirmed-usurped domain: marked and unmarked link counts on English Wikipedia."),
    ("xwiki_audit.jsonl", "exposure_crosswiki.jsonl", "Unmarked links to confirmed-usurped domains on 15 other Wikipedias."),
    ("judi_domains.csv", "campaign_domains.csv", "Domains listed in WP:Long-term abuse/Judi archives, with archive number."),
    ("judi_batches.json", "campaign_batches.json", "Per-batch statistics of the WP:JUDI bot campaign."),
    ("urlreq_usurped_requests.jsonl", "url_change_requests.jsonl", "WP:URLREQ threads reporting usurped domains, with first/last signature dates."),
    ("cc_CC-MAIN-2026-47.jsonl", "commoncrawl_CC-MAIN-2026-47.jsonl.gz", "Common Crawl index coverage per confirmed-usurped domain."),
    ("cc_content_CC-MAIN-2026-47.jsonl", "commoncrawl_homepages.jsonl.gz", "Metadata of one crawled homepage per domain (title, language, keyword counts)."),
    ("bench_features.csv", "benchmark/features.csv", "Benchmark items with label, kind, domain and temporal split, and baseline features."),
    ("bench_results.json", "benchmark/results.json", "Rule and GBT baseline scores with bootstrap CIs."),
    ("bench_deep.json", "benchmark/results_models.json", "LR/GBT/TXT/SIM/STACK scores: F1 with CIs, AP, AUROC, calibration, operating points, recall by campaign and content, ablations, cross-campaign transfer."),
    ("bench_errors.jsonl", "benchmark/errors.jsonl", "STACK errors on both splits with before/after titles and content class, for error analysis."),
    ("label_audit_claude_labels.csv", "audit/annotator1_labels.csv", "Stratified label audit: 196 domains, label H/P/N/U, takeover year, content kind."),
    ("label_audit_sample.jsonl", "audit/sample.jsonl", "Audit sample with stratum (label, citation tier)."),
    ("label_audit_precision.json", "audit/precision.json", "Precision with Wilson CIs, raw and stratified."),
    ("lag_summary.json", "measurements/lag.json", "Takeover-to-report-to-label lag."),
    ("cc_summary.json", "measurements/commoncrawl.json", "Common Crawl exposure and content classes."),
    ("unmarked_why.json", "measurements/unmarked_why.json", "Why links to confirmed domains stay unmarked."),
    ("delta_nov_dec.json", "measurements/delta_20261101_20261201.json", "Month-on-month label changes."),
]
EXTRA = [(R / "release/enwiki_unmarked_candidates.csv", "editor_candidates_enwiki.csv", "Unmarked links to confirmed-usurped domains with the fix each needs, for editors."),
         (R / "release/DATASHEET.md", "DATASHEET.md", "Datasheet."),
         (R / "annotation/kappa_domains.json", "audit/annotator2_domains.json", "Second annotator's 50-domain subset (adult/pharma-flagged domains excluded for annotator safety)."),
         (R / "annotation/will_labels.csv", "audit/annotator2_labels.csv", "Second annotator's labels.")]
OUT.mkdir(parents=True, exist_ok=True)
dist = []
def put(src, rel, desc):
    if not src.exists(): print("skip (missing)", src.name); return
    dst = OUT / rel; dst.parent.mkdir(parents=True, exist_ok=True)
    if rel.endswith(".gz") and not src.name.endswith(".gz"):
        with open(src, "rb") as a, gzip.open(dst, "wb", compresslevel=6) as b: shutil.copyfileobj(a, b, 1 << 20)
    else: shutil.copyfile(src, dst)
    h = hashlib.sha256(); [h.update(c) for c in iter(lambda f=open(dst, "rb"): f.read(1 << 20), b"")]
    enc = "application/jsonlines" if ".jsonl" in rel else "text/csv" if rel.endswith(".csv") else "application/json" if rel.endswith(".json") else "text/markdown"
    dist.append({"@type": "cr:FileObject", "@id": rel, "name": rel, "description": desc, "contentUrl": rel,
                 "encodingFormat": ("application/gzip" if rel.endswith(".gz") else enc), "sha256": h.hexdigest(),
                 "contentSize": f"{dst.stat().st_size} B"})
    print(f"{rel:48s} {dst.stat().st_size/1e6:8.1f} MB")
for s, r, d in FILES: put(P / s, r, d)
for s, r, d in EXTRA: put(s, r, d)
for name in ("README.md", "LICENSE"):
    if (R / "release" / name).exists(): shutil.copyfile(R / "release" / name, OUT / name)
croissant = {
    "@context": {"@language": "en", "@vocab": "https://schema.org/", "cr": "http://mlcommons.org/croissant/", "sc": "https://schema.org/", "dct": "http://purl.org/dc/terms/"},
    "@type": "sc:Dataset", "conformsTo": "http://mlcommons.org/croissant/1.0",
    "name": "Wikijacked", "version": DUMP,
    "description": "Hijacked (usurped) domains in Wikipedia references: every usurped/unfit-labelled citation in English Wikipedia from the " + DUMP + " dump, with label provenance, RDAP and Wayback context, unmarked exposure on 16 Wikipedias, Common Crawl exposure, a stratified label audit and a hijack-detection benchmark.",
    "license": "https://creativecommons.org/licenses/by-sa/4.0/",
    "url": __import__("os").environ.get("WIKIJACKED_URL", "TODO-github-url"),
    "citeAs": "Karunamurthy, K. V., Pence, W., and Singh, S. 2027. Wikijacked: Measuring Hijacked Domains in Wikipedia References. In Proceedings of the ACM Web Conference 2027 (WWW '27).",
    "creator": [{"@type": "sc:Person", "name": n} for n in ("Kathir Vel Karunamurthy", "William Pence", "Shaurya Singh")],
    "datePublished": "2026-12", "keywords": ["Wikipedia", "link rot", "domain hijacking", "web archives", "benchmark"],
    "isLiveDataset": True, "distribution": dist,
}
json.dump(croissant, open(OUT / "croissant.json", "w"), indent=1)
print("wrote", OUT, len(dist), "files")
