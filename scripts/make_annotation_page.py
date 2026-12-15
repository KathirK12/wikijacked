"""Build annotation/label_50_domains.html for the second annotator.

Annotator safety: the second annotator must never see adult content. Any audit domain with
an adult (or pharma) signal in ANY stored source is excluded from this page automatically:
keyword counts and titles/descriptions in the audit snapshots, lag and benchmark fetches,
Common Crawl homepages, the first annotator's labels, and the domain name itself.
Those domains stay in the dataset, the audit and all counts; they are classified automatically.
The page shows archived text only (titles and descriptions by year) and has no links at all."""
import csv, json, html, re, random, collections, pathlib
R = pathlib.Path(__file__).resolve().parent.parent; P = R / "data/processed"; A = R / "annotation"
ADULT = re.compile(r"porn|sex|xxx|escort|adult|nude|naked|hentai|cam ?girl|milf|erotic|dating|hookup|onlyfans|bokep|jav\b|18\+|viagra|cialis|pharma|pill|steroid|成人|色情|av女優|야동|성인", re.I)
def texts(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("title", "description") and isinstance(v, str): yield v
            else: yield from texts(v)
    elif isinstance(o, list):
        for v in o: yield from texts(v)
def kw_flag(o):
    if isinstance(o, dict):
        kw = o.get("kw")
        if isinstance(kw, dict) and (kw.get("adult", 0) > 0 or kw.get("pharma_loan", 0) > 0): return True
        return any(kw_flag(v) for v in o.values())
    if isinstance(o, list): return any(kw_flag(v) for v in o)
    return False
flag = collections.defaultdict(list)
def scan(path, key="domain"):
    if not path.exists(): return
    for l in open(path):
        try: r = json.loads(l)
        except Exception: continue
        d = r.get(key)
        if not d: continue
        if kw_flag(r): flag[d].append(path.name + ":kw")
        if any(ADULT.search(t) for t in texts(r)): flag[d].append(path.name + ":text")
for f in ("label_audit_snapshots.jsonl", "lag_changes.jsonl", "bench_raw.jsonl", "cc_content_CC-MAIN-2026-47.jsonl", "wayback.jsonl"):
    scan(P / f)
labels = {r["domain"]: r for r in csv.DictReader(open(P / "label_audit_claude_labels.csv"))}
for d, r in labels.items():
    if r["kind"] in ("adult", "pharma") or ADULT.search(r["note"] or ""): flag[d].append("label_kind")
samp = {json.loads(l)["domain"]: json.loads(l) for l in open(P / "label_audit_sample.jsonl")}
snaps = {json.loads(l)["domain"]: json.loads(l) for l in open(P / "label_audit_snapshots.jsonl")}
for d in samp:
    if ADULT.search(d): flag[d].append("domain_name")
safe = [d for d in samp if d not in flag and d in snaps and snaps[d].get("snapshots")]
# keep the earlier selection where safe, refill per (label, tier) stratum from safe domains
old = json.load(open(A / "kappa_domains.json"))
keep = [d for d in old if d in safe]
need = collections.Counter((samp[d]["label"], samp[d]["tier"]) for d in old if d not in keep)
rng = random.Random(20261213)
pool = [d for d in safe if d not in keep]; rng.shuffle(pool)
add = []
for d in pool:
    k = (samp[d]["label"], samp[d]["tier"])
    if need[k] > 0: add.append(d); need[k] -= 1
for d in pool:  # stratum ran dry: fill from the same label
    if len(keep) + len(add) >= 50: break
    if d not in add and any(v > 0 and lab == samp[d]["label"] for (lab, _), v in need.items()): add.append(d)
sel = keep + add; rng.shuffle(sel); sel = sel[:50]
json.dump(sel, open(A / "kappa_domains.json", "w"), indent=1)
json.dump({"excluded_for_annotator_safety": {d: sorted(set(v)) for d, v in flag.items() if d in samp},
           "replaced": [d for d in old if d not in keep], "added": add}, open(A / "annotator_safety_log.json", "w"), indent=1)
e = html.escape
mf = A / "shots" / "manifest.json"; man = json.load(open(mf)) if mf.exists() else {}
def shot(i, which):
    m = man.get(f"{i}_{which}")
    if not m or m.get("status") != "ok" or not (A / "shots" / f"{i}_{which}.png").exists():
        return f"<div class=noshot>{which}: no screenshot</div>"
    note = "" if m.get("images") else " (pictures hidden)"
    return f'<figure><img src="shots/{i}_{which}.png" loading=lazy width=380><figcaption>{which}, {m["ts"][:4]}-{m["ts"][4:6]}{note}</figcaption></figure>'
rows = []
for i, d in enumerate(sel, 1):
    s = samp[d]; sn = snaps[d]; acc = s.get("access_date_min")
    pages = ", ".join(e(p["title"]) for p in (s.get("sample_pages") or [])[:3])
    yy = (acc or "2010")[:4]
    links = "".join(f'<li><a href="https://web.archive.org/web/{yy}/{e(u)}" target=_blank rel="noopener noreferrer">{e(u[:90])}</a></li>' for u in (s.get("sample_urls") or [])[:2])
    ev = []
    for x in sn["snapshots"]:
        t = " | ".join(v for v in ((x.get("title") or "").strip(), (x.get("description") or "").strip()[:110]) if v) or "(no title)"
        ev.append(f"<tr><td>{x['ts'][:4]}-{x['ts'][4:6]}</td><td>{x.get('status')}</td><td>{e(x.get('lang') or '')}</td><td>{e(t[:180])}</td></tr>")
    rows.append(f"""<tr><td>{i}</td><td><b>{e(d)}</b><br><small>cited in: {pages}<br>first access date: {e(acc or 'unknown')}</small>
</td>
<td><div class=shots>{shot(i, "before")}{shot(i, "after")}</div><table class=ev>{''.join(ev)}</table></td>
<td><label><input type=radio name="d{i}" value="H"> Hijacked</label><br><label><input type=radio name="d{i}" value="P"> Parked / for sale</label><br><label><input type=radio name="d{i}" value="N"> Original owner</label><br><label><input type=radio name="d{i}" value="U"> No evidence</label><br>
<input name="n{i}" placeholder="note (optional)" size=16></td></tr>""")
page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Wikijacked: label 50 domains</title>
<style>body{{font:14px system-ui;margin:24px;max-width:1250px}}td{{border-top:1px solid #ddd;padding:6px;vertical-align:top}}.ev td{{border:0;padding:1px 6px;font-size:12px}}small{{color:#555}}.shots{{display:flex;gap:8px}}figure{{margin:0}}figure img{{border:1px solid #ccc}}figcaption{{font-size:12px;color:#555}}.noshot{{width:380px;color:#999;font-size:12px}}button{{font-size:16px;padding:8px 16px}}</style></head><body>
<h2>Label 50 domains: hijacked or not?</h2>
<p>Each domain was cited on Wikipedia. The middle column shows screenshots of the archived homepage before and after (taken from the Wayback Machine, not the live site; pictures are hidden, so you see layout and text only), and below them the page title and description by year. Decide from that text whether the domain now serves content unrelated to the original site. Please label on your own, without looking at Claude's labels.</p>
<p><b>The question:</b> look at the <b>latest</b> capture (the "after" screenshot and the last line of the table). <b>Right now, whose site is it?</b></p>
<ul><li><b>Hijacked</b>: someone else's content is on the domain now. Gambling, spam or SEO articles, a content farm, or an unrelated business or blog.</li>
<li><b>Parked / for sale</b>: the latest capture is a parking page, a "this domain is for sale" page, or a registrar placeholder.</li>
<li><b>Original owner</b>: still the same organisation or person, even if redesigned, rebranded or moved to a legitimate successor. If it was hijacked at some point but the owner has it back now, pick this and write the year in the note.</li>
<li><b>No evidence</b>: the latest capture is blank, an error, a server default page, or there are no captures after the site stopped. Don't guess.</li></ul>
<p><small>There are no links on this page and nothing to open. It takes about 30 seconds per domain. When you're done, click Save.</small></p>
<p id="prog" style="position:sticky;top:0;background:#fffbe6;padding:6px;font-weight:600"></p><table>{''.join(rows)}</table>
<p><button onclick="save()">Save my labels (CSV)</button></p>
<script>
const D={json.dumps(sel)};const KEY="labels50_v3";
function csv(){{let s="domain,label,note\\n";D.forEach((d,i)=>{{const r=document.querySelector(`input[name=d${{i+1}}]:checked`);const n=document.querySelector(`input[name=n${{i+1}}]`).value.replace(/[",\\n]/g," ");s+=`${{d}},${{r?r.value:""}},"${{n}}"\\n`;}});return s;}}
function store(){{const o={{}};document.querySelectorAll("input").forEach(e=>{{if(e.type=="radio"){{if(e.checked)o[e.name]=e.value}}else o[e.name]=e.value}});localStorage.setItem(KEY,JSON.stringify(o));
const done=D.filter((d,i)=>document.querySelector(`input[name=d${{i+1}}]:checked`)).length;document.getElementById("prog").textContent=done+" / 50 labelled (progress is kept if you close the tab)";}}
function restore(){{const o=JSON.parse(localStorage.getItem(KEY)||"{{}}");document.querySelectorAll("input").forEach(e=>{{if(e.type=="radio"){{if(o[e.name]==e.value)e.checked=true}}else if(o[e.name])e.value=o[e.name]}});store();}}
async function save(){{const s=csv();try{{const r=await fetch("/save",{{method:"POST",body:s}});if(r.ok){{alert("Saved. Thank you!");return}}}}catch(e){{}}
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([s],{{type:"text/csv"}}));a.download="will_labels.csv";a.click();alert("Downloaded will_labels.csv. Please move it into the annotation folder.");}}
document.addEventListener("change",store);document.addEventListener("input",store);restore();
</script></body></html>"""
open(A / "label_50_domains.html", "w").write(page)
print("flagged in audit sample:", sum(1 for d in samp if d in flag), "| replaced:", [d for d in old if d not in keep], "| added:", add, "| n:", len(sel))
print("strata:", collections.Counter((samp[d]["label"], samp[d]["tier"]) for d in sel))
