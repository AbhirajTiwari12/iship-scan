"""Fetchers: one function per hiring system. Each returns a list of job dicts:

  key        stable unique id  (ats:board:jobid)
  title, company, url, location
  posted_at  epoch seconds from the ATS itself (None if the ATS doesn't expose it)
  posted_precision  'exact' | 'day' | 'approx'
  desc       plain/HTML description if the list call already has it (else None)
  detail     (kind, arg) tuple used by fetch_detail() to pull the description later
"""
import html, json, re, time
from datetime import datetime, timezone
from urllib.parse import quote
from .http import fetch_json, fetch_text, HttpError


def _iso(s):
    if not s:
        return None
    try:
        s = s.strip().replace("Z", "+00:00")
        s = re.sub(r"\.(\d{6})\d+", r".\1", s)
        d = datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.timestamp()
    except Exception:
        return None


def _datestr(s, fmts=("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d")):
    for f in fmts:
        try:
            return datetime.strptime(s.strip(), f).replace(tzinfo=timezone.utc).timestamp() + 12 * 3600
        except Exception:
            pass
    return None


def job(key, title, company, url, location="", posted_at=None, precision="exact", desc=None, detail=None, hint=None):
    return {"key": key, "title": (title or "").strip(), "company": company, "url": url,
            "location": (location or "").strip(), "posted_at": posted_at,
            "posted_precision": precision if posted_at else "", "desc": desc, "detail": detail,
            "hint": hint}


# ---------------------------------------------------------------- Greenhouse
def greenhouse(c):
    t = c["token"]
    d = fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{t}/jobs")
    out = []
    for j in d.get("jobs", []):
        out.append(job(f"gh:{t}:{j['id']}", j.get("title"), c["name"], j.get("absolute_url"),
                       (j.get("location") or {}).get("name", ""),
                       _iso(j.get("first_published")) or _iso(j.get("updated_at")),
                       detail=("greenhouse", f"{t}/{j['id']}")))
    return out


# --------------------------------------------------------------------- Lever
def lever(c):
    t = c["token"]
    host = "api.eu.lever.co" if c["ats"] == "lever_eu" else "api.lever.co"
    d = fetch_json(f"https://{host}/v0/postings/{t}?mode=json")
    out = []
    for j in d:
        cat = j.get("categories") or {}
        loc = " | ".join(cat.get("allLocations") or [cat.get("location") or ""])
        desc = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""] +
                        [(l.get("text") or "") + " " + (l.get("content") or "") for l in j.get("lists") or []])
        out.append(job(f"lv:{t}:{j['id']}", j.get("text"), c["name"], j.get("hostedUrl"), loc,
                       (j.get("createdAt") or 0) / 1000 or None, desc=desc,
                       hint=cat.get("commitment")))
    return out


# --------------------------------------------------------------------- Ashby
def ashby(c):
    t = c["token"]
    d = fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{quote(t)}", timeout=30)
    out = []
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        out.append(job(f"ab:{t}:{j['id']}", j.get("title"), c["name"], j.get("jobUrl"),
                       " | ".join(x for x in locs if x), _iso(j.get("publishedAt")),
                       desc=j.get("descriptionPlain"), hint=j.get("employmentType")))
    return out


# ------------------------------------------------------------------- Workday
_WD_AGO = re.compile(r"(\d+)\+?\s+Days? Ago", re.I)


def _wd_posted(s, now):
    if not s:
        return None
    if "Today" in s:
        return now
    if "Yesterday" in s:
        return now - 86400
    m = _WD_AGO.search(s)
    return now - int(m.group(1)) * 86400 if m else None


def workday(c, pages=2):
    tenant, wd, site = c["token"].split("|")
    if c["ats"] == "workdaysite":
        host = f"{wd}.myworkdaysite.com"
        pub = f"https://{host}/recruiting/{tenant}/{site}"
    else:
        host = f"{tenant}.{wd}.myworkdayjobs.com"
        pub = f"https://{host}/{site}"
    api = f"https://{host}/wday/cxs/{tenant}/{site}"
    now = time.time()
    out = []
    # No search text => Workday returns newest-first, so 2 pages = the 40 newest reqs.
    for p in range(pages):
        d = fetch_json(api + "/jobs", data={"appliedFacets": {}, "limit": 20, "offset": 20 * p, "searchText": ""})
        posts = d.get("jobPostings") or []
        for j in posts:
            path = j.get("externalPath") or ""
            if not path:
                continue
            rid = (j.get("bulletFields") or [None])[0] or path.rsplit("/", 1)[-1]
            out.append(job(f"wd:{tenant}:{site}:{rid}", j.get("title"), c["name"], pub + path,
                           j.get("locationsText"), _wd_posted(j.get("postedOn"), now), "approx",
                           detail=("workday", api + path)))
        if len(posts) < 20:
            break
    return out


