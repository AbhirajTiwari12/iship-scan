"""Mine ATS board tokens (company -> hiring-system endpoint) from public listing datasets.

Usage: python3 tools/mine_tokens.py file1.json [file2.json ...] > data/candidates.json
The datasets are only used to DISCOVER which ATS each company uses; scanning is done
against the companies' own ATS endpoints.
"""
import json, re, sys, collections
from urllib.parse import urlparse, parse_qs

def extract(url):
    try:
        p = urlparse(url)
    except Exception:
        return None
    h = p.netloc.lower()
    seg = [s for s in p.path.split('/') if s]
    q = parse_qs(p.query)
    if h in ('job-boards.greenhouse.io', 'boards.greenhouse.io', 'job-boards.eu.greenhouse.io', 'boards.eu.greenhouse.io'):
        if seg and seg[0] == 'embed':
            t = (q.get('for') or [None])[0]
            return ('greenhouse', t.lower()) if t else None
        if seg and seg[0] not in ('embed',):
            return ('greenhouse', seg[0].lower())
    if h in ('jobs.lever.co', 'jobs.eu.lever.co') and seg:
        return ('lever_eu' if '.eu.' in h else 'lever', seg[0])
    if h == 'jobs.ashbyhq.com' and seg:
        return ('ashby', seg[0])
    if h == 'jobs.smartrecruiters.com' and seg:
        return ('smartrecruiters', seg[0])
    if h == 'apply.workable.com' and seg and seg[0] != 'j':
        return ('workable', seg[0])
    if h == 'ats.rippling.com' and seg:
        s = seg[1] if re.fullmatch(r'[a-z]{2}-[A-Z]{2}', seg[0]) and len(seg) > 1 else seg[0]
        return ('rippling', s)
    m = re.fullmatch(r'([^.]+)\.(wd\d+)\.myworkdayjobs\.com', h)
    if m and seg:
        s = [x for x in seg if not re.fullmatch(r'[a-z]{2}-[A-Z]{2}', x)]
        if s and s[0] not in ('job', 'jobs', 'details'):
            return ('workday', f'{m.group(1)}|{m.group(2)}|{s[0]}')
    m = re.fullmatch(r'(wd\d+)\.myworkdaysite\.com', h)
    if m and len(seg) >= 3:
        s = [x for x in seg if not re.fullmatch(r'[a-z]{2}-[A-Z]{2}', x)]
        if len(s) >= 3 and s[0] == 'recruiting':
            return ('workdaysite', f'{s[1]}|{m.group(1)}|{s[2]}')
    if h.endswith('oraclecloud.com') and 'sites' in seg:
        i = seg.index('sites')
        if i + 1 < len(seg):
            return ('oracle', f'{h}|{seg[i+1]}')
    m = re.fullmatch(r'([^.]+)\.eightfold\.ai', h)
    if m:
        d = (q.get('domain') or [None])[0]
        return ('eightfold', f'{m.group(1)}|{d or ""}')
    m = re.fullmatch(r'careers(?:us)?-([^.]+)\.icims\.com', h)
    if m:
        return ('icims', h)
    if h == 'jobs.jobvite.com' and seg:
        return ('jobvite', seg[0])
    return None

def main():
    found = collections.defaultdict(lambda: {'names': collections.Counter(), 'n': 0, 'last': 0})
    for f in sys.argv[1:]:
        for x in json.load(open(f)):
            r = extract(x.get('url', ''))
            if not r or not r[1]:
                continue
            e = found[r]
            e['names'][x.get('company_name', '').strip()] += 1
            e['n'] += 1
            e['last'] = max(e['last'], int(x.get('date_posted') or 0))
    out = [{'ats': k[0], 'token': k[1], 'name': v['names'].most_common(1)[0][0], 'n': v['n'], 'last': v['last']}
           for k, v in found.items()]
    out.sort(key=lambda o: (-o['n'], o['name']))
    json.dump(out, sys.stdout, indent=0)

if __name__ == '__main__':
    main()
