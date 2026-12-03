# iship-scan

Finds brand-new US technical internship postings by polling **company career systems directly**
(not job boards), minutes after they go live.

**Live page:** https://abhirajtiwari12.github.io/iship-scan/  
**Alert feed (CSV):** [`alerts.csv`](alerts.csv) · raw: `https://raw.githubusercontent.com/AbhirajTiwari12/iship-scan/main/alerts.csv`  
**Latest digest:** [`digests/latest.md`](digests/latest.md) · [`digests/latest.csv`](digests/latest.csv)

## How it works

Three layers, fastest first:

1. **Direct polling of company hiring systems** (`data/companies.json`, ~5,700 boards): Greenhouse,
   Lever, Ashby, Workday, SmartRecruiters, Workable, Rippling, Oracle Recruiting Cloud, iCIMS, Breezy,
   plus custom scrapers for Amazon, Microsoft, Apple, Google and Netflix. This is the same raw data
   job boards scrape, read at the source.
2. **Secondary feeds** (`data/feeds.json`): a dozen independent open-source scrapers and curated lists
   (SimplifyJobs, vanshb03, speedyapply, zapply, quant-scraper, dreamwork, TrakkerHQ hardware,
   LogicodeHQ hardware, zshah101, ApplyGuy, TheoXiong7). They catch companies whose own sites block
   bots (Meta, Tesla, TikTok, Citadel, AMD, Qualcomm...). Anything the direct scan already caught is
   de-duplicated. Add a feed by appending one JSON entry.
3. **Board discovery** (`refresh-companies`, weekly): mines every feed's links for boards we don't
   poll yet, imports a public 5,500-company ATS directory, and probes Greenhouse/Ashby/Lever for
   tier-list companies and YC startups that are hiring. Once discovered, a company is polled directly.

Every posting whose title looks like an internship/co-op is compared with `state/seen.json`; anything
never seen before is new. Re-listed old reqs are dropped using the ATS's own posted date. New postings
are filtered lightly (US location, not clearly non-technical), the description is checked for
citizenship/clearance language, and the row is appended to `alerts.csv`.

### Cadence
The `scan` workflow starts every 30 minutes and loops for ~27 minutes: one **full sweep**
(all boards, ~6 min) followed by a **hot pass** every ~3 minutes over the tiered companies
(~1,000 boards, ~1 min). So Group 0/1/2/4 companies are re-checked every ~3 minutes and everything
else every ~15 minutes.

### Alerts
| What | Where | When |
|---|---|---|
| Every new posting | `alerts.csv` (append-only) | as soon as detected |
| Priority postings (`priority=IMMEDIATE`, Groups 0–1) | `alerts.csv` + a GitHub issue labelled `immediate` | as soon as detected |
| Digest, grouped and ranked | `digests/latest.md`, `digests/latest.csv`, `digests/YYYY-MM-DD/HHMM.md` + issue labelled `digest` | 10×/day: 7:00, 8:30, 10:00, 11:30, 13:00, 14:30, 16:00, 17:30, 19:30, 22:00 ET |

`alerts.csv` columns: `role_title, company, posted_at, link, detected_at, priority, group, tier,
category, location, dc_area, eligibility, level, score, source, id`.
`posted_at` is the ATS's own timestamp when it exposes one; otherwise it is the time the scanner
first saw the posting (marked "first seen").

### Groups
| Group | Meaning | Priority |
|---|---|---|
| 0 | Reach: A+ to B+ | IMMEDIATE |
| 1 | Prestigious / high-signal: B, B-, C+, C | IMMEDIATE |
| 2 | C- (consulting, IT services, defense subcontractors) | digest |
| 3 | Everything else / smaller companies (DC-area ranked first) | digest |
| 4 | Big non-tech names with software teams | digest |

Edit `data/tiers.json` to move companies between tiers. Unlisted companies land in Group 3.

### "By track" tab
The live page has a second tab (`#track`) that sorts postings by career track instead of group:
SWE / AI · FPGA / ASIC / Silicon · Embedded / Hardware · Systems · Other (title-based, see
`track()` in `scan/classify.py`). Inside each track, the **ideal firms (B+ to C−)** come first, one
heading per tier and highlighted, then Reach (A+ to A−), big non-tech, and unranked companies (folded).
The "Ideal firms only" toggle hides everything else. The page keeps 14 days of postings.

### Eligibility (permanent resident)
Descriptions are scanned for work-authorization language:
- `CITIZEN_ONLY` (citizenship required / security clearance) → **not alerted**, logged to `excluded_citizenship.csv`
- `US_PERSON_OK` (says "U.S. Person" / "permanent resident") → alerted with a ✅
- `OK` → nothing restrictive found
- `UNVERIFIED` → description couldn't be fetched; check manually

## Run locally
```bash
python3 -m scan.main          # full sweep
python3 -m scan.main --hot    # tiered companies only
```
No dependencies beyond Python 3.9+.

## Maintenance
- `refresh-companies` workflow (weekly) mines new boards and probes for tiered companies without one.
- Boards that fail 6 times in a row are retried only once a day. Rate limiting (HTTP 429/503) and
  timeouts don't count as failures, so throttled boards are never benched.
- **Top tech first:** boards of tier A+ to B− companies (~400 boards, plus Amazon/Microsoft/Apple/Google)
  are fetched first in every pass and get a second try if throttled. The page header shows how many of
  them scanned OK. Workday throttles hardest, so tiered Workday boards get 2 pages per pass, untiered ones
  1 page every other full sweep, and a Workday data center that keeps returning 429 is skipped for the
  rest of the pass. Hot passes stop starting new boards after ~2 minutes.
- Turn off issue notifications by setting `NOTIFY_ISSUES: "0"` in `.github/workflows/scan.yml`.
