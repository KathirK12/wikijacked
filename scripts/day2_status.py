#!/usr/bin/env python3
"""Print Day 2 progress: how many domains each worker has covered, and headline findings."""
import collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polite import ROOT
P = os.path.join(ROOT, "data", "processed")
def load(n):
    f = os.path.join(P, n)
    return [json.loads(l) for l in open(f)] if os.path.exists(f) else []
rd, wb, td = load("rdap.jsonl"), load("wayback.jsonl"), load("tag_dates.jsonl")
print(f"RDAP: {len(rd)} registrable domains (max rank {max([r['first_rank'] for r in rd], default=0)}); "
      f"ok {sum(1 for r in rd if r.get('http_status')==200)}; "
      f"registered 2015+ {sum(1 for r in rd if (r.get('events') or {}).get('registration','0')[:4] >= '2015')}")
print(f"Wayback: {len(wb)} domains (max rank {max([r['rank'] for r in wb], default=0)}); "
      f"with captures {sum(1 for r in wb if r.get('series'))}; snapshots {sum(len(r.get('snapshots',[])) for r in wb)}; errors {sum(1 for r in wb if r.get('error'))}")
tagged = [r for r in td if r.get("tag_rev")]
users = collections.Counter(r["tag_rev"]["user"] for r in tagged)
print(f"Tag dates: {len(td)} articles (max rank {max([r['rank'] for r in td], default=0)}); found {len(tagged)}; errors {sum(1 for r in td if r.get('error'))}")
print("  tagged by:", users.most_common(6))
print("  tag year:", sorted(collections.Counter(r["tag_rev"]["timestamp"][:4] for r in tagged).items()))
