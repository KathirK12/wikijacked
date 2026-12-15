"""Shared polite HTTP helper: one session per service, a minimum gap between
requests, exponential backoff on 429/5xx/network errors, and resumable JSONL output."""
import json
import os
import random
import time

import requests

UA = "UsurpedCitationsDataset/0.1 (academic research dataset build; low-rate)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Polite:
    def __init__(self, min_gap=1.0, max_tries=7, timeout=60):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.min_gap = min_gap
        self.max_tries = max_tries
        self.timeout = timeout
        self.last = 0.0

    def _wait(self):
        gap = time.time() - self.last
        if gap < self.min_gap:
            time.sleep(self.min_gap - gap)
        self.last = time.time()

    def get(self, url, params=None, ok=(200,), stream=False, accept_404=True, headers=None):
        """Return a Response, or None for 404/410 when accept_404. Raises after max_tries."""
        delay = 10
        for i in range(self.max_tries):
            self._wait()
            try:
                r = self.s.get(url, params=params, timeout=self.timeout, stream=stream, allow_redirects=True, headers=headers)
                if r.status_code in ok:
                    return r
                if accept_404 and r.status_code in (400, 403, 404, 410, 422, 501) and r.status_code not in ok:
                    return r
                if r.status_code in (429, 500, 502, 503, 504):
                    ra = r.headers.get("Retry-After")
                    wait = int(ra) if ra and ra.isdigit() else delay
                    if wait > 900:  # a day-long ban: give up on this URL instead of sleeping
                        raise RuntimeError(f"Retry-After {wait}s on {url}")
                    print(f"  {r.status_code} on {url[:90]}; sleeping {wait}s", flush=True)
                    time.sleep(wait + random.random() * 3)
                    delay = min(delay * 2, 900)
                    continue
                return r
            except requests.RequestException as e:
                print(f"  network error {type(e).__name__} on {url[:90]}; sleeping {delay}s", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 900)
        raise RuntimeError(f"gave up on {url}")


def done_keys(path, key="domain"):
    keys = set()
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                keys.add(json.loads(line)[key])
            except Exception:
                pass
    return keys


def append(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def domain_list(limit=None):
    import csv
    rows = list(csv.DictReader(open(os.path.join(ROOT, "data", "processed", "domains.csv"))))
    rows = [r for r in rows if r["domain"] and r["domain"] != "None"]
    return rows[:limit] if limit else rows


_RDAP = None


def rdap_url(reg):
    """Registry RDAP URL for a registrable domain via the IANA bootstrap file (rdap.org rate-limits
    bulk clients for a day). Returns None if the TLD has no RDAP service."""
    global _RDAP
    if _RDAP is None:
        d = json.load(open(os.path.join(ROOT, "data", "raw", "iana_rdap_dns.json")))
        _RDAP = {t: s[0] for tlds, s in d["services"] for t in tlds}
    labels = reg.lower().split(".")
    for i in range(len(labels)):
        base = _RDAP.get(".".join(labels[i:]))
        if base:
            return base.rstrip("/") + "/domain/" + reg
    return None
