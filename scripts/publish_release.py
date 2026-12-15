#!/usr/bin/env python3
"""Publish a release: GitHub repo for the code, Zenodo record (with DOI) for the data.

Reads GITHUB_TOKEN and ZENODO_TOKEN from .env. Tokens are sent only to api.github.com,
github.com and zenodo.org, and are never written to git config or logs.

Steps (each one is skipped if already done; state kept in data/processed/publish_state.json):
  1. create the GitHub repo (public) and push main
  2. create a Zenodo deposition with a reserved DOI
  3. write the DOI and URL into the paper, README, CITATION.cff and rebuild the release
  4. upload the release (zip + README, DATASHEET, croissant.json) and publish the Zenodo record
  5. commit the DOI/URL change and push again

Usage: publish_release.py [--dry-run]
"""
import base64
import json
import os
import pathlib
import re
import subprocess
import sys
import zipfile

import requests

R = pathlib.Path(__file__).resolve().parent.parent
STATE = R / "data" / "processed" / "publish_state.json"
DUMP = os.environ.get("DUMP", "20261201")
REPO = "wikijacked"
DRY = "--dry-run" in sys.argv
UA = "UsurpedCitationsDataset/0.1 (academic research dataset build; low-rate)"
DESC = ("Wikijacked: every citation in English Wikipedia that editors labelled as pointing to a hijacked "
        "(usurped) domain, with label provenance, RDAP and Wayback context, unmarked exposure on 16 Wikipedias, "
        "Common Crawl exposure, a stratified label audit and a hijack-detection benchmark.")


def env():
    out = {}
    for line in (R / ".env").read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(s):
    STATE.write_text(json.dumps(s, indent=1))


def git(*a, token=None):
    pre = []
    if token:
        b = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        pre = ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {b}"]
    return subprocess.run(["git", *pre, *a], cwd=R, check=True, capture_output=True, text=True).stdout


def main():
    e = env(); s = state()
    gh, zt = e.get("GITHUB_TOKEN"), e.get("ZENODO_TOKEN")
    assert gh and zt, "need GITHUB_TOKEN and ZENODO_TOKEN in .env"
    H = {"Authorization": f"token {gh}", "Accept": "application/vnd.github+json", "User-Agent": UA}
    Z = {"Authorization": f"Bearer {zt}", "User-Agent": UA}

    # 1. GitHub repo
    if "repo_url" not in s:
        me = requests.get("https://api.github.com/user", headers=H, timeout=30).json()["login"]
        r = requests.get(f"https://api.github.com/repos/{me}/{REPO}", headers=H, timeout=30)
        if r.status_code == 404 and not DRY:
            r = requests.post("https://api.github.com/user/repos", headers=H, timeout=30, json={
                "name": REPO, "description": "Hijacked domains in Wikipedia references: dataset code, benchmark and paper (WWW 2027 Resource track)",
                "private": False, "has_wiki": False, "has_projects": False})
            r.raise_for_status()
        s["owner"] = me; s["repo_url"] = f"https://github.com/{me}/{REPO}"
        print("repo:", s["repo_url"]);
        if DRY: return print("dry run: stop before writing anything")
        save(s)
    if not s.get("pushed1"):
        git("push", f"https://github.com/{s['owner']}/{REPO}.git", "main:main", token=gh)
        s["pushed1"] = True; save(s); print("pushed code")

    # 2. Zenodo deposition with reserved DOI
    if "zenodo_id" not in s:
        meta = {"metadata": {
            "title": "Wikijacked: Hijacked Domains in Wikipedia References (" + DUMP + ")",
            "upload_type": "dataset", "description": DESC, "version": DUMP,
            "creators": [{"name": n, "affiliation": "Hamilton Southeastern High School"} for n in
                         ("Karunamurthy, Kathir Vel", "Pence, William", "Singh, Shaurya")],
            "license": "cc-by-sa-4.0", "access_right": "open",
            "keywords": ["Wikipedia", "link rot", "domain hijacking", "web archives", "benchmark"],
            "related_identifiers": [{"identifier": s["repo_url"], "relation": "isSupplementedBy", "resource_type": "software"}],
            "prereserve_doi": True}}
        r = requests.post("https://zenodo.org/api/deposit/depositions", headers=Z, json=meta, timeout=60)
        r.raise_for_status(); d = r.json()
        s["zenodo_id"] = d["id"]; s["bucket"] = d["links"]["bucket"]
        s["doi"] = d["metadata"]["prereserve_doi"]["doi"]; save(s); print("reserved DOI", s["doi"])

    # 3. write DOI/URL into the paper and docs, rebuild release
    if not s.get("docs_updated"):
        doi, url = s["doi"], s["repo_url"]
        t = (R / "paper" / "main.tex").read_text()
        t = t.replace("Zenodo (DOI \\todo{})", f"Zenodo (\\href{{https://doi.org/{doi}}}{{doi:{doi}}})")
        t = t.replace("GitHub (\\todo{URL})", f"GitHub (\\url{{{url}}})")
        (R / "paper" / "main.tex").write_text(t)
        for f in ("README.md", "release/README.md", "release/DATASHEET.md"):
            p = R / f; x = p.read_text().replace("DOI TODO", "DOI " + doi).replace("(DOI TODO)", f"(DOI {doi})")
            p.write_text(x)
        c = (R / "CITATION.cff").read_text()
        if "doi:" not in c:
            c += f"doi: {doi}\nrepository-code: {url}\n"
        (R / "CITATION.cff").write_text(c)
        subprocess.run([sys.executable, "scripts/build_release.py"], cwd=R, check=True,
                       env={**os.environ, "WIKIJACKED_URL": url, "WIKIJACKED_DOI": doi})
        s["docs_updated"] = True; save(s)

    # 4. upload and publish
    if not s.get("published"):
        rel = R / "release" / f"wikijacked-{DUMP}"
        z = R / "release" / f"wikijacked-{DUMP}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
            for p in sorted(rel.rglob("*")):
                if p.is_file(): zf.write(p, f"wikijacked-{DUMP}/" + str(p.relative_to(rel)))
        for p in (z, rel / "README.md", rel / "DATASHEET.md", rel / "croissant.json"):
            with open(p, "rb") as fh:
                requests.put(f"{s['bucket']}/{p.name}", data=fh, headers=Z, timeout=1800).raise_for_status()
            print("uploaded", p.name)
        r = requests.post(f"https://zenodo.org/api/deposit/depositions/{s['zenodo_id']}/actions/publish", headers=Z, timeout=120)
        r.raise_for_status(); s["published"] = True; s["record"] = r.json()["links"].get("record_html"); save(s)
        print("published", s["record"])

    # 5. commit and push the DOI/URL change
    if not s.get("pushed2"):
        git("add", "-A")
        if git("status", "--porcelain"):
            git("commit", "-m", f"Add DOI {s['doi']} and repository link")
        git("push", f"https://github.com/{s['owner']}/{REPO}.git", "main:main", token=gh)
        s["pushed2"] = True; save(s); print("pushed DOI commit")
    print(json.dumps({k: s[k] for k in ("repo_url", "doi", "record") if k in s}))


if __name__ == "__main__":
    main()
