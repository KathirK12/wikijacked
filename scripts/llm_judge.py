#!/usr/bin/env python3
"""B5 LLM-judge baseline (pluggable).

Builds one prompt per test-split benchmark domain from archived evidence only
(cited URL host, BEFORE and AFTER homepage title/description/language, and dates).
If ANTHROPIC_API_KEY is set, calls the Messages API with temperature 0 and writes
data/processed/llm_judgements.jsonl {domain, p_hijacked, raw}. Otherwise it writes
data/processed/llm_prompts.jsonl so the judgements can be produced elsewhere and
dropped into llm_judgements.jsonl in the same format.

OpenRouter: put OPENROUTER_API_KEY in .env (project root); LLM_MODELS=comma-separated OpenRouter ids;\nLLM_SPEND_CAP_USD (default 20) is enforced from the per-call usage cost; LLM_LIMIT=n for a smoke test.\nUsage: llm_judge.py [MODEL]   (default model id from LLM_MODEL or claude-sonnet-5-5)"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT  # noqa: E402

P = os.path.join(ROOT, "data", "processed")
PROMPT = """A Wikipedia citation pointed to the website {domain}. Below are two archived copies of that site's homepage.

BEFORE ({b_date}, close to when editors cited it):
  title: {b_title}
  language: {b_lang}
  description: {b_desc}

AFTER ({a_date}, most recent archived copy):
  title: {a_title}
  language: {a_lang}
  description: {a_desc}

