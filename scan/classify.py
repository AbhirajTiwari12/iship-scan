"""Title / location / eligibility classification. Deliberately permissive: we only drop a
posting when it is clearly not an internship, clearly non-technical, clearly outside the US,
or clearly citizens-only."""
import re

# ---------------------------------------------------------------- internship?
_INTERN = re.compile(
    r"\b(intern|interns|internship|internships|co-?op|coop|summer\s+(20\d\d\s+)?(analyst|associate|student|engineer)|"
    r"(20\d\d\s+)?summer\s+20\d\d|student\s+(researcher|engineer|developer|technical|trainee|worker|assistant|program)|"
    r"apprentice(ship)?|fellow(ship)?|extern(ship)?|undergraduate|university\s+student|engineering\s+student|"
    r"research\s+associate\s+program|launch\s+program|discovery\s+program|explore\s+program|step\s+program|"
    r"freshman|sophomore|early\s+insights?)\b", re.I)
_NOT_INTERN = re.compile(r"\b(internal\s|international|interna\b|program\s+manager,\s+intern|intern\s+program\s+(manager|coordinator|recruiter)|"
                         r"recruit(er|ing).*intern|postdoc|post-doc|new\s+grad(uate)?\b(?!.*intern)|full[- ]time\b(?!.*intern))", re.I)
_INTERN_HINT = re.compile(r"intern", re.I)


def is_intern(title, hint=None):
    if _INTERN.search(title):
        m = _NOT_INTERN.search(title)
        if m and not re.search(r"\bintern(ship)?s?\b|co-?op", title, re.I):
            return False
        if re.search(r"intern\s+program\s+(manager|coordinator)|university\s+recruit(er|ing)\b(?!.*intern\b)", title, re.I):
            return False
        return True
    return bool(hint and _INTERN_HINT.search(str(hint)))


_SOFT = re.compile(r"\b(apprentice(ship)?|fellow(ship)?|extern(ship)?|undergraduate|freshman|sophomore)\b", re.I)
_HARD = re.compile(r"\b(intern|interns|internship|internships|co-?op|coop)\b", re.I)


def soft_intern(title):
    """Apprentice/fellow-type titles are only kept when the role is clearly technical."""
    return bool(_SOFT.search(title)) and not _HARD.search(title)


# ------------------------------------------------------------------ category
# Order matters: first match wins.
_CATS = [
    ("Hardware/Chips", r"\b(asic|vlsi|rtl|fpga|soc|silicon|chip|cpu|gpu\s+(arch|design|hardware)|digital\s+(design|ic|circuit|verification)|"
                       r"design\s+verification|\bdv\b|physical\s+design|analog|mixed[- ]signal|circuit|semiconductor|dft|"
                       r"cad\s+eng|eda|layout|logic\s+design|computer\s+architect\w*|architecture\s+(modeling|intern)|"
                       r"hardware|pcb|board\s+design|signal\s+integrity|power\s+integrity|rf\b|rfic|photonic|optic|memory\s+design|"
                       r"process\s+(engineer|integration)|device\s+engineer|product\s+engineer|test\s+engineer|validation|"
                       r"post[- ]silicon|emulation|timing|sta\b|verification)\b"),
    ("Embedded/Firmware", r"\b(embedded|firmware|bios|uefi|rtos|driver|bsp|low[- ]level|robotic|mechatronic|controls?|avionics|gnc|"
                          r"autonomy|perception|motion\s+planning|iot|dsp|signal\s+processing|wireless|systems?\s+software|kernel|"
                          r"flight\s+software)\b"),
    ("AI/ML", r"\b(machine\s+learning|deep\s+learning|\bml\b|\bai\b|a\.i\.|artificial\s+intelligence|nlp|llm|computer\s+vision|"
              r"research\s+(scientist|engineer|intern)|student\s+researcher|applied\s+scien\w*|data\s+scien\w*|genai|generative|reinforcement|mle\b|"
              r"model|inference|training|agent)\b"),
    ("Quant", r"\b(quant|trading|trader|strategist|algo)\b"),
    ("SWE", r"\b(software|swe\b|sde\b|sdet|developer|programmer|full[- ]?stack|back[- ]?end|front[- ]?end|web|mobile|ios|android|"
            r"cloud|devops|sre\b|site\s+reliability|infrastructure|platform|security|cyber|data\s+engineer|database|systems?\s+engineer|"
            r"network|compiler|graphics|game|engine\b|qa\b|test\s+automation|automation|technology|tech\b|it\b|information\s+technology|"
            r"computer\s+scien\w*|computing|digital|product\s+engineer|application|api|distributed|storage|"
            r"technical|blockchain|crypto|data\s+analy|analytics|sw\b)\b"),
    ("EE/ECE", r"\b(electrical|electronic|ece\b|ee\b|power\s+(electronics|systems?)|computer\s+engineer|electro|battery|"
               r"instrumentation|sensor|antenna|radar|telecom|motor|inverter)\b"),
    ("Other Eng", r"\b(engineer|engineering|mechanical|aerospace|manufacturing|industrial|systems|materials|quality|reliability|"
                  r"science|scientist|research|r&d|physics|math|stem|technician|lab|optical|thermal|structural|chemical|"
                  r"biomedical|civil|nuclear|propulsion)\b"),
]
_CATS = [(n, re.compile(p, re.I)) for n, p in _CATS]