# ----------------------------------------------------------- SmartRecruiters
def smartrecruiters(c):
    t = c["token"]
    out = []
    for q in ("intern", "co-op"):
        d = fetch_json(f"https://api.smartrecruiters.com/v1/companies/{quote(t)}/postings?q={q}&limit=100")
        for j in d.get("content", []):
            l = j.get("location") or {}
            loc = ", ".join(x for x in [l.get("city"), l.get("region"), (l.get("country") or "").upper()] if x)
            if l.get("remote"):
                loc += " (Remote)"
            out.append(job(f"sr:{t}:{j['id']}", j.get("name"), c["name"],
                           f"https://jobs.smartrecruiters.com/{t}/{j['id']}", loc,
                           _iso(j.get("releasedDate")), detail=("smartrecruiters", j.get("ref"))))
    return out


# ------------------------------------------------------------------ Workable
def workable(c):
    t = c["token"]
    d = fetch_json(f"https://apply.workable.com/api/v1/widget/accounts/{quote(t)}?details=true", timeout=30)
    out = []
    for j in d.get("jobs", []):
        loc = ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)
        if j.get("telecommuting"):
            loc += " (Remote)"
        out.append(job(f"wk:{t}:{j.get('shortcode')}", j.get("title"), c["name"], j.get("url"), loc,
                       _datestr(j.get("published_on") or ""), "day", desc=j.get("description"),
                       hint=j.get("employment_type")))
    return out


# ------------------------------------------------------------------ Rippling
def rippling(c):
    t = c["token"]
    d = fetch_json(f"https://api.rippling.com/platform/api/ats/v1/board/{quote(t)}/jobs")
    out = []
    for j in d if isinstance(d, list) else d.get("items", []):
        out.append(job(f"rp:{t}:{j.get('uuid')}", j.get("name"), c["name"], j.get("url"),
                       (j.get("workLocation") or {}).get("label", "")))
    return out


# --------------------------------------------------------------------- iCIMS
_IC_CARD = re.compile(r'href="(https://[^"]+/jobs/(\d+)/[^"]*?/job)[^"]*"[^>]*>\s*(?:<span[^>]*>[^<]*</span>\s*)?<h3[^>]*>\s*([^<]+)', re.S)
_IC_DATE = re.compile(r'title="(\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2} [AP]M)"')
_IC_LOC = re.compile(r'(?:Job )?Locations?\s*</span>\s*(?:</dt>\s*<dd[^>]*>\s*)?<span[^>]*>\s*([^<]+)', re.S)


def icims(c):
    host = c["token"]
    out = []
    for page in (0, 1):
        t = fetch_text(f"https://{host}/jobs/search?ss=1&searchKeyword=intern&in_iframe=1&pr={page}", timeout=25)
        cards = t.split("iCIMS_JobCardItem")[1:]
        for card in cards:
            m = _IC_CARD.search(card)
            if not m:
                continue
            d = _IC_DATE.search(card)
            ts = None
            if d:
                try:  # iCIMS shows local time without a zone; treat as US Eastern-ish, day precision
                    ts = datetime.strptime(d.group(1), "%m/%d/%Y %I:%M %p").replace(tzinfo=timezone.utc).timestamp() + 5 * 3600
                except Exception:
                    ts = None
            loc = _IC_LOC.search(card)
            out.append(job(f"ic:{host.split('.')[0]}:{m.group(2)}", html.unescape(m.group(3)), c["name"], m.group(1),
                           re.sub(r"\s+", " ", html.unescape(loc.group(1))).replace("US-", "US, ") if loc else "",
                           ts, "day", detail=("html", m.group(1) + "?in_iframe=1")))
        if len(cards) < 20:
            break
    return out


