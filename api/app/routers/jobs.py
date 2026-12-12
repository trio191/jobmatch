from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import admin_user, current_user
from ..config import get_settings
from ..db import get_db
from ..ingest.pipeline import load_sample_raws, run_ingest
from ..ingest.sources import SOURCE_LABELS
from ..models import IngestRun, Job, User, UserJob
from ..schemas import ensure_utc, InsightOut, JobBrief, JobDetail, MatchList, MatchOut, StatsOut, StatusIn
from ..services.embeddings import get_embedder
from ..services.llm import llm_enabled
from ..services.matching import Filters, MatchResult, get_insight, rank_jobs, score_single, statuses_for

router = APIRouter(prefix="/api", tags=["jobs"])


def job_brief(j: Job) -> JobBrief:
    return JobBrief(
        id=j.id,
        title=j.title,
        company=j.company,
        location=j.location,
        remote=j.remote,
        region=j.region,
        job_type=j.job_type,
        level=j.level,
        salary_text=j.salary_text,
        salary_min=j.salary_min,
        salary_max=j.salary_max,
        source=j.source,
        source_label=SOURCE_LABELS.get(j.source, j.source.title()),
        url=j.url,
        posted_at=j.posted_at,
        skills=j.skills or [],
    )


def match_out(r: MatchResult, status: str | None) -> MatchOut:
    return MatchOut(
        job=job_brief(r.job),
        score=r.score,
        breakdown=r.breakdown,
        matched_skills=r.matched_skills,
        missing_skills=r.missing_skills,
        status=status,
    )


def _profile_ready(user: User) -> bool:
    p = user.profile
    return bool(p and p.embedding and (p.skills or p.desired_titles))


@router.get("/matches", response_model=MatchList)
def list_matches(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    q: str = "",
    remote: bool | None = None,
    days: int | None = Query(None, ge=1, le=60),
    level: str = "",
    source: str = "",
    job_type: str = "",
    min_score: int = Query(0, ge=0, le=100),
    status: str = Query("", pattern="^(|saved|applied|hidden)$"),
    sort: str = Query("match", pattern="^(match|newest)$"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    total_active = db.scalar(select(func.count(Job.id)).where(Job.is_active.is_(True))) or 0
    if not _profile_ready(user):
        return MatchList(items=[], total=0, page=page, size=size, total_active_jobs=total_active, profile_ready=False)
    f = Filters(q=q, remote=remote, days=days, level=level, source=source, job_type=job_type,
                min_score=min_score, status=status, sort=sort)
    results, total = rank_jobs(db, user.profile, f, page, size)
    st = statuses_for(db, user.id, [r.job.id for r in results])
    return MatchList(
        items=[match_out(r, st.get(r.job.id)) for r in results],
        total=total,
        page=page,
        size=size,
        total_active_jobs=total_active,
        profile_ready=True,
    )


@router.get("/matches/insights", response_model=list[InsightOut])
def top_insights(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """AI explanations for the user's top N jobs only. Cached per profile version, so the LLM
    is called at most N times per profile change, no matter how many jobs exist."""
    if not _profile_ready(user):
        return []
    n = get_settings().insights_top_n
    results, _ = rank_jobs(db, user.profile, Filters(), 1, n)
    out = []
    for r in results:
        text, src = get_insight(db, user.profile, r, allow_llm=True)
        out.append(InsightOut(job_id=r.job.id, title=r.job.title, company=r.job.company, score=r.score,
                              insight=text, insight_source=src))
    return out


@router.get("/jobs/{job_id}", response_model=JobDetail)
def job_detail(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if not _profile_ready(user):
        raise HTTPException(409, "Complete your profile first")
    r = score_single(db, user.profile, job)
    # Detail pages never call the LLM by themselves: they reuse a cached AI insight if one exists,
    # otherwise show the free rule-based explanation.
    text, src = get_insight(db, user.profile, r, allow_llm=False)
    st = statuses_for(db, user.id, [job.id]).get(job.id)
    base = match_out(r, st)
    return JobDetail(
        **base.model_dump(),
        description=job.description,
        category=job.category,
        tags=job.tags or [],
        insight=text,
        insight_source=src,
    )


@router.post("/jobs/{job_id}/status")
def set_status(job_id: int, body: StatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found")
    row = db.scalar(select(UserJob).where(UserJob.user_id == user.id, UserJob.job_id == job_id))
    if body.status == "none":
        if row:
            db.delete(row)
    elif row:
        row.status = body.status
    else:
        db.add(UserJob(user_id=user.id, job_id=job_id, status=body.status))
    db.commit()
    return {"ok": True, "status": None if body.status == "none" else body.status}


@router.get("/stats", response_model=StatsOut)
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    by_source = dict(
        db.execute(select(Job.source, func.count(Job.id)).where(Job.is_active.is_(True)).group_by(Job.source)).all()
    )
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    new_24h = db.scalar(select(func.count(Job.id)).where(Job.is_active.is_(True), Job.fetched_at >= since)) or 0
    last = db.scalar(select(IngestRun).order_by(IngestRun.id.desc()).limit(1))
    mine = dict(
        db.execute(select(UserJob.status, func.count(UserJob.id)).where(UserJob.user_id == user.id).group_by(UserJob.status)).all()
    )
    return StatsOut(
        total_active=sum(by_source.values()),
        by_source={SOURCE_LABELS.get(k, k): v for k, v in by_source.items()},
        new_last_24h=new_24h,
        last_run=(
            {"status": last.status, "started_at": ensure_utc(last.started_at), "finished_at": ensure_utc(last.finished_at),
             "new": (last.stats or {}).get("new"), "error": (last.stats or {}).get("error")}
            if last else None
        ),
        llm_enabled=llm_enabled(),
        embedding_backend=get_embedder().name,
        my_saved=mine.get("saved", 0),
        my_applied=mine.get("applied", 0),
    )


@router.post("/admin/ingest", status_code=202)
def trigger_ingest(background: BackgroundTasks, sample: bool = False, _: User = Depends(admin_user)):
    if sample:
        background.add_task(run_ingest, None, {"sample": load_sample_raws()})
    else:
        background.add_task(run_ingest)
    return {"ok": True, "message": "Job fetch started. Refresh in a minute."}
