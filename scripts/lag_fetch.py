"""Month-resolution takeover change points by bisection over the monthly Wayback CDX series.
Reference = the 200/HTML capture nearest the citations' earliest access date (else the first one).
A capture 'differs' (takeover) if it carries gambling/adult/pharma signals the reference lacks, or
its page language changed and its title shares < 20% of tokens with the reference title. We bisect between the
reference (same) and the latest capture (different) with ~log2(n) fetches, so the change point is
the first differing month bracketed by a same-looking month. Transient restorations can fool
bisection; we store every fetched snapshot so this can be checked."""
import json, os, re, sys
from polite import ROOT, Polite, append, done_keys
from wayback import cdx_series, snapshot
P = os.path.join(ROOT, "data", "processed")
TOK = re.compile(r"\w+", re.U)
def toks(t): return set(w for w in TOK.findall((t or "").lower()) if len(w) > 2)
def spam(s): kw = s.get("kw") or {}; return (kw.get("gambling", 0) + kw.get("adult", 0) + kw.get("pharma_loan", 0) >= 3, kw.get("parking", 0) >= 2)
def lang(s): return (s.get("lang") or "")[:2] or None
def differs(ref, s):
    """Takeover signal: new gambling/adult/pharma content, or a switch of page language together with
    an unrelated title. Validated on the 68 decidable audit domains (see NOTES.md)."""
    if s.get("error") or s.get("status") != 200: return None
    if spam(s)[0] and not spam(ref)[0]: return True
    a, b = toks(ref.get("title")), toks(s.get("title"))
    if lang(ref) and lang(s) and lang(ref) != lang(s) and (not a or not b or len(a & b) / len(a | b) < 0.2): return True
    return False
def run(sample, out):
    http = Polite(min_gap=2.0, timeout=90); done = done_keys(out)
    for l in open(os.path.join(P, sample)):
        s = json.loads(l); dom = s["domain"]
        if dom in done: continue
        rec = {"domain": dom, "fetched": []}
        try:
            series, st = cdx_series(http, dom)
            good = sorted((x for x in series if x[1] == "200" and "html" in x[2]), key=lambda x: x[0])
            rec["cdx_status"], rec["n_good"] = st, len(good)
            if len(good) < 2: raise ValueError("fewer than 2 good captures")
            acc = (s.get("access_date_min") or s.get("access_date_max") or "").replace("-", "")
            ri = min(range(len(good)), key=lambda i: abs(int(good[i][0][:8]) - int(acc))) if acc else 0
            snaps = {}
            def get(i):
                if i not in snaps: snaps[i] = snapshot(http, dom, good[i][0]); rec["fetched"].append(snaps[i])
                return snaps[i]
            ref = get(ri); rec["ref_ts"] = good[ri][0]
            lo, hi = ri, len(good) - 1
            d = differs(ref, get(hi))
            if not d:
                rec["result"] = "no_change_detected" if d is False else "undecidable_latest"
            else:
                while hi - lo > 1:
                    mid = (lo + hi) // 2; dm = differs(ref, get(mid))
                    if dm is None:  # unreadable capture: try neighbours once, else treat as same
                        alt = mid + 1 if mid + 1 < hi else mid - 1
                        dm = differs(ref, get(alt)) if alt > lo else None
                        if dm is None: dm = False
                    if dm: hi = mid
                    else: lo = mid
                rec.update(result="change", last_same_ts=good[lo][0], first_diff_ts=good[hi][0], first_diff=snaps.get(hi))
        except Exception as e:
            rec["error"] = str(e)[:300]
        append(out, rec); print("lag", dom, rec.get("result"), len(rec["fetched"]), flush=True)
if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
