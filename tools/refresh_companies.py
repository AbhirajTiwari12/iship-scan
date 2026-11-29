"""Grow data/companies.json: mine new ATS boards from public listing datasets, then
auto-discover boards for tiered companies that still have none. Existing entries are kept."""
import json, os, sys, tempfile, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from scan.http import fetch
from scan.sources import FETCHERS
from scan.tiers import norm, TIER_ORDER
from mine_tokens import extract
import discover

DATASETS = [
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/vanshb03/Summer2027-Internships/dev/.github/scripts/listings.json",
]


def main():
    path = os.path.join(ROOT, "data", "companies.json")
    comp = json.load(open(path, encoding="utf-8"))
    have = {(c["ats"], c["token"]) for c in comp}
    names = collections.defaultdict(collections.Counter)
    for url in DATASETS:
        try:
            rows = json.loads(fetch(url, timeout=120))
        except Exception as e:
            print("skip", url, e)
            continue
        for x in rows:
            r = extract(x.get("url", ""))
            if r and r[1] and r[0] in FETCHERS and r not in have:
                names[r][(x.get("company_name") or "").strip()] += 1
    added = 0
    for (ats, token), cnt in names.items():
        c = {"name": cnt.most_common(1)[0][0], "ats": ats, "token": token}
        try:
            FETCHERS[ats](c)  # only keep boards that actually respond
        except Exception:
            continue
        comp.append(c)
        have.add((ats, token))
        added += 1
    # tiered companies still without any board -> slug probing
    known = {norm(c["name"]) for c in comp}
    tiers = json.load(open(os.path.join(ROOT, "data", "tiers.json"), encoding="utf-8"))
    todo = [n for t in TIER_ORDER for n in tiers[t] if norm(n) not in known]
    from concurrent.futures import ThreadPoolExecutor
    tasks = [(n, a, s) for n in todo for s in discover.slugs(n) for a in ("greenhouse", "ashby", "lever")]
    with ThreadPoolExecutor(16) as ex:
        for r in ex.map(discover.probe, tasks):
            if r and (r["ats"], r["token"]) not in have and r["n"] >= 5:
                comp.append({"name": r["name"], "ats": r["ats"], "token": r["token"]})
                have.add((r["ats"], r["token"]))
                added += 1
    comp.sort(key=lambda x: (x["ats"], x["name"].lower()))
    json.dump(comp, open(path, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
    print(f"added {added}; total {len(comp)}")


if __name__ == "__main__":
    main()
