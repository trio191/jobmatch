"""Read a CV (PDF, DOCX or TXT) and turn it into profile fields.

With a Groq key the LLM reads the CV once (one call per upload). Without it,
a rule-based parser fills what it can: skills, years, title, location.
"""

import io
import re
from datetime import date

from .llm import chat_json, llm_enabled
from .skills import canonicalize_list, extract_skills
from .text import find_country

MAX_CV_CHARS = 15000


class CVError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf") or data[:4] == b"%PDF":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:10])
        except Exception as e:  # noqa: BLE001
            raise CVError(f"Could not read this PDF: {e}") from e
    elif name.endswith(".docx"):
        from docx import Document

        try:
            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(parts)
        except Exception as e:  # noqa: BLE001
            raise CVError(f"Could not read this Word file: {e}") from e
    elif name.endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="ignore")
    else:
        raise CVError("Please upload a PDF, DOCX or TXT file.")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if len(text) < 40:
        raise CVError("No readable text found. If your CV is a scanned image, export it as a text PDF.")
    return text[:MAX_CV_CHARS]


_TITLE_WORDS = re.compile(
    r"\b(developer|engineer|designer|manager|marketer|analyst|specialist|consultant|architect|scientist|"
    r"strategist|writer|editor|administrator|lead|director|founder|intern|executive|officer|programmer|"
    r"freelancer|coordinator|associate)\b",
    re.I,
)
_MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_RANGE = re.compile(
    rf"(?:({_MONTHS})\s*)?((?:19|20)\d{{2}})\s*(?:-|–|—|to|till|until)\s*"
    rf"(?:({_MONTHS})\s*)?((?:19|20)\d{{2}}|present|current|now|ongoing|date)",
    re.I,
)
_EDU_HINT = re.compile(r"\b(bachelor|master|bs|bsc|bscs|ms|msc|mba|phd|university|college|school|degree|matric|intermediate|fsc|a levels|o levels)\b", re.I)


def _month(name: str | None) -> int | None:
    if not name:
        return None
    return _MONTH_NAMES.index(name[:3].lower()) + 1


def _years_from_ranges(text: str) -> float:
    """Merge date ranges found in work-experience lines into total years (month precision)."""
    today = date.today()
    now = today.year + today.month / 12
    intervals = []
    for line in text.splitlines():
        if _EDU_HINT.search(line):
            continue
        for m in _RANGE.finditer(line):
            sm, sy, em, ey = m.group(1), int(m.group(2)), m.group(3), m.group(4).lower()
            start = sy + ((_month(sm) or 1) - 1) / 12
            if not ey[:1].isdigit():
                end = now
            else:
                end = int(ey) + ((_month(em) / 12) if em else 0)
            if 1970 <= start < end <= now + 1 / 12 and end - start <= 40:
                intervals.append((start, end))
    if not intervals:
        return 0.0
    intervals.sort()
    total, (cur_s, cur_e) = 0.0, intervals[0]
    for s, e in intervals[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return round(min(total, 40), 1)


def _rule_based(text: str) -> dict:
    lines = [l.strip(" •|-\t") for l in text.splitlines() if l.strip()]
    head = lines[:15]

    name = ""
    if lines:
        first = re.sub(r"[^A-Za-z .'-]", "", lines[0]).strip()
        if 1 <= len(first.split()) <= 4 and len(first) <= 40:
            name = first.title() if first.isupper() else first

    headline = ""
    for l in head[1:] if name else head:
        if _TITLE_WORDS.search(l) and len(l) <= 90 and "@" not in l:
            headline = l
            break

    years = 0.0
    m = re.search(r"(\d{1,2})\+?\s*(?:years?|yrs?)\s*(?:of)?\s*(?:professional\s+|industry\s+|work\s+|hands-on\s+)?experience", text, re.I)
    if m:
        years = float(m.group(1))
    years = max(years, _years_from_ranges(text))

    location, country = "", ""
    for l in head:
        if "@" in l and len(l) > 60:
            continue
        c = find_country(l)
        if c:
            # keep only the place part of lines like "Islamabad, Pakistan | email | phone"
            place = re.split(r"[|•]", l)[0].strip()
            # city = the part before the first comma, unless that part is the country itself
            first = place.split(",")[0].strip()
            location = first if first and first.lower() != c.lower() and len(first) <= 60 else ""
            country = c
            break

    titles = []
    if headline:
        t = re.split(r"[|,/•–-]", headline)[0].strip()
        if t:
            titles.append(t[:80])

    skills = extract_skills(text, limit=30)
    return {
        "name": name,
        "headline": headline[:200],
        "summary": "",
        "desired_titles": titles,
        "skills": skills,
        "years_experience": years,
        "location": location,
        "country": country,
    }


_PROMPT = """You extract structured data from a CV. Return ONLY a JSON object with these keys:
"name" (string), "headline" (short professional headline, max 12 words),
"summary" (2-3 sentence professional summary in third person, no fluff),
"desired_titles" (array of 1-4 job titles this person fits best, most relevant first),
"skills" (array of up to 30 concrete skills/tools/technologies, short names, most important first),
"years_experience" (number, total professional experience in years, excluding education),
"location" (city, country if present else ""), "country" (country name if present else "").
Do not invent anything that is not supported by the CV."""


def parse_cv(text: str) -> dict:
    base = _rule_based(text)
    if llm_enabled():
        data = chat_json(
            [
                {"role": "system", "content": _PROMPT},
                {"role": "user", "content": text[:12000]},
            ]
        )
        if data:
            merged = dict(base)
            for key in ("name", "headline", "summary", "location", "country"):
                v = data.get(key)
                if isinstance(v, str) and v.strip():
                    merged[key] = v.strip()[:500]
            if isinstance(data.get("desired_titles"), list) and data["desired_titles"]:
                merged["desired_titles"] = [str(t)[:80] for t in data["desired_titles"]][:4]
            if isinstance(data.get("skills"), list) and data["skills"]:
                llm_skills = canonicalize_list([str(s) for s in data["skills"]])
                merged["skills"] = canonicalize_list(llm_skills + base["skills"])[:30]
            try:
                y = float(data.get("years_experience") or 0)
                if 0 <= y <= 50:
                    merged["years_experience"] = round(y, 1)
            except (TypeError, ValueError):
                pass
            merged["parsed_with"] = "llm"
            return merged
    base["parsed_with"] = "rules"
    return base
