"""intern-scan: poll thousands of company career boards directly, diff against what we've
seen, and append brand-new US technical internships to alerts.csv (+ digests + web page).

  python3 -m scan.main            normal run
  python3 -m scan.main --prune    also drop dead boards from data/companies.json
  python3 -m scan.main --only greenhouse,ashby   restrict to some ATS types
  python3 -m scan.main --force-digest
"""
import argparse, csv, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import classify as C
from .http import HttpError
from .sources import FETCHERS, fetch_detail
from .tiers import tier_of, group_of, norm, GROUP_NAME, TIER_SCORE
from . import render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo("America/New_York")
P = lambda *a: os.path.join(ROOT, *a)

ALERT_COLS = ["role_title", "company", "posted_at", "link", "detected_at", "priority", "group", "tier",
              "category", "location", "dc_area", "eligibility", "level", "score", "source", "id"]
# 10 digests a day (Eastern time)
DIGEST_SLOTS = ["07:00", "08:30", "10:00", "11:30", "13:00", "14:30", "16:00", "17:30", "19:30", "22:00"]

SPECIALS = [
    {"name": "Amazon", "ats": "amazon", "token": "amazon"},
    {"name": "Microsoft", "ats": "microsoft", "token": "microsoft"},
    {"name": "Apple", "ats": "apple", "token": "apple"},
    {"name": "Google", "ats": "google", "token": "google"},
    {"name": "Netflix", "ats": "eightfold", "token": "explore.jobs.netflix.net|netflix.com"},
    {"name": "(community dataset)", "ats": "aggregator", "token": "simplify-repo"},
    {"name": "(community dataset)", "ats": "aggregator", "token": "vansh-repo"},
]
# max simultaneous requests per backend so we stay polite and un-throttled
LIMITS = {"greenhouse": 12, "ashby": 10, "lever": 6, "lever_eu": 2, "smartrecruiters": 6, "workable": 3,
          "rippling": 4, "oracle": 8, "workday": 7, "workdaysite": 3}
_sems = {}
_sem_lock = threading.Lock()


def _sem(c):
    k = c["ats"]
    if k == "workday":
        k = "workday:" + c["token"].split("|")[1]  # one limiter per Workday data center
    with _sem_lock:
        if k not in _sems:
            _sems[k] = threading.Semaphore(LIMITS.get(c["ats"], 4))
        return _sems[k]


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(tmp, path)


def fmt_et(ts, precision="exact"):
    d = datetime.fromtimestamp(ts, ET)
    return d.strftime("%Y-%m-%d") if precision == "day" else d.strftime("%Y-%m-%d %H:%M ET")


def run_board(c):
    with _sem(c):
        t0 = time.time()
        try:
            return c, FETCHERS[c["ats"]](c), None, time.time() - t0
        except HttpError as e:
            return c, [], e.code, time.time() - t0
        except Exception as e:
            return c, [], f"{type(e).__name__}: {str(e)[:80]}", time.time() - t0


