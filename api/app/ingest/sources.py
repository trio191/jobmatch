"""Job sources. Each source has a fetch() that calls a free public API and a
parse() that turns its raw JSON into a common dict (kept separate so parsers
can be tested offline).

All sources ask to be credited and to send applicants to the original job URL,
which the app does: every job links back to its source.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

from ..config import get_settings
from ..services.text import parse_salary_text

log = logging.getLogger(__name__)

UA = "Mozilla/5.0 (compatible; JobMatchBot/1.0; +https://github.com/trio191/jobmatch)"


def _dt_from_iso(s: str | None) -> datetime:
    if not s:
        return datetime.now(timezone.utc)
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _dt_from_epoch(v) -> datetime:
    try:
        return datetime.fromtimestamp(int(v), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return datetime.now(timezone.utc)


def normalize_job_type(raw: str | list | None) -> str:
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    t = (raw or "").lower().replace("-", "_").replace(" ", "_")
    if "intern" in t:
        return "internship"
    if "part" in t:
        return "part_time"
    if "contract" in t or "temporary" in t:
        return "contract"
    if "freelance" in t:
        return "freelance"
    if "full" in t or t in ("permanent", "berufserfahren"):
        return "full_time"
    return ""


def _job(**kw) -> dict:
    base = {
        "source": "",
        "external_id": "",
        "title": "",
        "company": "",
        "location": "",
        "remote": True,
        "job_type": "",
        "category": "",
        "tags": [],
        "description_html": "",
        "url": "",
        "salary_min": None,
        "salary_max": None,
        "salary_text": "",
        "posted_at": datetime.now(timezone.utc),
    }
    base.update(kw)
    base["title"] = (base["title"] or "").strip()[:300]
    base["company"] = (base["company"] or "").strip()[:200]
    base["tags"] = [str(t)[:60] for t in (base["tags"] or []) if t][:25]
    return base


# ---------------------------------------------------------------- Remotive


def parse_remotive(data: dict) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        salary_text = (j.get("salary") or "").strip()
        lo, hi = parse_salary_text(salary_text)
        out.append(
            _job(
                source="remotive",
                external_id=str(j.get("id")),
                title=j.get("title"),
                company=j.get("company_name"),
                location=j.get("candidate_required_location") or "Worldwide",
                remote=True,
                job_type=normalize_job_type(j.get("job_type")),
                category=j.get("category") or "",
                tags=j.get("tags") or [],
                description_html=j.get("description") or "",
                url=j.get("url") or "",
                salary_text=salary_text[:120],
                salary_min=lo,
                salary_max=hi,
                posted_at=_dt_from_iso(j.get("publication_date")),
            )
        )
    return out


def fetch_remotive(client: httpx.Client) -> list[dict]:
    # Remotive asks for at most a few requests per day; one call returns all current jobs.
    r = client.get("https://remotive.com/api/remote-jobs")
    r.raise_for_status()
    return parse_remotive(r.json())


# ---------------------------------------------------------------- Arbeitnow


def parse_arbeitnow(data: dict) -> list[dict]:
    out = []
    for j in data.get("data", []):
        loc = j.get("location") or ""
        remote = bool(j.get("remote"))
        out.append(
            _job(
                source="arbeitnow",
                external_id=str(j.get("slug")),
                title=j.get("title"),
                company=j.get("company_name"),
                location=loc if loc else ("Remote" if remote else ""),
                remote=remote,
                job_type=normalize_job_type(j.get("job_types")),
                tags=j.get("tags") or [],
                description_html=j.get("description") or "",
                url=j.get("url") or "",
                posted_at=_dt_from_epoch(j.get("created_at")),
            )
        )
    return out


def fetch_arbeitnow(client: httpx.Client) -> list[dict]:
    jobs: list[dict] = []
    for page in range(1, get_settings().arbeitnow_pages + 1):
        r = client.get("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
        if r.status_code != 200:
            break
        data = r.json()
        batch = parse_arbeitnow(data)
        if not batch:
            break
        jobs.extend(batch)
        if not (data.get("links") or {}).get("next"):
            break
    return jobs


# ---------------------------------------------------------------- Remote OK


def parse_remoteok(data: list) -> list[dict]:
    out = []
    for j in data:
        if not isinstance(j, dict) or not j.get("id") or not j.get("position"):
            continue  # first element is the legal notice
        smin, smax = j.get("salary_min") or None, j.get("salary_max") or None
        out.append(
            _job(
                source="remoteok",
                external_id=str(j.get("id")),
                title=j.get("position"),
                company=j.get("company"),
                location=j.get("location") or "Worldwide",
                remote=True,
                tags=j.get("tags") or [],
                description_html=j.get("description") or "",
                url=j.get("url") or j.get("apply_url") or "",
                salary_min=int(smin) if smin else None,
                salary_max=int(smax) if smax else None,
                salary_text=f"${int(smin):,} - ${int(smax):,}" if smin and smax else "",
                posted_at=_dt_from_iso(j.get("date")) if j.get("date") else _dt_from_epoch(j.get("epoch")),
            )
        )
    return out


def fetch_remoteok(client: httpx.Client) -> list[dict]:
    r = client.get("https://remoteok.com/api")
    r.raise_for_status()
    return parse_remoteok(r.json())


# ---------------------------------------------------------------- Jobicy


def parse_jobicy(data: dict) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        smin, smax = j.get("salaryMin"), j.get("salaryMax")
        cur = j.get("salaryCurrency") or ""
        period = (j.get("salaryPeriod") or "yearly").lower()
        mult = 12 if period.startswith("month") else 2000 if period.startswith("hour") else 1
        salary_text = f"{int(smin):,} - {int(smax):,} {cur} / {period}" if smin and smax else ""
        industry = j.get("jobIndustry") or []
        out.append(
            _job(
                source="jobicy",
                external_id=str(j.get("id")),
                title=j.get("jobTitle"),
                company=j.get("companyName"),
                location=j.get("jobGeo") or "Anywhere",
                remote=True,
                job_type=normalize_job_type(j.get("jobType")),
                category=industry[0] if isinstance(industry, list) and industry else str(industry or ""),
                tags=industry if isinstance(industry, list) else [],
                description_html=j.get("jobDescription") or j.get("jobExcerpt") or "",
                url=j.get("url") or "",
                salary_min=int(float(smin)) * mult if smin and cur.upper() == "USD" else None,
                salary_max=int(float(smax)) * mult if smax and cur.upper() == "USD" else None,
                salary_text=salary_text,
                posted_at=_dt_from_iso(j.get("pubDate")),
            )
        )
    return out


def fetch_jobicy(client: httpx.Client) -> list[dict]:
    r = client.get("https://jobicy.com/api/v2/remote-jobs", params={"count": 100})
    r.raise_for_status()
    return parse_jobicy(r.json())


SOURCES: dict[str, Callable[[httpx.Client], list[dict]]] = {
    "remotive": fetch_remotive,
    "arbeitnow": fetch_arbeitnow,
    "remoteok": fetch_remoteok,
    "jobicy": fetch_jobicy,
}

SOURCE_LABELS = {
    "remotive": "Remotive",
    "arbeitnow": "Arbeitnow",
    "remoteok": "Remote OK",
    "jobicy": "Jobicy",
    "sample": "Sample data",
}


def make_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": UA, "Accept": "application/json"},
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
    )