_NONTECH = re.compile(
    r"\b(sales|marketing|market\s+research|recruit|talent|human\s+resources|\bhr\b|people\s+(ops|operations|team|partner)|"
    r"finance|financial|accounting|accountant|audit|tax|treasury|legal|law\b|paralegal|counsel|policy|communications?|"
    r"public\s+relations|\bpr\b|social\s+media|content|copywrit|editor|journalis|brand|creative|graphic\s+design|"
    r"customer\s+(success|service|support|experience)|account\s+(manager|executive)|business\s+(development|operations|analyst)|"
    r"supply\s+chain|procurement|purchasing|logistics|warehouse|area\s+manager|retail|merchandis|store|hospitality|"
    r"culinary|nursing|nurse|pharmac|clinical|medical\s+assistant|veterinar|dental|administrative|admin\b|office|"
    r"receptionist|facilities|real\s+estate|construction\s+management|project\s+management|program\s+management|"
    r"event|philanthrop|fundrais|sustainability|esg|investor\s+relations|investment\s+banking|wealth|underwrit|actuar|"
    r"claims|credit|risk|compliance|strategy|consult|economics?|learning\s+(&|and)\s+development|teaching|teacher|"
    r"product\s+marketing|growth|partnerships?|operations\s+(intern|analyst|manager)|human\s+capital|"
    r"interior|fashion|video|photo|music|film|corporate\s+development|trade|commercial|inside\s+sales|mba)\b", re.I)


def categorize(title):
    """Return category name, or None when the title is clearly non-technical."""
    for name, rx in _CATS:
        if rx.search(title):
            if name == "Other Eng" and _NONTECH.search(title) and not re.search(r"engineer", title, re.I):
                return None
            return name
    if _NONTECH.search(title):
        return None
    return "General"  # ambiguous title ("2027 Summer Intern") — keep, don't over-filter


