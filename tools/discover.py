"""Auto-discover Greenhouse / Ashby / Lever boards for tiered companies that the mined list missed.

Usage: python3 tools/discover.py existing_candidates.json > discovered.json
Probes slug guesses (e.g. "Scale AI" -> scaleai, scale-ai) against each ATS's public API.
"""
import json, re, sys, os
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scan.http import fetch_json
from scan.tiers import norm, TIER_ORDER


def slugs(name):
    n = norm(name).replace("+", "")
    words = n.split()
    if not words:
        return []
    s = {"".join(words), "-".join(words)}
    return [x for x in s if len(x) >= 2]


def probe(args):
    name, ats, slug = args
    try:
        if ats == "greenhouse":
            d = fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", timeout=12, retries=0)
            jobs = d.get("jobs") or []
            if jobs and norm(jobs[0].get("company_name") or name)[:5] == norm(name)[:5]:
                return {"ats": ats, "token": slug, "name": name, "n": len(jobs)}
        elif ats == "ashby":
            d = fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=12, retries=0)
            if d.get("jobs"):
                return {"ats": ats, "token": slug, "name": name, "n": len(d["jobs"])}
        elif ats == "lever":
            d = fetch_json(f"https://api.lever.co/v0/postings/{slug}?mode=json&limit=3", timeout=12, retries=0)
            if isinstance(d, list) and d:
                return {"ats": ats, "token": slug, "name": name, "n": len(d)}
    except Exception:
        return None
    return None


def main():
    have = {norm(x["name"]) for x in json.load(open(sys.argv[1]))}
    tiers = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "tiers.json"), encoding="utf-8"))
    names = [n for t in TIER_ORDER for n in tiers[t] if norm(n) not in have]
    tasks = [(n, a, s) for n in names for s in slugs(n) for a in ("greenhouse", "ashby", "lever")]
    print(f"probing {len(tasks)} slug guesses for {len(names)} names", file=sys.stderr)
    with ThreadPoolExecutor(24) as ex:
        found = [r for r in ex.map(probe, tasks) if r]
    json.dump(found, sys.stdout, indent=0)
    print(f"found {len(found)}", file=sys.stderr)


if __name__ == "__main__":
    main()
