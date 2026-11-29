"""Digest markdown/CSV + static GitHub Pages site."""
import csv, html, json, os
from datetime import datetime
from zoneinfo import ZoneInfo
from .tiers import GROUP_NAME

ET = ZoneInfo("America/New_York")
ORDER = [1, 0, 2, 3, 4]   # Group 1 first: it's the main target
ELIG_BADGE = {"OK": "", "US_PERSON_OK": " · ✅ US Person (PR ok)", "UNVERIFIED": " · ❔ eligibility unverified"}


def _elig(r):
    return ELIG_BADGE.get(r["eligibility"].split(" ")[0], "")


def _line(r):
    extra = []
    if r["tier"] != "-":
        extra.append(r["tier"])
    extra.append(r["category"])
    if r["level"]:
        extra.append(r["level"])
    if r["dc_area"]:
        extra.append("📍" + r["dc_area"])
    loc = r["location"][:70] or "location n/a"
    return (f"- **{r['company']}** — [{r['role_title']}]({r['link']})  \n"
            f"  {loc} · posted {r['posted_at']} · {' · '.join(extra)}{_elig(r)}")


def _grouped(rows):
    out = []
    for g in ORDER:
        rs = sorted([r for r in rows if r["group"] == g], key=lambda r: (-r["score"], -r["_ts"]))
        if g == 3:  # DC-area first for the small-company group
            rs.sort(key=lambda r: (r["dc_area"] != "DC", r["dc_area"] == "", -r["score"]))
        if rs:
            out.append((g, rs))
    return out


def immediate_md(rows):
    s = [f"## 🚨 {len(rows)} priority posting(s) just detected — apply now\n"]
    s += [_line(r) for r in sorted(rows, key=lambda r: -r["score"])]
    return "\n".join(s) + "\n"