def title_sig(company, title):
    t = re.sub(r"[^a-z0-9]+", " ", title.lower())
    t = re.sub(r"\b(20\d\d|summer|fall|spring|winter|intern|internship|co op|coop|the|and|of|for|in|us|usa|united states|remote)\b", " ", t)
    return norm(company) + "|" + " ".join(sorted(set(t.split())))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prune", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--force-digest", action="store_true")
    ap.add_argument("--hot", action="store_true", help="only tiered companies + the big custom sites (fast pass)")
    ap.add_argument("--workers", type=int, default=64)
    a = ap.parse_args()

    now = time.time()
    companies = load_json(P("data", "companies.json"), []) + SPECIALS
    if a.only:
        keep = set(a.only.split(","))
        companies = [c for c in companies if c["ats"] in keep]
    if a.hot:
        companies = [c for c in companies if c["ats"] in ("amazon", "microsoft", "apple", "google", "eightfold", "aggregator") or tier_of(c["name"])]
    seen = load_json(P("state", "seen.json"), {})
    meta = load_json(P("state", "meta.json"), {})
    boards = meta.setdefault("boards", {})      # board key -> first successful scan ts
    fails = meta.setdefault("fails", {})        # board key -> consecutive failures
    sigs = meta.setdefault("sigs", {})          # company|title signature -> ts alerted
    first_ever = not boards
    # boards that keep failing (private/blocked) are only retried once a day
    hour = int(now // 3600)
    companies = [c for c in companies
                 if fails.get(f"{c['ats']}:{c['token']}", 0) < 6 or (sum(map(ord, c["token"])) + hour) % 24 == 0]

    # ------------------------------------------------------------ fetch all
    candidates, stats = [], {"boards": len(companies), "ok": 0, "failed": 0, "jobs": 0, "interns": 0}
    errors, dead = {}, []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(run_board, c) for c in companies]
        for f in as_completed(futs):
            c, jobs, err, dt = f.result()
            bk = f"{c['ats']}:{c['token']}"
            if err is not None:
                stats["failed"] += 1
                fails[bk] = fails.get(bk, 0) + 1
                errors[str(err)] = errors.get(str(err), 0) + 1
                if err in (404, 400, 410, 422):
                    dead.append(bk)
                continue
            stats["ok"] += 1
            fails.pop(bk, None)
            baseline = bk not in boards
            boards.setdefault(bk, int(now))
            stats["jobs"] += len(jobs)
            for j in jobs:
                if not j["title"] or not j["url"]:
                    continue
                if not C.is_intern(j["title"], j.get("hint")):
                    continue
                stats["interns"] += 1
                k = j["key"]
                if k in seen:
                    continue
                seen[k] = int(now)
                cat = C.categorize(j["title"])
                if cat is None or not C.is_us(j["location"]):
                    continue
                if C.soft_intern(j["title"]) and cat in ("General", "Other Eng"):
                    continue
                age = now - j["posted_at"] if j["posted_at"] else None
                slack = 12 * 3600 if j["posted_precision"] in ("day", "approx") else 0
                if baseline:
                    # first time we see this board: only surface what the ATS itself says is <24h old
                    if age is None or age > 24 * 3600 + slack:
                        continue
                elif age is not None and age > 4 * 86400 + slack:
                    continue  # old req that merely changed id / got re-listed
                j["category"], j["ats"] = cat, c["ats"]
                candidates.append(j)

    # ---------------------------------------- de-dupe + merge multi-location
    merged = {}
    for j in sorted(candidates, key=lambda j: j["ats"] == "aggregator"):
        sg = title_sig(j["company"], j["title"])
        if j["ats"] == "aggregator" and (sg in merged or now - sigs.get(sg, 0) < 21 * 86400):
            continue  # we already caught it straight from the company
        if sg in merged:
            m = merged[sg]
            if j["location"] and j["location"] not in m["location"]:
                m["location"] = (m["location"] + " | " + j["location"]).strip(" |")
            continue
        j["sig"] = sg
        merged[sg] = j
    new_jobs = list(merged.values())

    # ------------------------------------- enrich: description -> eligibility
    def enrich(j):
        desc, exact = fetch_detail(j)
        j["elig"], j["elig_note"] = C.eligibility(desc)
        if exact and j["posted_precision"] in ("approx", ""):
            j["posted_exact_day"] = exact
        return j
    with ThreadPoolExecutor(16) as ex:
        new_jobs = list(ex.map(enrich, new_jobs))

    rows, excluded = [], []
    for j in new_jobs:
        if j.get("posted_exact_day") and now - j["posted_exact_day"] > 6 * 86400:
            continue  # Workday said "Posted Today" for a re-opened month-old req
        tier = tier_of(j["company"])
        grp = group_of(tier)
        lvl = C.level(j["title"])
        dc = C.dc_area(j["location"])
        score = TIER_SCORE[tier] + {"Hardware/Chips": 10, "Embedded/Firmware": 10, "SWE": 10, "AI/ML": 10, "EE/ECE": 8,
                                    "Quant": 5, "General": 3, "Other Eng": 0}[j["category"]]
        score += {"DC": 12, "VA/MD": 6, "": 0}[dc] - (15 if lvl in ("PhD", "MBA") else 0) - (2 if j["elig"] == "UNVERIFIED" else 0)
        priority = "IMMEDIATE" if grp in (0, 1) and lvl not in ("PhD", "MBA") else "DIGEST"
        if j["posted_at"] and j["posted_precision"] == "exact":
            posted = fmt_et(j["posted_at"])
        elif j["posted_at"] and j["posted_precision"] == "day":
            posted = fmt_et(j["posted_at"], "day")
        else:
            posted = fmt_et(now) + " (first seen)"
        row = {"role_title": j["title"], "company": j["company"], "posted_at": posted, "link": j["url"],
               "detected_at": fmt_et(now), "priority": priority, "group": grp, "tier": tier or "-",
               "category": j["category"], "location": j["location"][:160], "dc_area": dc,
               "eligibility": j["elig"] + (f" ({j['elig_note']})" if j["elig_note"] and j["elig"] != "OK" else ""),
               "level": lvl, "score": score, "source": j["ats"], "id": j["key"], "_ts": int(now)}
        sigs[j["sig"]] = int(now)
        (excluded if j["elig"] == "CITIZEN_ONLY" else rows).append(row)
    rows.sort(key=lambda r: -r["score"])

    # ------------------------------------------------------------- persist
    def append_csv(path, rws):
        new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=ALERT_COLS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerows(rws)
    if rows or not os.path.exists(P("alerts.csv")):
        append_csv(P("alerts.csv"), rows)
    if excluded or not os.path.exists(P("excluded_citizenship.csv")):
        append_csv(P("excluded_citizenship.csv"), excluded)

    recent = load_json(P("state", "recent.json"), [])
    recent = [r for r in recent if now - r["_ts"] < 4 * 86400] + rows
    save_json(P("state", "recent.json"), recent, indent=0)

    # ------------------------------------------------------------- digests
    now_et = datetime.fromtimestamp(now, ET)
    slot_ts = None
    for day in (now_et.date(), now_et.date() - timedelta(days=1)):
        for s in reversed(DIGEST_SLOTS):
            hh, mm = map(int, s.split(":"))
            t = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).timestamp()
            if t <= now:
                slot_ts = t
                break
        if slot_ts:
            break
    last_digest = meta.get("last_digest", 0)
    digest_made = None
    if a.force_digest or (slot_ts and last_digest < slot_ts):
        since = max(last_digest, now - 24 * 3600)
        fresh = [r for r in recent if r["_ts"] > since]
        still = [r for r in recent if now - 12 * 3600 < r["_ts"] <= since]
        digest_made = render.write_digest(ROOT, now, fresh, still, fmt_et)
        meta["last_digest"] = int(now)

    # --------------------------------------------------- notifications + page
    os.makedirs(P("out"), exist_ok=True)
    with open(P("out", "changed"), "w") as f:  # tells the workflow whether this pass is worth a commit
        f.write("1" if (rows or excluded or digest_made) else "0")
    for fn in ("notify_immediate.md", "notify_digest.md"):
        if os.path.exists(P("out", fn)):
            os.remove(P("out", fn))
    imm = [r for r in rows if r["priority"] == "IMMEDIATE"]
    if imm and not first_ever:
        top = sorted(imm, key=lambda r: -r["score"])[0]
        with open(P("out", "notify_immediate.md"), "w", encoding="utf-8") as f:
            f.write(f"🚨 {top['company']} — {top['role_title']}"[:120] + (f" (+{len(imm) - 1} more)" if len(imm) > 1 else "") + "\n")
            f.write(render.immediate_md(imm))
    if digest_made and not first_ever:
        nfresh = sum(1 for r in recent if r["_ts"] > max(last_digest, now - 24 * 3600))
        if nfresh:
            with open(P("out", "notify_digest.md"), "w", encoding="utf-8") as f:
                f.write(f"📋 Digest {fmt_et(now)} — {nfresh} new internship postings\n")
                f.write(open(P("digests", "latest.md"), encoding="utf-8").read())

    cut = now - 150 * 86400
    seen = {k: v for k, v in seen.items() if v > cut}
    meta["sigs"] = {k: v for k, v in sigs.items() if v > now - 30 * 86400}
    stats.update({"new_alerts": len(rows), "immediate": len(imm), "excluded_citizen_only": len(excluded),
                  "errors": errors, "ran_at": fmt_et(now), "duration_s": round(time.time() - now, 1),
                  "tracked_intern_postings": len(seen)})
    meta["last_run"] = stats
    save_json(P("state", "seen.json"), dict(sorted(seen.items())), indent=0)
    save_json(P("state", "meta.json"), meta, indent=0, sort_keys=True)
    render.write_site(ROOT, now, recent, stats, fmt_et)

    if a.prune and dead:
        comp = load_json(P("data", "companies.json"), [])
        ds = set(dead)
        comp2 = [c for c in comp if f"{c['ats']}:{c['token']}" not in ds]
        save_json(P("data", "companies.json"), comp2, indent=0)
        for k in ds:
            fails.pop(k, None)
        save_json(P("state", "meta.json"), meta, indent=0, sort_keys=True)
        print(f"pruned {len(comp) - len(comp2)} dead boards")
    print(json.dumps(stats, indent=1))
    for r in rows[:40]:
        print(f"  [{r['priority'][:3]}] G{r['group']} {r['tier']:>2} {r['company'][:28]:28s} {r['role_title'][:60]:60s} {r['posted_at']}")


if __name__ == "__main__":
    main()