# -------------------------------------------------------------------- Breezy
def breezy(c):
    t = c["token"]
    out = []
    for j in fetch_json(f"https://{t}.breezy.hr/json"):
        l = j.get("location") or {}
        loc = ", ".join(x for x in [l.get("city"), (l.get("state") or {}).get("id"), (l.get("country") or {}).get("name")] if x)
        out.append(job(f"bz:{t}:{j.get('id')}", j.get("name"), c["name"], j.get("url"), loc,
                       _iso(j.get("published_date")), hint=(j.get("type") or {}).get("name"), detail=("html", j.get("url"))))
    return out


# -------------------------------------------------------------- Oracle Cloud
def oracle(c):
    host, site = c["token"].split("|")
    out = []
    url = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
           f"&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site},"
           f"keyword=intern,sortBy=POSTING_DATES_DESC,limit=100")
    d = fetch_json(url, timeout=30)
    for item in d.get("items", []):
        for j in item.get("requisitionList") or []:
            locs = [j.get("PrimaryLocation") or ""] + [s.get("Name") or "" for s in j.get("secondaryLocations") or []]
            out.append(job(f"or:{host.split('.')[0]}:{site}:{j['Id']}", j.get("Title"), c["name"],
                           f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}",
                           " | ".join(x for x in locs if x), _datestr(j.get("PostedDate") or ""), "day",
                           desc=" ".join(filter(None, [j.get("ShortDescriptionStr"), j.get("ExternalQualificationsStr"),
                                                        j.get("ExternalResponsibilitiesStr")])) or None,
                           detail=("oracle", f"{host}|{site}|{j['Id']}")))
    return out


# -------------------------------------------------------------------- Amazon
def amazon(c):
    out = []
    for q in ("intern", "co-op"):
        for off in (0, 100):
            d = fetch_json("https://www.amazon.jobs/en/search.json?base_query=" + q +
                           f"&sort=recent&result_limit=100&offset={off}&country=USA", timeout=30)
            jobs = d.get("jobs") or []
            for j in jobs:
                desc = " ".join(filter(None, [j.get("description"), j.get("basic_qualifications"),
                                              j.get("preferred_qualifications")]))
                out.append(job(f"amzn:{j.get('id_icims') or j.get('id')}", j.get("title"), "Amazon",
                               "https://www.amazon.jobs" + (j.get("job_path") or ""),
                               j.get("normalized_location") or j.get("location"),
                               _datestr(j.get("posted_date") or ""), "day", desc=desc))
            if len(jobs) < 100:
                break
    return out


# ------------------------------------------------- Microsoft (Eightfold PCSX)
def microsoft(c):
    out = []
    for q in ("intern",):
        for start in (0, 10, 20):
            if start:
                time.sleep(1.2)  # PCSX rate-limits bursts
            d = fetch_json("https://apply.careers.microsoft.com/api/pcsx/search?domain=microsoft.com"
                           f"&query={q}&start={start}&sort_by=timestamp", retries=2)
            pos = (d.get("data") or {}).get("positions") or []
            for j in pos:
                out.append(job(f"msft:{j['id']}", j.get("name"), "Microsoft",
                               f"https://apply.careers.microsoft.com/careers/job/{j['id']}",
                               " | ".join(j.get("locations") or []), j.get("postedTs"),
                               detail=("microsoft", str(j["id"]))))
            if len(pos) < 10:
                break
    return out


# ------------------------------------------- Eightfold (classic API): Netflix
def eightfold(c):
    host, domain = c["token"].split("|")
    out = []
    for start in (0, 10, 20):
        d = fetch_json(f"https://{host}/api/apply/v2/jobs?domain={domain}&query=intern&sort_by=timestamp&start={start}&num=10")
        pos = d.get("positions") or []
        for j in pos:
            out.append(job(f"ef:{domain}:{j['id']}", j.get("name"), c["name"],
                           j.get("canonicalPositionUrl") or f"https://{host}/careers/job/{j['id']}",
                           " | ".join(j.get("locations") or [j.get("location") or ""]).replace(",", ", "),
                           j.get("t_create"), "day", desc=j.get("job_description")))
        if len(pos) < 10:
            break
    return out