Has the domain been hijacked, meaning that it now serves content unrelated to the original site (for example gambling, spam, a parked page or an unrelated business run by a new owner)? A site that died, was redesigned or rebranded by the same organisation, or moved to a legitimate successor does not count as hijacked.
Answer with a probability between 0 and 1 on the first line as "p=<number>", then one short sentence of reasoning."""


def fmt(ts):
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if ts else "unknown"


def build(r):
    b, a = r.get("before") or {}, r.get("after") or {}
    return PROMPT.format(domain=r["domain"], b_date=fmt(b.get("ts")), b_title=b.get("title") or "(none)",
                         b_lang=b.get("lang") or "?", b_desc=(b.get("description") or "(none)")[:300],
                         a_date=fmt(a.get("ts")), a_title=a.get("title") or "(none)",
                         a_lang=a.get("lang") or "?", a_desc=(a.get("description") or "(none)")[:300])


def load_env():
    f = os.path.join(ROOT, ".env")
    if os.path.exists(f):
        for line in open(f):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


SPEND_CAP = float(os.environ.get("LLM_SPEND_CAP_USD", "20"))
SPENT_FILE = os.path.join(P, "llm_spend.json")


def _locked(fn):
    import fcntl
    with open(SPENT_FILE + ".lock", "w") as lk:  # several judge processes may run at once
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            return fn()
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def _read():
    return json.load(open(SPENT_FILE))["usd"] if os.path.exists(SPENT_FILE) else 0.0


def spent():
    return _locked(_read)


def add_spend(usd):
    def w():
        v = _read() + usd
        tmp = SPENT_FILE + ".tmp"
        json.dump({"usd": round(v, 6)}, open(tmp, "w")); os.replace(tmp, SPENT_FILE)
    _locked(w)


REASONING_ON = set()


def openrouter(model, prompt, key):
    """One call via OpenRouter (OpenAI-compatible). Reasoning off, temperature 0, usage cost returned."""
    import requests
    body = {"model": model, "max_tokens": 150, "temperature": 0,
            "messages": [{"role": "user", "content": prompt}],
            "reasoning": {"enabled": False}, "usage": {"include": True}}
    if model in REASONING_ON:
        body["reasoning"] = {"effort": "low"}; body["max_tokens"] = 2000
    for i in range(6):
        try:
            r = requests.post("https://openrouter.ai/api/v1/chat/completions", json=body, timeout=60,
                              headers={"Authorization": f"Bearer {key}", "X-Title": "UsurpedCitationsDataset"})
        except requests.exceptions.RequestException:
            time.sleep(5 * 2 ** i)
            continue
        if r.status_code == 200:
            try:
                j = r.json()
            except ValueError:  # truncated or keep-alive padded body: retry
                time.sleep(5 * 2 ** i)
                continue
            text = (j.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            return text, float((j.get("usage") or {}).get("cost") or 0)
        if r.status_code == 400 and "Reasoning is mandatory" in r.text and body["reasoning"].get("enabled") is False:
            # some models cannot turn reasoning off: use the lowest effort and leave room for the answer
            body["reasoning"] = {"effort": "low"}; body["max_tokens"] = 2000
            REASONING_ON.add(model)
            continue
        if r.status_code in (400, 401, 402, 403):
            raise SystemExit(f"OpenRouter {r.status_code}: {r.text[:200]}")
        time.sleep(5 * 2 ** i)
    return "", 0.0


def run_openrouter(models, rows, key, limit=None):
    for model in models:
        tag = re.sub(r"[^a-zA-Z0-9]+", "_", model)
        out = os.path.join(P, f"llm_judgements_{tag}.jsonl")
        done = {json.loads(l)["domain"] for l in open(out)} if os.path.exists(out) else set()
        n = 0
        for r in rows:
            if r["domain"] in done:
                continue
            if spent() >= SPEND_CAP:
                raise SystemExit(f"spend cap ${SPEND_CAP} reached")
            text, usd = openrouter(model, build(r), key)
            add_spend(usd)
            m = re.search(r"p\s*=\s*([01](?:\.\d+)?)", text)
            with open(out, "a") as f:
                f.write(json.dumps({"domain": r["domain"], "model": model,
                                    "p_hijacked": float(m.group(1)) if m else None,
                                    "reasoning": model in REASONING_ON, "raw": text}, ensure_ascii=False) + "\n")
            n += 1
            if limit and n >= limit:
                break
        print(model, "done", n, f"spent ${spent():.3f}", flush=True)


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("LLM_MODEL", "claude-sonnet-5-5")
    rows = [json.loads(l) for l in open(os.path.join(P, "bench_raw.jsonl"))]
    from bench_deep import load as deep_load  # same splits as the paper's benchmark
    deep_test = {r["domain"] for r in deep_load() if r["split_domain"] == "test" or r["split_time"] == "test"}
    rows = [r for r in rows if not r.get("error") and r.get("series")
            and (os.environ.get("LLM_ALL_ROWS") or r["split_domain"] == "test" or r["split_time"] == "test"
                 or r["domain"] in deep_test)]  # LLM_ALL_ROWS=1 also judges training rows (for stacking experiments)
    load_env()
    if os.environ.get("OPENROUTER_API_KEY"):
        models = [m for m in os.environ.get("LLM_MODELS", model).split(",") if m]
        lim = int(os.environ["LLM_LIMIT"]) if os.environ.get("LLM_LIMIT") else None
        run_openrouter(models, rows, os.environ["OPENROUTER_API_KEY"], lim)
        return
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        with open(os.path.join(P, "llm_prompts.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps({"domain": r["domain"], "prompt": build(r)}, ensure_ascii=False) + "\n")
        print(f"no ANTHROPIC_API_KEY; wrote {len(rows)} prompts to llm_prompts.jsonl")
        return
    import requests
    out = os.path.join(P, "llm_judgements.jsonl")
    done = {json.loads(l)["domain"] for l in open(out)} if os.path.exists(out) else set()
    for r in rows:
        if r["domain"] in done:
            continue
        body = {"model": model, "max_tokens": 120, "temperature": 0,
                "messages": [{"role": "user", "content": build(r)}]}
        for i in range(6):
            resp = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=120,
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
            if resp.status_code == 200:
                break
            time.sleep(5 * 2 ** i)
        text = "".join(c.get("text", "") for c in resp.json().get("content", []))
        m = re.search(r"p\s*=\s*([01](?:\.\d+)?)", text)
        with open(out, "a") as f:
            f.write(json.dumps({"domain": r["domain"], "model": model,
                                "p_hijacked": float(m.group(1)) if m else None, "raw": text}) + "\n")
    print("done")


if __name__ == "__main__":
    main()
