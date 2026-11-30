"""Secondary feeds: other people's scrapers and curated lists. They never replace the direct
ATS scan -- they catch postings from companies whose career sites we can't poll ourselves
(Meta, Tesla, TikTok, Citadel, AMD, Qualcomm...). Rows already caught directly are de-duped.

Configured in data/feeds.json. Types:
  listings  SimplifyJobs-style listings.json
  json      generic JSON list with a field map
  mdtable   README markdown/HTML table (Company | Role | Location | Apply | Age)
"""
import html, json, re, time
from datetime import datetime, timezone
from .http import fetch_json, fetch_text

MAX_AGE = 3 * 86400


def _job(key, title, company, url, location, ts, precision, src):
    return {"key": key, "title": (title or "").strip(), "company": (company or "").strip(), "url": url,
            "location": (location or "").strip(), "posted_at": ts, "posted_precision": precision if ts else "",
            "desc": None, "detail": ("html", url) if url else None, "hint": None, "feed": src}


def _ts(v):
    if v is None or v == "":
        return None, ""
    if isinstance(v, (int, float)):
        return (v / 1000 if v > 1e11 else float(v)), "exact"
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() + 17 * 3600, "day"
    try:
        s2 = re.sub(r"\.(\d{6})\d+", r".\1", s.replace("Z", "+00:00"))
        d = datetime.fromisoformat(s2)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.timestamp(), "exact"
    except Exception:
        return None, ""


def _get(o, path):
    for p in path.split("."):
        if not isinstance(o, dict):
            return None
        o = o.get(p)
    return o


def _listings(f, now):
    out = []
    for j in fetch_json(f["url"], timeout=90):
        ts = int(j.get("date_posted") or 0)
        if now - ts > MAX_AGE or not j.get("active", True) or not j.get("is_visible", True):
            continue
        out.append(_job(f"fd:{f['id']}:{j.get('id')}", j.get("title"), j.get("company_name"), j.get("url"),
                        " | ".join(j.get("locations") or []), ts, "exact", f["id"]))
    return out


def _json(f, now):
    d = fetch_json(f["url"], timeout=90)
    rows = _get(d, f["rows"]) if f.get("rows") else d
    m = f["map"]
    out = []
    for j in rows or []:
        ts, prec = None, ""
        for k in m["posted"]:
            ts, prec = _ts(j.get(k))
            if ts:
                break
        if not ts or now - ts > MAX_AGE:
            continue
        url = next((j.get(k) for k in m["url"] if j.get(k)), None)
        loc = j.get(m.get("location", "location"))
        if isinstance(loc, list):
            loc = " | ".join(map(str, loc))
        out.append(_job(f"fd:{f['id']}:{j.get(m.get('id', 'id'))}", j.get(m["title"]), j.get(m["company"]), url,
                        loc or "", ts, prec, f["id"]))
    return out


_TAG = re.compile(r"<[^>]+>")
_HREF = re.compile(r'href="([^"]+)"|\]\((https?://[^)\s]+)\)')
_MDLINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def _clean(c):
    c = _MDLINK.sub(r"\1", c)
    c = _TAG.sub("", c)
    return html.unescape(c).replace("**", "").replace("↳", "").strip(" *`")


def _age(cell, now):
    c = _clean(cell).lower()
    m = re.fullmatch(r"(\d+)\s*d(ays?)?(\s+ago)?", c)
    if m:
        return now - int(m.group(1)) * 86400, "day"
    m = re.fullmatch(r"(\d+)\s*h(ours?|rs?)?(\s+ago)?", c)
    if m:
        return now - int(m.group(1)) * 3600, "approx"
    if c in ("today", "new", "just now"):
        return now, "day"
    m = re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})", c)
    if m and m.group(1) in _MON:
        y = datetime.fromtimestamp(now, timezone.utc).year
        t = datetime(y, _MON[m.group(1)], int(m.group(2)), 17, tzinfo=timezone.utc).timestamp()
        if t > now + 86400:
            t = datetime(y - 1, _MON[m.group(1)], int(m.group(2)), 17, tzinfo=timezone.utc).timestamp()
        return t, "day"
    return None, ""


def _mdtable(f, now):
    out, cols, last_company = [], None, ""
    for url in f["urls"] if "urls" in f else [f["url"]]:
        for line in fetch_text(url, timeout=60).splitlines():
            if not line.startswith("|"):
                cols = None if not line.strip() else cols
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            low = [_clean(c).lower() for c in cells]
            if "company" in low:
                cols = {}
                for i, h in enumerate(low):
                    for name, keys in (("company", ("company",)), ("title", ("position", "role", "title")),
                                       ("location", ("location",)), ("age", ("age", "posted", "date posted", "date")),
                                       ("apply", ("posting", "apply", "application", "link"))):
                        if h in keys and name not in cols:
                            cols[name] = i
                continue
            if not cols or "title" not in cols or set(line) <= set("|-: "):
                continue
            if len(cells) <= max(cols.values()):
                continue
            company = _clean(cells[cols["company"]]) or last_company
            last_company = company
            title = _clean(cells[cols["title"]])
            ts, prec = _age(cells[cols["age"]], now) if "age" in cols else (None, "")
            if not ts or now - ts > MAX_AGE or not title:
                continue
            link = None
            for i in ([cols["apply"]] if "apply" in cols else []) + [cols["title"]]:
                m = _HREF.search(cells[i])
                if m:
                    link = m.group(1) or m.group(2)
                    break
            if not link:
                continue
            loc = _clean(cells[cols["location"]].replace("</br>", " | ").replace("<br>", " | ")) if "location" in cols else ""
            out.append(_job(f"fd:{f['id']}:{link.split('?')[0][-90:]}", title, company, link, loc, ts, prec, f["id"]))
    return out


def feed(c):
    f = c["feed"]
    now = time.time()
    return {"listings": _listings, "json": _json, "mdtable": _mdtable}[f["type"]](f, now)
