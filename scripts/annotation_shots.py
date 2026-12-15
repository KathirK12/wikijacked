"""Static before/after screenshots of ARCHIVED homepages (Wayback, never the live site) for the
second annotator's 50 adult-screened domains. Safety:
 - AFTER captures are rendered with images disabled (layout and text only), so no picture
   from a hijacked page is ever shown.
 - BEFORE captures keep images only if the capture predates the first annotator's takeover year;
   otherwise images are disabled too.
 - Every rendered page's text (DOM) is checked against the adult/pharma pattern; a flagged
   capture is not saved for display. Results logged to annotation/shots/manifest.json."""
import json, re, subprocess, time, pathlib, csv, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ADULT = re.compile(r"porn|sex|xxx|escort|adult|nude|naked|hentai|cam ?girl|milf|erotic|dating|hookup|onlyfans|bokep|jav\b|18\+|viagra|cialis|pharma|pill|steroid|成人|色情|av女優|야동|성인", re.I)  # same as make_annotation_page.py
R = pathlib.Path(__file__).resolve().parent.parent; P = R / "data/processed"; A = R / "annotation"; S = A / "shots"
S.mkdir(exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE = "/private/tmp/claude-503/chrome_profile"
sel = json.load(open(A / "kappa_domains.json"))
snaps = {json.loads(l)["domain"]: json.loads(l) for l in open(P / "label_audit_snapshots.jsonl")}
labels = {r["domain"]: r for r in csv.DictReader(open(P / "label_audit_claude_labels.csv"))}
from polite import Polite
http = Polite(min_gap=3.0, timeout=60)
man_f = S / "manifest.json"; man = json.load(open(man_f)) if man_f.exists() else {}
import tempfile, shutil
def chrome(args, timeout=90):
    prof = tempfile.mkdtemp(prefix="wj_chrome_", dir="/private/tmp/claude-503")
    try: return subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--no-first-run",
                                "--hide-scrollbars", "--mute-audio", "--window-size=1200,900", "--virtual-time-budget=15000"] + args,
                               capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired: return None
    finally: shutil.rmtree(prof, ignore_errors=True)
def pick(sn, which):
    ok = [x for x in sn["snapshots"] if x.get("status") == 200 and x.get("ts")]
    if not ok: return None
    want = sn.get("before_ts") if which == "before" else sn.get("after_ts")
    if want and want != "None":
        return min(ok, key=lambda x: abs(int(x["ts"][:8]) - int(str(want)[:8])))["ts"]
    return ok[0]["ts"] if which == "before" else ok[-1]["ts"]
for i, d in enumerate(sel, 1):
    sn = snaps[d]; cy = labels.get(d, {}).get("change_year") or ""
    for which in ("before", "after"):
        key = f"{i}_{which}"
        if key in man: continue
        ts = pick(sn, which)
        if not ts: man[key] = {"domain": d, "status": "no_capture"}; continue
        images = False  # pictures hidden on every capture: only layout and text are shown
        url = f"https://web.archive.org/web/{ts}if_/http://{d}/"
        flags = [] if images else ["--blink-settings=imagesEnabled=false"]
        try:  # text screen on the raw archived HTML (one polite request; includes hidden text and alt text)
            raw = http.get(f"https://web.archive.org/web/{ts}id_/http://{d}/")
            text = raw.content.decode("utf-8", "replace") if raw is not None and raw.status_code == 200 else ""
        except Exception as ex:
            text = ""
        if not text.strip(): man[key] = {"domain": d, "ts": ts, "status": "render_failed"}; print(key, "no_html", flush=True); continue
        if ADULT.search(text): man[key] = {"domain": d, "ts": ts, "status": "flagged_text"}; continue
        out = S / f"{key}.png"
        for attempt in range(3):
            r = chrome(flags + [f"--screenshot={out}", url])
            if out.exists() and out.stat().st_size > 5000: break
            time.sleep(60 * (attempt + 1))
        man[key] = {"domain": d, "ts": ts, "images": images, "status": "ok" if out.exists() and out.stat().st_size > 5000 else "shot_failed"}
        json.dump(man, open(man_f, "w"), indent=1)
        print(key, d, ts, man[key]["status"], flush=True); time.sleep(20)
json.dump(man, open(man_f, "w"), indent=1)
print("done", sum(v["status"] == "ok" for v in man.values()), "ok of", len(man))
