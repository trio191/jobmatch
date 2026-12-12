"""Matching engine: scores every active job against a profile, without an LLM.

Score = weighted mix of
  semantic  (embedding similarity of profile vs job)     30%
  skills    (share of the job's key skills you have)     35%
  title     (your target titles vs the job title)        20%
  experience(your years vs the job's level / min years)  15%
then multiplied by fit factors for location/remote region, job type and salary.

Speed: job embeddings live in one numpy matrix kept in memory, so the semantic
pass over tens of thousands of jobs is a single matrix-vector product. Only the
best few hundred candidates get the detailed (Python) scoring.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Job, MatchInsight, Profile, UserJob
from .embeddings import from_bytes, get_embedder, similarity_to_score
from .llm import chat, llm_enabled
from .text import LEVEL_RANGES, NEARBY, detect_regions, normalize, region_of_country

WEIGHTS = {"semantic": 0.30, "skills": 0.35, "title": 0.20, "experience": 0.15}
WEIGHTS_NO_TITLE = {"semantic": 0.40, "skills": 0.40, "experience": 0.20}

# ---------------------------------------------------------------- profile context


@dataclass
class ProfileCtx:
    skills_display: list[str]
    skills: set[str]
    title_sets: list[set[str]]
    years: float
    region: str
    city: str
    country: str
    remote_only: bool
    job_types: set[str]
    min_salary: int | None
    embedding: np.ndarray | None
    nearby: set[str] = field(default_factory=set)


def build_ctx(p: Profile) -> ProfileCtx:
    region = region_of_country(p.country) or region_of_country(p.location)
    city = normalize((p.location or "").split(",")[0])
    titles = [t for t in (p.desired_titles or []) if t]
    if not titles and p.headline:
        titles = [p.headline]
    return ProfileCtx(
        skills_display=list(p.skills or []),
        skills={s.lower() for s in (p.skills or [])},
        title_sets=[ts for ts in (title_tokens(t) for t in titles) if ts],
        years=float(p.years_experience or 0),
        region=region,
        city=city if len(city) > 2 else "",
        country=normalize(p.country),
        remote_only=bool(p.remote_only),
        job_types=set(p.job_types or []),
        min_salary=p.min_salary,
        embedding=from_bytes(p.embedding),
        nearby=NEARBY.get(region, set()),
    )


# ---------------------------------------------------------------- title similarity

_ROLE_NORMAL = [
    (re.compile(r"front[\s-]?end"), "frontend"),
    (re.compile(r"back[\s-]?end"), "backend"),
    (re.compile(r"full[\s-]?stack"), "fullstack"),
    (re.compile(r"\b(engineer|engineering|developer|programmer|coder)s?\b"), "dev"),
    (re.compile(r"\bswe\b"), "software dev"),
    (re.compile(r"\bml\b"), "machine learning"),
    (re.compile(r"\bdevops\b"), "devops"),
    (re.compile(r"\bui\s*/\s*ux\b|\bux\s*/\s*ui\b"), "ux designer"),
    (re.compile(r"\bmarketer\b"), "marketing"),
    (re.compile(r"\bseo\b"), "seo"),
]
_TITLE_STOP = set(
    "senior sr jr junior lead principal staff remote mid level i ii iii iv the and of for with in at to a an "
    "contract freelance full time part hybrid position role job wfh us eu uk m f d w x global worldwide "
    "new urgent hiring".split()
)
_GENERIC = {"dev", "manager", "specialist", "consultant", "associate", "analyst", "executive", "software", "head"}


def title_tokens(title: str) -> set[str]:
    t = (title or "").lower()
    for pat, rep in _ROLE_NORMAL:
        t = pat.sub(rep, t)
    toks = re.findall(r"[a-z0-9+#.]+", t)
    return {x.strip(".") for x in toks if x.strip(".") and x not in _TITLE_STOP}


def title_score(ctx: ProfileCtx, job_title: str) -> float | None:
    if not ctx.title_sets:
        return None
    jt = title_tokens(job_title)
    if not jt:
        return 0.0
    best = 0.0
    for ts in ctx.title_sets:
        w_total = sum(0.4 if t in _GENERIC else 1.0 for t in ts)
        w_hit = sum(0.4 if t in _GENERIC else 1.0 for t in ts & jt)
        if w_total:
            best = max(best, w_hit / w_total)
    return best


# ---------------------------------------------------------------- component scores


def skills_score(ctx: ProfileCtx, job_skills: list[str]) -> tuple[float, list[str], list[str]]:
    if not job_skills:
        return 0.5, [], []
    matched = [s for s in job_skills if s.lower() in ctx.skills]
    missing = [s for s in job_skills if s.lower() not in ctx.skills][:6]
    denom = min(len(job_skills), 8)
    return min(1.0, len(matched) / denom), matched, missing


def experience_score(ctx: ProfileCtx, level: str, min_years: float | None) -> float:
    y = ctx.years
    if min_years:
        if y >= min_years:
            return 0.75 if (level in ("intern", "junior") and y > min_years + 6) else 1.0
        return max(0.0, 1 - (min_years - y) * 0.25)
    if level in LEVEL_RANGES:
        lo, hi = LEVEL_RANGES[level]
        if lo <= y <= hi:
            return 1.0
        if y < lo:
            return max(0.0, 1 - (lo - y) * 0.25)
        return 0.7  # overqualified
    return 0.7  # unknown level


def location_score(ctx: ProfileCtx, job: Job) -> float:
    regs = {r for r in (job.region or "").split(",") if r and r != "unknown"}
    if job.remote:
        if not regs:
            return 0.75
        if "worldwide" in regs:
            return 1.0
        if not ctx.region:
            return 0.7
        if ctx.region in regs:
            return 1.0
        if regs & ctx.nearby:
            return 0.55
        return 0.15
    loc = normalize(job.location)
    if ctx.city and ctx.city in loc:
        return 1.0
    if ctx.country and ctx.country in loc:
        return 0.9
    if ctx.region and ctx.region in (regs or detect_regions(job.location)):
        return 0.45
    return 0.08 if ctx.remote_only else 0.3


def job_type_factor(ctx: ProfileCtx, job_type: str) -> float:
    if not ctx.job_types or not job_type:
        return 1.0
    return 1.0 if job_type in ctx.job_types else 0.85


def salary_factor(ctx: ProfileCtx, job: Job) -> float:
    if not ctx.min_salary or not job.salary_max:
        return 1.0
    return 1.0 if job.salary_max >= ctx.min_salary else 0.85


@dataclass
class MatchResult:
    job: Job
    score: int
    breakdown: dict
    matched_skills: list[str]
    missing_skills: list[str]


def score_job(ctx: ProfileCtx, job: Job, semantic: float) -> MatchResult:
    sk, matched, missing = skills_score(ctx, job.skills or [])
    ti = title_score(ctx, job.title)
    ex = experience_score(ctx, job.level, job.min_years)
    lo = location_score(ctx, job)
    if ti is None:
        base = WEIGHTS_NO_TITLE["semantic"] * semantic + WEIGHTS_NO_TITLE["skills"] * sk + WEIGHTS_NO_TITLE["experience"] * ex
    else:
        base = WEIGHTS["semantic"] * semantic + WEIGHTS["skills"] * sk + WEIGHTS["title"] * ti + WEIGHTS["experience"] * ex
    jt = job_type_factor(ctx, job.job_type)
    sal = salary_factor(ctx, job)
    final = base * (0.35 + 0.65 * lo) * jt * sal
    pct = int(round(100 * (max(0.0, min(1.0, final)) ** 0.8)))
    return MatchResult(
        job=job,
        score=pct,
        breakdown={
            "semantic": int(round(semantic * 100)),
            "skills": int(round(sk * 100)),
            "title": None if ti is None else int(round(ti * 100)),
            "experience": int(round(ex * 100)),
            "location": int(round(lo * 100)),
            "job_type_ok": jt == 1.0,
            "salary_ok": sal == 1.0,
        },
        matched_skills=matched,
        missing_skills=missing,
    )


# ---------------------------------------------------------------- in-memory job index


class JobIndex:
    def __init__(self, ids: np.ndarray, matrix: np.ndarray, skill_sets: list[set[str]], signature: tuple):
        self.ids = ids
        self.matrix = matrix
        self.skill_sets = skill_sets
        self.signature = signature
        self.pos = {int(j): i for i, j in enumerate(ids)}


_index: JobIndex | None = None
_index_lock = threading.Lock()


def invalidate_index() -> None:
    global _index
    with _index_lock:
        _index = None


def _signature(db: Session) -> tuple:
    row = db.execute(
        select(func.count(Job.id), func.max(Job.id), func.max(Job.fetched_at)).where(Job.is_active.is_(True))
    ).one()
    return (row[0], row[1], str(row[2]))


def get_index(db: Session) -> JobIndex:
    global _index
    sig = _signature(db)
    if _index is not None and _index.signature == sig:
        return _index
    with _index_lock:
        if _index is not None and _index.signature == sig:
            return _index
        dim = get_embedder().dim
        rows = db.execute(select(Job.id, Job.embedding, Job.skills).where(Job.is_active.is_(True))).all()
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        matrix = np.zeros((len(rows), dim), dtype=np.float32)
        skill_sets = []
        for i, (_, emb, skills) in enumerate(rows):
            v = from_bytes(emb)
            if v is not None and v.shape[0] == dim:
                matrix[i] = v
            skill_sets.append({s.lower() for s in (skills or [])})
        _index = JobIndex(ids, matrix, skill_sets, sig)
        return _index


# ---------------------------------------------------------------- ranking


@dataclass
class Filters:
    q: str = ""
    remote: bool | None = None
    days: int | None = None
    level: str = ""
    source: str = ""
    job_type: str = ""
    min_score: int = 0
    status: str = ""  # saved / applied / hidden: only those jobs
    sort: str = "match"  # match | newest


def _filtered_ids(db: Session, f: Filters) -> set[int] | None:
    conds = []
    if f.q:
        like = f"%{f.q.strip()}%"
        conds.append(or_(Job.title.ilike(like), Job.company.ilike(like), Job.description.ilike(like)))
    if f.remote is not None:
        conds.append(Job.remote.is_(f.remote))
    if f.days:
        conds.append(Job.posted_at >= datetime.now(timezone.utc) - timedelta(days=f.days))
    if f.level:
        conds.append(Job.level == f.level)
    if f.source:
        conds.append(Job.source == f.source)
    if f.job_type:
        conds.append(Job.job_type == f.job_type)
    if not conds:
        return None
    return set(db.scalars(select(Job.id).where(Job.is_active.is_(True), *conds)).all())


def statuses_for(db: Session, user_id: int, job_ids: list[int] | None = None) -> dict[int, str]:
    stmt = select(UserJob.job_id, UserJob.status).where(UserJob.user_id == user_id)
    if job_ids is not None:
        stmt = stmt.where(UserJob.job_id.in_(job_ids))
    return {jid: st for jid, st in db.execute(stmt).all()}


def semantic_for(ctx: ProfileCtx, index: JobIndex) -> np.ndarray:
    if ctx.embedding is None or ctx.embedding.shape[0] != index.matrix.shape[1] or len(index.ids) == 0:
        return np.zeros(len(index.ids), dtype=np.float32)
    return similarity_to_score(index.matrix @ ctx.embedding)


def rank_jobs(db: Session, profile: Profile, f: Filters, page: int = 1, size: int = 20) -> tuple[list[MatchResult], int]:
    s = get_settings()
    ctx = build_ctx(profile)
    index = get_index(db)
    n = len(index.ids)
    if n == 0:
        return [], 0

    mask = np.ones(n, dtype=bool)
    allowed = _filtered_ids(db, f)
    if allowed is not None:
        mask &= np.isin(index.ids, np.fromiter(allowed, dtype=np.int64, count=len(allowed)))

    user_status = statuses_for(db, profile.user_id)
    if f.status:
        wanted = [jid for jid, st in user_status.items() if st == f.status]
        mask &= np.isin(index.ids, np.array(wanted, dtype=np.int64))
    else:
        hidden = [jid for jid, st in user_status.items() if st == "hidden"]
        if hidden:
            mask &= ~np.isin(index.ids, np.array(hidden, dtype=np.int64))

    if not mask.any():
        return [], 0

    sem = semantic_for(ctx, index)
    overlap = np.fromiter((len(ss & ctx.skills) for ss in index.skill_sets), dtype=np.float32, count=n)
    pre = 0.55 * sem + 0.45 * np.minimum(overlap / 5.0, 1.0)
    pre[~mask] = -1.0
    k = min(s.match_candidate_pool, int(mask.sum()))
    top = np.argpartition(-pre, k - 1)[:k] if k < n else np.arange(n)
    top = [i for i in top if pre[i] >= 0]

    jobs = {j.id: j for j in db.scalars(select(Job).where(Job.id.in_([int(index.ids[i]) for i in top]))).all()}
    results = []
    for i in top:
        job = jobs.get(int(index.ids[i]))
        if job is None:
            continue
        r = score_job(ctx, job, float(sem[i]))
        if r.score >= f.min_score:
            results.append(r)

    if f.sort == "newest":
        results.sort(key=lambda r: (r.job.posted_at, r.score), reverse=True)
    else:
        results.sort(key=lambda r: (r.score, r.job.posted_at), reverse=True)
    total = len(results)
    start = max(0, (page - 1) * size)
    return results[start : start + size], total


def score_single(db: Session, profile: Profile, job: Job) -> MatchResult:
    ctx = build_ctx(profile)
    sem = 0.0
    v = from_bytes(job.embedding)
    if ctx.embedding is not None and v is not None and v.shape == ctx.embedding.shape:
        sem = float(similarity_to_score(np.array([float(v @ ctx.embedding)]))[0])
    return score_job(ctx, job, sem)


# ---------------------------------------------------------------- explanations


def rule_explanation(r: MatchResult, profile: Profile) -> str:
    b = r.breakdown
    parts = []
    n_job = len(r.job.skills or [])
    if r.matched_skills:
        shown = ", ".join(r.matched_skills[:4])
        parts.append(f"You have {len(r.matched_skills)} of the {n_job} key skills this role mentions ({shown}).")
    elif n_job:
        parts.append("None of the key skills in this job are on your profile yet.")
    if b.get("title") is not None and b["title"] >= 70:
        parts.append("The job title is close to what you are targeting.")
    if b["experience"] >= 90:
        parts.append(f"Your {profile.years_experience:g} years fit the seniority they want.")
    elif b["experience"] <= 50:
        parts.append("They likely expect more experience than your profile shows.")
    if b["location"] >= 95 and r.job.remote:
        parts.append("Remote and open to your region.")
    elif b["location"] <= 20:
        parts.append("Location may be a blocker: the role seems limited to another region.")
    if r.missing_skills:
        parts.append(f"To get closer, highlight or learn: {', '.join(r.missing_skills[:3])}.")
    return " ".join(parts) or "Partial match based on your profile."


def get_insight(db: Session, profile: Profile, r: MatchResult, allow_llm: bool) -> tuple[str, str]:
    cached = db.scalar(
        select(MatchInsight).where(
            MatchInsight.user_id == profile.user_id,
            MatchInsight.job_id == r.job.id,
            MatchInsight.profile_version == profile.version,
        )
    )
    if cached:
        return cached.text, "ai"
    if not (allow_llm and llm_enabled()):
        return rule_explanation(r, profile), "rules"

    job = r.job
    prompt = (
        f"Candidate: {profile.headline or ', '.join(profile.desired_titles or [])}; "
        f"{profile.years_experience:g} years experience; skills: {', '.join((profile.skills or [])[:25])}; "
        f"based in {profile.location or profile.country or 'unknown'}.\n"
        f"Job: {job.title} at {job.company} ({'remote' if job.remote else job.location}; region: {job.region}).\n"
        f"Job skills: {', '.join((job.skills or [])[:15])}.\n"
        f"Job description (excerpt): {job.description[:1500]}\n"
        f"Computed match: {r.score}%. Matched skills: {', '.join(r.matched_skills) or 'none'}. "
        f"Missing: {', '.join(r.missing_skills) or 'none'}.\n\n"
        "In at most 2 short sentences, tell the candidate why this job fits them and the single most useful "
        "thing to emphasise or fix in their application. Address them as 'you'. No preamble, no markdown."
    )
    text = chat(
        [
            {"role": "system", "content": "You are a concise, honest career coach."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=140,
        temperature=0.4,
    )
    if not text:
        return rule_explanation(r, profile), "rules"
    text = text.strip().strip('"')
    db.add(MatchInsight(user_id=profile.user_id, job_id=job.id, profile_version=profile.version, text=text))
    db.commit()
    return text, "ai"