# ------------------------------------------------------------------- tracks
# Coarser career-track buckets for the "By track" tab. First match wins, so the most specific
# (silicon) goes first and the catch-all SWE/AI bucket goes last.
TRACKS = ["SWE / AI", "FPGA / ASIC / Silicon", "Embedded / Hardware", "Systems", "Other"]
_TRACK_RX = [
    ("FPGA / ASIC / Silicon", r"\b(asic|vlsi|rtl|fpga|soc|socs|silicon|chips?|cpu|gpu\s+(arch\w*|design|hardware)|"
                              r"digital\s+(design|ic|circuit|logic|verification)|design\s+verification|dv\b|physical\s+design|"
                              r"analog|mixed[- ]signal|ic\s+design|circuit\s+design|semiconductor|dft|cad\s+eng\w*|eda|"
                              r"logic\s+design|computer\s+architect\w*|(cpu|gpu|hardware|soc|silicon)\s+architect\w*|"
                              r"architecture\s+modeling|hardware\s+design|hardware\s+verification|memory\s+design|rfic|"
                              r"photonics?|post[- ]silicon|pre[- ]silicon|emulation|static\s+timing|sta\b|"
                              r"process\s+(engineer\w*|integration)|device\s+engineer\w*|wafer|lithograph\w*|"
                              r"yield|packaging\s+engineer\w*|tape[- ]?out|verilog|systemverilog|uvm|hls)\b"),
    ("Embedded / Hardware", r"\b(embedded|firmware|pcb|pcba|board\s+(design|level|bring[- ]?up)|hardware|electrical|electronics?|"
                            r"ece\b|ee\b|sensors?|sensing|robotics?|mechatronics?|controls?|avionics|gnc|dsp|"
                            r"signal\s+processing|rf\b|antenna|radar|lidar|power\s+electronics|power\s+systems?|battery|"
                            r"motor|iot|microcontroller|mcu|bsp|test\s+engineer\w*|validation|instrumentation|"
                            r"electromechanical|wireless|optical|optics|camera|imaging|haptics?)\b"),
    ("Systems", r"\b(systems?\s+software|kernel|operating\s+systems?|os\b|linux|drivers?|low[- ]level|"
                r"distributed\s+systems?|infrastructure|infra\b|platform|cloud|devops|sre\b|site\s+reliability|"
                r"network(ing|s)?|storage|compilers?|performance|hpc|high[- ]performance|runtime|virtualization|"
                r"databases?|systems?\s+engineer\w*|systems?\s+intern|systems\b|reliability\s+engineer\w*|"
                r"production\s+engineer\w*|security\s+engineer\w*|cyber\s*security|security)\b"),
    ("SWE / AI", r"\b(software|swe\b|sde\b|sdet|developer|programmer|full[- ]?stack|back[- ]?end|front[- ]?end|web|"
                 r"mobile|ios|android|machine\s+learning|deep\s+learning|ml\b|ai\b|a\.i\.|artificial\s+intelligence|"
                 r"nlp|llm|computer\s+vision|perception|autonomy|research\s+(scientist|engineer)|applied\s+scien\w*|"
                 r"data\s+scien\w*|data\s+engineer\w*|genai|generative|reinforcement|mle\b|agents?|"
                 r"computer\s+scien\w*|coding|application|api|quant\w*|algo\w*|graphics|game|"
                 r"product\s+engineer\w*|sw\b)\b"),
]
_TRACK_RX = [(n, re.compile(p, re.I)) for n, p in _TRACK_RX]
_CAT_TRACK = {"Hardware/Chips": "FPGA / ASIC / Silicon", "Embedded/Firmware": "Embedded / Hardware",
              "EE/ECE": "Embedded / Hardware", "SWE": "SWE / AI", "AI/ML": "SWE / AI", "Quant": "SWE / AI"}


def track(title, category=""):
    """Map a posting to one of TRACKS by title, falling back to its category."""
    t = title or ""
    for name, rx in _TRACK_RX:
        if rx.search(t):
            return name
    return _CAT_TRACK.get(category, "Other")


def level(title):
    t = title.lower()
    if re.search(r"\b(ph\.?d|doctoral)\b", t):
        return "PhD"
    if re.search(r"\b(mba)\b", t):
        return "MBA"
    if re.search(r"\b(master'?s?|m\.?s\.?|graduate\s+(student|intern))\b", t) and not re.search(r"undergrad|bachelor|\bbs\b", t):
        return "MS"
    return ""


# ------------------------------------------------------------------ location
_US_STATES = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR "
              "PA RI SC SD TN TX UT VT VA WA WV WI WY DC").split()
_US_NAMES = ("Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois "
             "Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana "
             "Nebraska Nevada Hampshire Jersey Mexico York Carolina Dakota Ohio Oklahoma Oregon Pennsylvania Rhode Tennessee Texas "
             "Utah Vermont Virginia Washington Wisconsin Wyoming").split()