def write_digest(root, now, fresh, still, fmt_et):
    d = datetime.fromtimestamp(now, ET)
    did = d.strftime("%Y-%m-%d_%H%M")
    s = [f"# Internship digest — {d.strftime('%a %b %d, %I:%M %p ET')}", "",
         f"**{len(fresh)} new** since the last digest · {len(still)} more from the past 12h still worth applying to.", ""]
    if not fresh:
        s.append("_No new postings since the last digest._\n")
    for g, rs in _grouped(fresh):
        s += [f"## {GROUP_NAME[g]} — {len(rs)} new", ""] + [_line(r) for r in rs] + [""]
    if still:
        s += ["---", "## Still fresh (detected in the last 12 hours)", ""]
        for g, rs in _grouped(still):
            s += [f"### {GROUP_NAME[g]}", ""] + [_line(r) for r in rs[:40]] + [""]
    md = "\n".join(s) + "\n"
    os.makedirs(os.path.join(root, "digests", d.strftime("%Y-%m-%d")), exist_ok=True)
    for p in (os.path.join(root, "digests", "latest.md"), os.path.join(root, "digests", d.strftime("%Y-%m-%d"), d.strftime("%H%M") + ".md")):
        with open(p, "w", encoding="utf-8") as f:
            f.write(md)
    cols = ["rank", "group", "role_title", "company", "posted_at", "link", "tier", "category", "location", "dc_area",
            "eligibility", "level", "priority", "detected_at", "digest_id"]
    with open(os.path.join(root, "digests", "latest.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        rank = 0
        for g, rs in _grouped(fresh):
            for r in rs:
                rank += 1
                w.writerow({**r, "rank": rank, "group": GROUP_NAME[g], "digest_id": did})
    return did


_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Intern Scan</title><style>
:root{--bg:#f7f7f5;--fg:#1c1c1a;--mut:#6b6b66;--card:#fff;--line:#e3e3de;--acc:#0b63ce;--hot:#c2410c;--ok:#15803d}
@media(prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ececea;--mut:#9a9a94;--card:#1e1e1c;--line:#32322f;--acc:#6aa9ff;--hot:#fb923c;--ok:#4ade80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:980px;margin:0 auto;padding:20px 16px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}
.sub{color:var(--mut);font-size:13px}.bar{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.bar input,.bar select{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg)}
.bar input{flex:1;min-width:160px}.j{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:6px 0}
.j a{color:var(--acc);font-weight:600;text-decoration:none}.j a:hover{text-decoration:underline}.m{color:var(--mut);font-size:13px;margin-top:2px}
.t{display:inline-block;font-size:11px;padding:1px 6px;border-radius:10px;border:1px solid var(--line);margin-right:4px}
.hot{color:var(--hot);border-color:var(--hot)}.ok{color:var(--ok);border-color:var(--ok)}.age{float:right;color:var(--mut);font-size:12px}
</style></head><body><main><h1>Intern Scan</h1>
<div class="sub" id="meta"></div>
<div class="bar"><input id="q" placeholder="Filter by company, title, location…">
<select id="win"><option value="3">Last 3h</option><option value="12" selected>Last 12h</option><option value="24">Last 24h</option><option value="96">Last 4 days</option></select>
<select id="cat"><option value="">All categories</option></select>
<select id="pri"><option value="">All priorities</option><option>IMMEDIATE</option><option>DIGEST</option></select></div>
<div id="list"></div></main><script>
const DATA=__DATA__, GROUPS=__GROUPS__, ORDER=[1,0,2,3,4], NOW=__NOW__, STATS=__STATS__;
const $=id=>document.getElementById(id), esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
$('meta').textContent=`Last scan ${STATS.ran_at} · ${STATS.ok}/${STATS.boards} boards OK · ${STATS.tracked_intern_postings} intern postings tracked · raw data: alerts.csv`;
[...new Set(DATA.map(r=>r.category))].sort().forEach(c=>{const o=document.createElement('option');o.textContent=c;$('cat').appendChild(o)});
function age(ts){const m=Math.max(0,Math.round((Date.now()/1000-ts)/60));return m<60?m+'m ago':m<1440?(m/60).toFixed(1)+'h ago':Math.round(m/1440)+'d ago'}
function draw(){const q=$('q').value.toLowerCase(),w=+$('win').value*3600,c=$('cat').value,p=$('pri').value,now=Date.now()/1000;
 const rows=DATA.filter(r=>now-r._ts<w&&(!c||r.category===c)&&(!p||r.priority===p)&&(!q||(r.company+' '+r.role_title+' '+r.location).toLowerCase().includes(q)));
 let h='';for(const g of ORDER){let rs=rows.filter(r=>r.group===g).sort((a,b)=>b._ts-a._ts||b.score-a.score);if(!rs.length)continue;
  h+=`<h2>${esc(GROUPS[g])} — ${rs.length}</h2>`;for(const r of rs){const e=r.eligibility.split(' ')[0];
  h+=`<div class="j"><span class="age">${age(r._ts)}</span><a href="${esc(r.link)}" target="_blank" rel="noopener">${esc(r.role_title)}</a> — ${esc(r.company)}
  <div class="m">${r.priority==='IMMEDIATE'?'<span class="t hot">priority</span>':''}${r.tier!=='-'?`<span class="t">${esc(r.tier)}</span>`:''}<span class="t">${esc(r.category)}</span>${r.level?`<span class="t">${esc(r.level)}</span>`:''}${r.dc_area?`<span class="t ok">${esc(r.dc_area)} area</span>`:''}${e==='US_PERSON_OK'?'<span class="t ok">US Person · PR ok</span>':e==='UNVERIFIED'?'<span class="t">eligibility unverified</span>':''}
  ${esc(r.location||'location n/a')} · posted ${esc(r.posted_at)}</div></div>`}}
 $('list').innerHTML=h||'<p class="sub">Nothing in this window yet.</p>'}
['q','win','cat','pri'].forEach(i=>$(i).addEventListener('input',draw));draw();
</script></body></html>"""


def write_site(root, now, recent, stats, fmt_et):
    os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    data = sorted(recent, key=lambda r: -r["_ts"])
    js = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    page = (_PAGE.replace("__DATA__", js(data)).replace("__GROUPS__", js({str(k): v for k, v in GROUP_NAME.items()}))
            .replace("__NOW__", str(int(now))).replace("__STATS__", js({k: v for k, v in stats.items() if k != "errors"})))
    with open(os.path.join(root, "docs", "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(root, "docs", "alerts.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
