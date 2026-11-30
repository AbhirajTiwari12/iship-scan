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


DIRECTORY = "https://raw.githubusercontent.com/zshah101/Automated-List-Of-Summer-2027-and-Fall-2026-Tech-Internships/main/data/companies.json"
YC_HIRING = "https://yc-oss.github.io/api/companies/hiring.json"


def _alive(c):
    try:
        FETCHERS[c["ats"]](c)
        return c
    except Exception:
        return None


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
    cands = [{"name": cnt.most_common(1)[0][0], "ats": ats, "token": token} for (ats, token), cnt in names.items()]
    # a public directory of company -> ATS slugs maintained by another open-source scraper
    try:
        for x in json.loads(fetch(DIRECTORY, timeout=120)):
            ats, tok = x.get("ats"), str(x.get("slug") or "")
            if ats == "workday":
                tok = f"{tok}|{x.get('wd')}|{x.get('site')}"
            if ats in FETCHERS and ats not in ("amazon", "eightfold", "feed") and tok and (ats, tok) not in have \
                    and (ats, tok) not in names:
                cands.append({"name": x.get("name") or tok, "ats": ats, "token": tok})
    except Exception as e:
        print("directory skipped", e)
    cands = [c for c in cands if (c["ats"], c["token"].lower()) not in {(a, t.lower()) for a, t in have}]
    print(f"validating {len(cands)} candidate boards")
    from concurrent.futures import ThreadPoolExecutor
    added = 0
    with ThreadPoolExecutor(12) as ex:
        for c in ex.map(_alive, cands):
            if c and (c["ats"], c["token"]) not in have:
                comp.append(c)
                have.add((c["ats"], c["token"]))
                added += 1
    # tiered companies + YC startups that are hiring, still without any board -> slug probing
    known = {norm(c["name"]) for c in comp}
    tiers = json.load(open(os.path.join(ROOT, "data", "tiers.json"), encoding="utf-8"))
    todo = [(n, discover.slugs(n)) for t in TIER_ORDER for n in tiers[t] if norm(n) not in known]
    try:
        for y in json.loads(fetch(YC_HIRING, timeout=120)):
            if norm(y.get("name") or "") not in known and "United States" in (y.get("all_locations") or "United States"):
                todo.append((y["name"], sorted(set(discover.slugs(y["name"]) + [y.get("slug") or ""]) - {""})))
    except Exception as e:
        print("yc skipped", e)
    tasks = [(n, a, s) for n, sl in todo for s in sl for a in ("greenhouse", "ashby", "lever")]
    print(f"probing {len(tasks)} slug guesses for {len(todo)} companies")
    with ThreadPoolExecutor(16) as ex:
        for r in ex.map(discover.probe, tasks):
            if r and (r["ats"], r["token"]) not in have and r["n"] >= 3:
                comp.append({"name": r["name"], "ats": r["ats"], "token": r["token"]})
                have.add((r["ats"], r["token"]))
                added += 1
    comp.sort(key=lambda x: (x["ats"], x["name"].lower()))
    json.dump(comp, open(path, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
    print(f"added {added}; total {len(comp)}")


if __name__ == "__main__":
    main()