_US_CITIES = ("San Francisco|New York|NYC|Seattle|Austin|Boston|Chicago|Los Angeles|San Jose|Santa Clara|Sunnyvale|Mountain View|"
              "Palo Alto|Menlo Park|Cupertino|Redmond|Bellevue|San Diego|Denver|Boulder|Atlanta|Dallas|Houston|Phoenix|Portland|"
              "Pittsburgh|Philadelphia|Raleigh|Durham|Irvine|Miami|Detroit|Minneapolis|Salt Lake|Nashville|Charlotte|Bay Area|"
              "Silicon Valley|Arlington|McLean|Reston|Herndon|Chantilly|Bethesda|Baltimore|Huntsville|Orlando|Tampa|St\\. Louis|"
              "Kansas City|Columbus|Cincinnati|Cleveland|Indianapolis|Madison|Ann Arbor|Hawthorne|El Segundo|Costa Mesa|Fremont|"
              "Folsom|Hillsboro|Plano|Richardson|Fort Worth|Tucson|Albuquerque|Santa Monica|Culver City|Pasadena|Cambridge, MA|Remote")
_US = re.compile(r"\b(United States|USA|U\.S\.A?\.?|US|America|" + "|".join(_US_NAMES) + "|" + _US_CITIES + r")\b|"
                 r"(?:,|-|\b)\s*(" + "|".join(_US_STATES) + r")\b(?!\w)", re.I)
_US_STRICT = re.compile(r"\b(United States|USA|U\.S\.A?\.?|" + "|".join(_US_NAMES) + "|" + _US_CITIES + r")\b|"
                        r",\s*(" + "|".join(_US_STATES) + r")\b|\bUS\b")
_FOREIGN = re.compile(
    r"\b(Canada|Toronto|Vancouver|Montreal|Ottawa|Waterloo|Ontario|Quebec|British Columbia|Alberta|Calgary|Markham|Mississauga|"
    r"United Kingdom|UK|England|London|Scotland|Edinburgh|Ireland|Dublin|Cork|Germany|Berlin|Munich|München|Deutschland|Hamburg|Stuttgart|"
    r"Frankfurt|France|Paris|Netherlands|Amsterdam|Eindhoven|Belgium|Switzerland|Zurich|Zürich|Geneva|Austria|Vienna, A|Spain|Madrid|"
    r"Barcelona|Portugal|Lisbon|Italy|Milan|Rome|Sweden|Stockholm|Norway|Oslo|Denmark|Copenhagen|Finland|Helsinki|Poland|Warsaw|"
    r"Krakow|Kraków|Wroclaw|Gdansk|Czech|Czechia|Brno|Prague|Romania|Bucharest|Hungary|Budapest|Bulgaria|Sofia|Serbia|Greece|Athens|Turkey|Istanbul|"
    r"Israel|Tel Aviv|Haifa|Kiryat Gat|Petah Tikva|Jerusalem|Herzliya|Yokneam|Bavaria|Bayern|Working Student|Werkstudent|UAE|Dubai|Abu Dhabi|Saudi|Riyadh|Qatar|Egypt|Cairo|South Africa|Nigeria|Kenya|India|Bangalore|Bengaluru|"
    r"Hyderabad|Pune|Chennai|Mumbai|Gurgaon|Gurugram|Noida|Delhi|China|Beijing|Shanghai|Shenzhen|Hangzhou|Guangzhou|Chengdu|"
    r"Hong Kong|Taiwan|Taipei|Hsinchu|Japan|Tokyo|Osaka|Korea|Seoul|Singapore|Malaysia|Penang|Kuala Lumpur|Thailand|Bangkok|"
    r"Vietnam|Hanoi|Ho Chi Minh|Philippines|Manila|Indonesia|Jakarta|Australia|Sydney|Melbourne|Brisbane|New Zealand|Auckland|"
    r"Mexico City|Guadalajara|Monterrey|Brazil|São Paulo|Sao Paulo|Argentina|Buenos Aires|Colombia|Bogot[aá]|Chile|Santiago|"
    r"Costa Rica|Peru|Lima|Luxembourg|Estonia|Tallinn|Latvia|Lithuania|Vilnius|Ukraine|Kyiv|Slovakia|Croatia|Slovenia|EMEA|APAC|LATAM|"
    r"Europe|Asia|Pakistan|Bangladesh|Sri Lanka|Armenia|Yerevan|Georgia, Tbilisi|Morocco|Cyprus|Nicosia|Limassol|Malta|Iceland|Programme)\b", re.I)