# --------------------------------------------------------------------- Apple
def apple(c):
    out = []
    for page in (1, 2, 3):
        t = fetch_text(f"https://jobs.apple.com/en-us/search?sort=newest&location=united-states-USA&page={page}", timeout=30)
        m = re.search(r'__staticRouterHydrationData = JSON\.parse\("(.*?)"\);', t, re.S)
        if not m:
            break
        d = json.loads(json.loads('"' + m.group(1) + '"'))
        res = ((d.get("loaderData") or {}).get("search") or {}).get("searchResults") or []
        for j in res:
            locs = ", ".join(filter(None, [(l.get("name") or l.get("city") or "") for l in j.get("locations") or []]))
            out.append(job(f"aapl:{j.get('positionId')}", j.get("postingTitle"), "Apple",
                           f"https://jobs.apple.com/en-us/details/{j.get('positionId')}/{j.get('transformedPostingTitle')}",
                           locs or "United States", _iso(j.get("postDateInGMT")), desc=j.get("jobSummary"),
                           hint=(j.get("team") or {}).get("teamName")))
        if len(res) < 20:
            break
    return out


# -------------------------------------------------------------------- Google
def google(c):
    out, seen = [], set()
    for q in ("intern", "student%20researcher"):
        t = fetch_text("https://www.google.com/about/careers/applications/jobs/results?q=" + q +
                       "&sort_by=date&location=United%20States", timeout=30)
        for jid, slug in re.findall(r"jobs/results/(\d{6,})-([a-z0-9-]+)", t):
            if jid in seen:
                continue
            seen.add(jid)
            title = " ".join(w.upper() if w in ("phd", "ms", "bs", "mba", "ai", "ml", "ux", "asic", "soc", "rtl") else w.capitalize()
                             for w in slug.split("-"))
            out.append(job(f"goog:{jid}", title, "Google",
                           f"https://www.google.com/about/careers/applications/jobs/results/{jid}-{slug}",
                           "United States"))
    return out


from .feeds import feed  # community/secondary feeds (safety net)


FETCHERS = {
    "greenhouse": greenhouse, "lever": lever, "lever_eu": lever, "ashby": ashby,
    "workday": workday, "workdaysite": workday, "smartrecruiters": smartrecruiters,
    "workable": workable, "rippling": rippling, "oracle": oracle,
    "eightfold": eightfold, "amazon": amazon, "microsoft": microsoft, "apple": apple, "google": google,
    "icims": icims, "breezy": breezy, "feed": feed,
}


# ------------------------------------------------- description (detail) fetch
def _strip(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(h or "")))


def fetch_detail(j):
    """Return (description_text, exact_posted_at_or_None) for a job. Never raises."""
    if j.get("desc"):
        return _strip(j["desc"]), None
    d = j.get("detail")
    if not d:
        return "", None
    kind, arg = d
    try:
        if kind == "html":
            return _strip(re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fetch_text(arg, timeout=20), flags=re.S)), None
        if kind == "greenhouse":
            r = fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{arg.split('/')[0]}/jobs/{arg.split('/')[1]}")
            return _strip(html.unescape(r.get("content") or "")), None
        if kind == "workday":
            r = fetch_json(arg).get("jobPostingInfo") or {}
            return _strip(r.get("jobDescription")), _datestr(r.get("startDate") or "")
        if kind == "smartrecruiters":
            r = fetch_json(arg)
            secs = ((r.get("jobAd") or {}).get("sections") or {}).values()
            return _strip(" ".join((s or {}).get("text") or "" for s in secs)), None
        if kind == "microsoft":
            r = fetch_json(f"https://apply.careers.microsoft.com/api/pcsx/position_details?position_id={arg}&domain=microsoft.com")
            return _strip((r.get("data") or {}).get("jobDescription")), None
        if kind == "oracle":
            host, site, jid = arg.split("|")
            r = fetch_json(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?"
                           f"expand=all&onlyData=true&finder=ById;Id=%22{jid}%22,siteNumber={site}")
            it = (r.get("items") or [{}])[0]
            return _strip(" ".join(str(it.get(k) or "") for k in
                                   ("ExternalDescriptionStr", "ExternalQualificationsStr",
                                    "ExternalResponsibilitiesStr", "CorporateDescriptionStr"))), None
    except Exception:
        return "", None
    return "", None
