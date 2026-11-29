"""Company -> tier -> group mapping (data/tiers.json)."""
import json, os, re, unicodedata

_SUFFIX = re.compile(r"\b(incorporated|inc|corp|corporation|co|company|llc|l\.l\.c|ltd|limited|plc|lp|llp|gmbh|ag|sa|nv|holdings?|"
                     r"group|usa|us|u\.s\.|america|americas|north america|global|international|worldwide)\b\.?", re.I)
TIER_ORDER = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "G4"]
GROUP_OF = {"A+": 0, "A": 0, "A-": 0, "B+": 0, "B": 1, "B-": 1, "C+": 1, "C": 1, "C-": 2, "G4": 4}
GROUP_NAME = {
    0: "Group 0 · Reach (A+ to B+)",
    1: "Group 1 · Prestigious / high-signal (B to C)",
    2: "Group 2 · C- tier (consulting, defense subs, IT services)",
    3: "Group 3 · Smaller / lesser-known companies",
    4: "Group 4 · Big-name non-tech companies with software teams",
}
TIER_SCORE = {"A+": 100, "A": 96, "A-": 92, "B+": 88, "B": 84, "B-": 79, "C+": 74, "C": 68, "C-": 52, "G4": 38, "": 30}


def norm(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9+ ]", " ", s)
    s = _SUFFIX.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _load():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tiers.json")
    d = json.load(open(p, encoding="utf-8"))
    m = {}
    for t in TIER_ORDER:
        for n in d.get(t, []):
            m.setdefault(norm(n), t)
    return m


_MAP = _load()


def tier_of(company):
    n = norm(company)
    if n in _MAP:
        return _MAP[n]
    # "Amazon Web Services (AWS)" / "NVIDIA - Santa Clara" style names: try the leading words
    n2 = re.split(r"\s+-\s+|\(|,|/", company or "")[0]
    if norm(n2) in _MAP:
        return _MAP[norm(n2)]
    return ""


def group_of(tier):
    return GROUP_OF.get(tier, 3)
