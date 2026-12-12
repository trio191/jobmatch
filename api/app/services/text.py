"""Text helpers: HTML to plain text, normalisation, experience/level/region detection."""

import hashlib
import html
import re
from html.parser import HTMLParser

_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}


class _Stripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(raw: str, max_len: int = 20000) -> str:
    if not raw:
        return ""
    if "<" not in raw:
        text = html.unescape(raw)
    else:
        p = _Stripper()
        try:
            p.feed(raw)
            p.close()
            text = "".join(p.parts)
        except Exception:
            text = re.sub(r"<[^>]+>", " ", raw)
            text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"\n+(?=• )", "\n", text)  # keep bullet lists tight
    return text.strip()[:max_len]


def normalize(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9+#]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fingerprint(title: str, company: str) -> str:
    return hashlib.sha1(f"{normalize(title)}|{normalize(company)}".encode()).hexdigest()


# ---------- seniority / experience ----------

_LEVEL_RULES: list[tuple[str, re.Pattern]] = [
    ("intern", re.compile(r"\b(intern|internship|trainee|apprentice)\b")),
    ("lead", re.compile(r"\b(lead|principal|staff|head of|director|vp|vice president|chief|architect)\b")),
    ("senior", re.compile(r"\b(senior|sr\.?|snr|expert|iii|iv)\b")),
    ("junior", re.compile(r"\b(junior|jr\.?|entry[- ]level|graduate|associate|i)\b")),
    ("mid", re.compile(r"\b(mid[- ]?level|mid|intermediate|ii|manager)\b")),
]

LEVEL_RANGES: dict[str, tuple[float, float]] = {
    "intern": (0, 1),
    "junior": (0, 2),
    "mid": (2, 5),
    "senior": (5, 40),
    "lead": (7, 40),
}


def detect_level(title: str, text: str = "") -> str:
    t = (title or "").lower()
    for level, pat in _LEVEL_RULES:
        if pat.search(t):
            return level
    low = (text or "")[:3000].lower()
    if re.search(r"\bentry[- ]level\b|\bno experience (?:required|needed)\b", low):
        return "junior"
    return ""


_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*(?:years?|yrs?)(?:\s+of)?"
    r"(?:\s+\w+){0,4}?\s+(?:experience|exp\b)"
)
_YEARS_MIN = re.compile(r"(?:minimum|min\.?|at least)\s+(?:of\s+)?(\d{1,2})\s*\+?\s*(?:years?|yrs?)")


def detect_min_years(text: str) -> float | None:
    low = (text or "")[:6000].lower()
    vals: list[int] = []
    for m in _YEARS_MIN.finditer(low):
        vals.append(int(m.group(1)))
    for m in _YEARS.finditer(low):
        vals.append(int(m.group(1)))
    vals = [v for v in vals if 0 < v <= 15]
    return float(min(vals)) if vals else None


# ---------- regions ----------

# keyword (lowercase, matched on word boundaries) -> region
REGION_KEYWORDS: dict[str, str] = {
    "worldwide": "worldwide", "anywhere": "worldwide", "global": "worldwide", "globally": "worldwide",
    "remote": "worldwide", "work from anywhere": "worldwide", "international": "worldwide",
    # Americas
    "usa": "americas", "us": "americas", "u.s.": "americas", "united states": "americas", "america": "americas",
    "north america": "americas", "canada": "americas", "mexico": "americas", "americas": "americas",
    "us only": "americas", "usa only": "americas", "new york": "americas", "san francisco": "americas",
    "california": "americas", "texas": "americas", "toronto": "americas", "seattle": "americas", "boston": "americas",
    "chicago": "americas", "austin": "americas", "los angeles": "americas", "est": "americas", "pst": "americas",
    # LATAM
    "latam": "latam", "latin america": "latam", "south america": "latam", "brazil": "latam", "argentina": "latam",
    "colombia": "latam", "chile": "latam", "peru": "latam",
    # Europe
    "europe": "europe", "eu": "europe", "emea": "europe", "european union": "europe", "germany": "europe",
    "deutschland": "europe", "berlin": "europe", "munich": "europe", "hamburg": "europe", "frankfurt": "europe",
    "cologne": "europe", "france": "europe", "paris": "europe", "spain": "europe", "madrid": "europe",
    "barcelona": "europe", "portugal": "europe", "lisbon": "europe", "italy": "europe", "netherlands": "europe",
    "amsterdam": "europe", "poland": "europe", "warsaw": "europe", "sweden": "europe", "norway": "europe",
    "denmark": "europe", "finland": "europe", "switzerland": "europe", "zurich": "europe", "austria": "europe",
    "vienna": "europe", "belgium": "europe", "ireland": "europe", "dublin": "europe", "czech": "europe",
    "prague": "europe", "romania": "europe", "greece": "europe", "hungary": "europe", "ukraine": "europe",
    "estonia": "europe", "cet": "europe",
    # UK
    "uk": "uk", "united kingdom": "uk", "england": "uk", "london": "uk", "scotland": "uk", "manchester": "uk",
    "uk only": "uk", "gmt": "uk",
    # MENA
    "mena": "mena", "middle east": "mena", "uae": "mena", "dubai": "mena", "abu dhabi": "mena",
    "saudi arabia": "mena", "saudi": "mena", "riyadh": "mena", "jeddah": "mena", "qatar": "mena", "doha": "mena",
    "egypt": "mena", "cairo": "mena", "turkey": "mena", "istanbul": "mena", "israel": "mena", "jordan": "mena",
    "bahrain": "mena", "kuwait": "mena", "oman": "mena", "gcc": "mena",
    # Asia
    "asia": "asia", "apac": "asia", "asia pacific": "asia", "pakistan": "asia", "lahore": "asia",
    "karachi": "asia", "islamabad": "asia", "rawalpindi": "asia", "india": "asia", "bangalore": "asia",
    "bengaluru": "asia", "bangladesh": "asia", "sri lanka": "asia", "nepal": "asia", "philippines": "asia",
    "vietnam": "asia", "indonesia": "asia", "malaysia": "asia", "singapore": "asia", "thailand": "asia",
    "japan": "asia", "korea": "asia", "china": "asia", "hong kong": "asia", "taiwan": "asia", "pkt": "asia",
    "ist": "asia",
    # Oceania
    "australia": "oceania", "new zealand": "oceania", "sydney": "oceania", "melbourne": "oceania", "anz": "oceania",
    # Africa
    "africa": "africa", "nigeria": "africa", "kenya": "africa", "south africa": "africa", "ghana": "africa",
    "morocco": "africa",
}