def is_us(location):
    """True unless the location is clearly and only outside the US. Unknown/blank => keep."""
    if not location:
        return True
    foreign = _FOREIGN.search(location)
    if _US_STRICT.search(location):
        # "Munich, Bavaria, United States" (bad feed data): a foreign place whose only US evidence
        # is the bare country name is treated as foreign
        if foreign and not _US_STRICT.search(re.sub(r"\b(United States( of America)?|USA|U\.S\.A?\.?|US)\b", " ", location)):
            return False
        return True
    if foreign:
        return False
    return True


_DC = re.compile(
    r"\b(Washington,?\s*D\.?C\.?|District of Columbia|\bDC\b|Arlington|McLean|Mc Lean|Tysons|Reston|Herndon|Chantilly|Fairfax|"
    r"Vienna,\s*V|Alexandria|Falls Church|Ashburn|Sterling,\s*V|Dulles|Manassas|Springfield,\s*V|Leesburg|Centreville|"
    r"Annandale|Bethesda|Rockville|Silver Spring|Gaithersburg|Germantown,\s*M|College Park|Columbia,\s*M|Annapolis|"
    r"Fort Meade|Ft\.? Meade|Laurel,\s*M|Greenbelt|Linthicum|Hanover,\s*M|Baltimore|Northern Virginia|NoVA|DMV)\b")
_DMV = re.compile(r"(,\s*(VA|MD)\b|\bVirginia\b|\bMaryland\b)")


def dc_area(location):
    if _DC.search(location or ""):
        return "DC"
    if _DMV.search(location or ""):
        return "VA/MD"
    return ""


# --------------------------------------------------------------- eligibility
# The user is a US permanent resident: "US Person" (ITAR/EAR) is fine, citizenship/clearance is not.
_PR_OK = re.compile(
    r"(u\.?s\.?\s+person|permanent\s+resident|green\s*card|lawful(ly)?\s+admitted|protected\s+individual|"
    r"asylee|refugee|8\s*u\.?s\.?c\.?\s*1324b)", re.I)
_CLEARANCE = re.compile(
    r"((active|current|obtain(ing)?|maintain(ing)?|eligib\w+\s+(for|to\s+obtain)|requires?|hold|possess)\b[^.]{0,60}\b"
    r"(security\s+)?clearance|clearance\s+(is\s+)?required|ts/sci|top\s+secret|secret\s+clearance|polygraph|"
    r"dod\s+clearance|public\s+trust)", re.I)
_NO_CLEARANCE = re.compile(r"(no|not\s+require\w*|without)\s+(a\s+|an\s+)?(security\s+)?clearance|clearance:?\s*(none|not\s+required|no\b)", re.I)
_CITIZEN = re.compile(
    r"(u\.?s\.?\s+citizenship\s+(is\s+)?(a\s+)?(required|requirement|needed)|must\s+be\s+(a\s+)?(u\.?s\.?|united\s+states)\s+citizen|"
    r"(u\.?s\.?|united\s+states)\s+citizens?\s+only|requires?\s+(u\.?s\.?|united\s+states)\s+citizenship|"
    r"only\s+u\.?s\.?\s+citizens|(u\.?s\.?|united\s+states)\s+citizen(ship)?\s*(is\s+)?required|"
    r"citizenship\s*:\s*(u\.?s\.?|united\s+states|required))", re.I)


def eligibility(desc):
    """-> (code, note). Codes: OK, US_PERSON_OK, CITIZEN_ONLY, UNVERIFIED."""
    if not desc or len(desc) < 200:
        return "UNVERIFIED", "description not available"
    cl = _CLEARANCE.search(desc)
    if cl and _NO_CLEARANCE.search(desc):
        cl = None
    cz = _CITIZEN.search(desc)
    pr = _PR_OK.search(desc)
    if cl:
        return "CITIZEN_ONLY", "clearance: " + cl.group(0)[:70].strip()
    if cz:
        # "US citizen or permanent resident" style wording is fine
        window = desc[max(0, cz.start() - 120): cz.end() + 160]
        if not _PR_OK.search(window):
            return "CITIZEN_ONLY", cz.group(0)[:70].strip()
    if pr:
        return "US_PERSON_OK", pr.group(0)[:40].strip()
    return "OK", ""