COUNTRIES = {
    "usa", "united states", "canada", "mexico", "brazil", "argentina", "colombia", "chile", "peru", "germany",
    "france", "spain", "portugal", "italy", "netherlands", "poland", "sweden", "norway", "denmark", "finland",
    "switzerland", "austria", "belgium", "ireland", "czech", "romania", "greece", "hungary", "ukraine", "estonia",
    "united kingdom", "uk", "england", "scotland", "uae", "saudi arabia", "qatar", "egypt", "turkey", "israel",
    "jordan", "bahrain", "kuwait", "oman", "pakistan", "india", "bangladesh", "sri lanka", "nepal", "philippines",
    "vietnam", "indonesia", "malaysia", "singapore", "thailand", "japan", "korea", "china", "hong kong", "taiwan",
    "australia", "new zealand", "nigeria", "kenya", "south africa", "ghana", "morocco",
}
CITY_COUNTRY = {
    "lahore": "Pakistan", "karachi": "Pakistan", "islamabad": "Pakistan", "rawalpindi": "Pakistan",
    "dubai": "UAE", "abu dhabi": "UAE", "riyadh": "Saudi Arabia", "jeddah": "Saudi Arabia", "doha": "Qatar",
    "cairo": "Egypt", "istanbul": "Turkey", "bangalore": "India", "bengaluru": "India", "london": "United Kingdom",
    "manchester": "United Kingdom", "berlin": "Germany", "munich": "Germany", "hamburg": "Germany",
    "paris": "France", "madrid": "Spain", "barcelona": "Spain", "lisbon": "Portugal", "amsterdam": "Netherlands",
    "warsaw": "Poland", "dublin": "Ireland", "toronto": "Canada", "new york": "USA", "san francisco": "USA",
    "sydney": "Australia", "melbourne": "Australia",
}
_UPPER_COUNTRIES = {"usa", "uk", "uae"}


def find_country(text: str) -> str:
    """Country named in a short text (or implied by a known city), display-cased; '' if none."""
    low = (text or "").lower()
    for c in sorted(COUNTRIES, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", low):
            return c.upper() if c in _UPPER_COUNTRIES else c.title()
    for city, country in CITY_COUNTRY.items():
        if re.search(rf"(?<![a-z]){re.escape(city)}(?![a-z])", low):
            return country
    return ""


_REGION_RE = re.compile(
    r"(?<![a-z])(" + "|".join(re.escape(k) for k in sorted(REGION_KEYWORDS, key=len, reverse=True)) + r")(?![a-z])"
)

# Regions a candidate from one region can usually work with remotely, besides "worldwide"
NEARBY: dict[str, set[str]] = {
    "asia": {"asia", "mena", "oceania"},
    "mena": {"mena", "asia", "europe", "africa"},
    "europe": {"europe", "uk", "mena"},
    "uk": {"uk", "europe"},
    "americas": {"americas", "latam"},
    "latam": {"latam", "americas"},
    "oceania": {"oceania", "asia"},
    "africa": {"africa", "europe", "mena"},
}


def detect_regions(location: str) -> set[str]:
    low = (location or "").lower().strip()
    if not low:
        return set()
    found = {REGION_KEYWORDS[m.group(1)] for m in _REGION_RE.finditer(low)}
    if len(found) > 1 and "worldwide" in found:
        # "Remote - USA" means USA, not worldwide
        found.discard("worldwide")
    if "emea" in low:
        found |= {"europe", "mena", "africa", "uk"}
    return found


def region_of_country(country_or_city: str) -> str:
    regs = detect_regions(country_or_city)
    regs.discard("worldwide")
    return next(iter(regs), "")


def parse_salary_text(s: str) -> tuple[int | None, int | None]:
    """Very small parser for strings like '$80k - $120k' or '60,000-90,000 USD'."""
    if not s:
        return None, None
    low = s.lower().replace(",", "")
    nums = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(k)?", low):
        v = float(m.group(1))
        if m.group(2):
            v *= 1000
        if v >= 1000:
            nums.append(int(v))
    if not nums:
        return None, None
    hourly = "hour" in low or "/hr" in low
    monthly = "month" in low
    mult = 2000 if hourly else 12 if monthly else 1
    lo, hi = min(nums) * mult, max(nums) * mult
    if lo > 2_000_000:
        return None, None
    return lo, hi
