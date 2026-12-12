"""Ingestion pipeline: fetch -> clean -> dedupe -> extract skills/level/region -> embed -> save.

Run manually:
    python -m app.ingest.pipeline                 # all enabled sources
    python -m app.ingest.pipeline --sources remotive,jobicy
    python -m app.ingest.pipeline --sample        # load bundled sample jobs (offline demo)
    python -m app.ingest.pipeline --reembed       # recompute all embeddings (after changing model)
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal, init_db
from ..models import IngestRun, Job
from ..services.embeddings import get_embedder, job_text, to_bytes
from ..services.matching import invalidate_index
from ..services.skills import extract_skills
from ..services.text import detect_level, detect_min_years, detect_regions, fingerprint, html_to_text
from .sources import SOURCES, _dt_from_iso, _job, make_client

log = logging.getLogger(__name__)
SAMPLE_FILE = Path(__file__).with_name("sample_jobs.json")
_run_lock = threading.Lock()


def enrich(raw: dict) -> dict:
    """Turn a raw source dict into Job column values."""
    desc = html_to_text(raw.get("description_html", ""))
    title = raw["title"]
    tags = raw.get("tags") or []
    # Title and tags are short and clean, so ambiguous words count there; description uses strict mode.
    skills = extract_skills(f"{title}. {', '.join(tags)}", strict=False)
    for s in extract_skills(desc):
        if s not in skills:
            skills.append(s)
    regions = detect_regions(raw.get("location", ""))
    if raw.get("remote"):
        region = ",".join(sorted(regions)) if regions else "worldwide"
    else:
        region = ",".join(sorted(regions - {"worldwide"})) or "unknown"
    return {
        "source": raw["source"],
        "external_id": raw["external_id"][:200],
        "fingerprint": fingerprint(title, raw.get("company", "")),
        "title": title,
        "company": raw.get("company", ""),
        "location": (raw.get("location") or "")[:200],
        "remote": bool(raw.get("remote")),
        "region": region[:40],
        "job_type": raw.get("job_type", ""),
        "category": (raw.get("category") or "")[:120],
        "tags": tags,
        "description": desc,
        "url": raw.get("url", "")[:1000],
        "salary_min": raw.get("salary_min"),
        "salary_max": raw.get("salary_max"),
        "salary_text": (raw.get("salary_text") or "")[:120],
        "skills": skills[:40],
        "level": detect_level(title, desc),
        "min_years": detect_min_years(desc),
        "posted_at": raw.get("posted_at") or datetime.now(timezone.utc),
    }


def save_jobs(db: Session, raws: list[dict], stats: dict) -> list[Job]:
    """Insert new jobs, refresh existing ones, skip cross-source duplicates. Returns jobs needing embeddings.

    Existing ids and fingerprints are loaded once per batch, so a 2000-job run costs a handful of queries.
    """
    if not raws:
        return []
    now = datetime.now(timezone.utc)
    source = raws[0]["source"]
    existing = {
        ext: (jid, has_emb)
        for ext, jid, has_emb in db.execute(
            select(Job.external_id, Job.id, Job.embedding.is_not(None)).where(Job.source == source)
        ).all()
    }
    other_fps = set(
        db.scalars(select(Job.fingerprint).where(Job.is_active.is_(True), Job.source != source)).all()
    )
    to_embed: list[Job] = []
    refresh_ids: list[int] = []
    missing_emb_ids: list[int] = []
    seen_keys: set[str] = set()
    seen_fps: set[str] = set()
    for raw in raws:
        if not raw.get("title") or not raw.get("url") or not raw.get("external_id"):
            stats["skipped"] += 1
            continue
        ext = raw["external_id"][:200]
        if ext in seen_keys:
            continue
        seen_keys.add(ext)
        if ext in existing:
            jid, has_emb = existing[ext]
            refresh_ids.append(jid)
            if not has_emb:
                missing_emb_ids.append(jid)
            stats["updated"] += 1
            continue
        values = enrich(raw)
        fp = values["fingerprint"]
        if fp in seen_fps or fp in other_fps:
            stats["duplicates"] += 1
            continue
        seen_fps.add(fp)
        job = Job(**values, fetched_at=now, is_active=True)
        db.add(job)
        to_embed.append(job)
        stats["new"] += 1
    for i in range(0, len(refresh_ids), 500):
        db.execute(
            update(Job).where(Job.id.in_(refresh_ids[i : i + 500])).values(fetched_at=now, is_active=True)
        )
    if missing_emb_ids:
        to_embed.extend(db.scalars(select(Job).where(Job.id.in_(missing_emb_ids))).all())
    db.flush()
    return to_embed


def embed_jobs(db: Session, jobs: list[Job], batch: int = 128) -> None:
    if not jobs:
        return
    emb = get_embedder()
    for i in range(0, len(jobs), batch):
        chunk = jobs[i : i + batch]
        vecs = emb.embed([job_text(j.title, j.skills or [], j.tags or [], j.description or "") for j in chunk])
        for j, v in zip(chunk, vecs):
            j.embedding = to_bytes(v)
        db.commit()


def expire_old(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=get_settings().job_max_age_days)
    res = db.execute(update(Job).where(Job.is_active.is_(True), Job.posted_at < cutoff).values(is_active=False))
    return res.rowcount or 0


def run_ingest(sources: list[str] | None = None, raws_override: dict[str, list[dict]] | None = None) -> dict:
    """Fetch all sources and store jobs. Safe to call from a thread; overlapping runs are skipped."""
    if not _run_lock.acquire(blocking=False):
        log.info("Ingest already running, skipping")
        return {"status": "skipped", "reason": "already running"}
    db = SessionLocal()
    run = IngestRun(status="running", stats={})
    db.add(run)
    db.commit()
    totals = {"new": 0, "updated": 0, "duplicates": 0, "skipped": 0, "expired": 0, "sources": {}}
    try:
        names = sources or get_settings().source_list
        batches: dict[str, list[dict]] = {}
        if raws_override is not None:
            batches = raws_override
        else:
            with make_client() as client:
                for name in names:
                    fn = SOURCES.get(name)
                    if not fn:
                        totals["sources"][name] = {"error": "unknown source"}
                        continue
                    try:
                        batches[name] = fn(client)
                        log.info("Fetched %d jobs from %s", len(batches[name]), name)
                    except Exception as e:  # noqa: BLE001
                        log.warning("Source %s failed: %s", name, e)
                        totals["sources"][name] = {"error": str(e)[:200]}
        for name, raws in batches.items():
            st = {"fetched": len(raws), "new": 0, "updated": 0, "duplicates": 0, "skipped": 0}
            new_jobs = save_jobs(db, raws, st)
            db.commit()
            embed_jobs(db, new_jobs)
            totals["sources"][name] = st
            for k in ("new", "updated", "duplicates", "skipped"):
                totals[k] += st[k]
        totals["expired"] = expire_old(db)
        run.status = "done"
        run.stats = totals
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        invalidate_index()
        log.info("Ingest done: %s", {k: v for k, v in totals.items() if k != "sources"})
        return {"status": "done", **totals}
    except Exception as e:
        log.exception("Ingest failed")
        db.rollback()
        run.status = "failed"
        run.stats = {**totals, "error": str(e)[:500]}
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "failed", "error": str(e)}
    finally:
        db.close()
        _run_lock.release()


def load_sample_raws() -> list[dict]:
    data = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    out = []
    for i, j in enumerate(data):
        out.append(
            _job(
                source="sample",
                external_id=f"sample-{i + 1}",
                title=j["title"],
                company=j["company"],
                location=j["location"],
                remote=j.get("remote", True),
                job_type=j.get("job_type", "full_time"),
                category=j.get("category", ""),
                tags=j.get("tags", []),
                description_html=j["description"],
                url=j.get("url", f"https://example.com/jobs/sample-{i + 1}"),
                salary_min=j.get("salary_min"),
                salary_max=j.get("salary_max"),
                salary_text=j.get("salary_text", ""),
                posted_at=now - timedelta(days=j.get("days_ago", i % 10)) if "posted_at" not in j else _dt_from_iso(j["posted_at"]),
            )
        )
    return out


def reembed_all() -> int:
    db = SessionLocal()
    try:
        jobs = list(db.scalars(select(Job).where(Job.is_active.is_(True))).all())
        embed_jobs(db, jobs)
        from ..models import Profile
        from ..services.profiles import refresh_embedding

        for p in db.scalars(select(Profile)).all():
            refresh_embedding(p)
        db.commit()
        invalidate_index()
        return len(jobs)
    finally:
        db.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description="Fetch jobs into the JobMatch database")
    ap.add_argument("--sources", help="comma-separated, e.g. remotive,jobicy")
    ap.add_argument("--sample", action="store_true", help="load bundled sample jobs instead of fetching")
    ap.add_argument("--reembed", action="store_true", help="recompute embeddings for all jobs and profiles")
    args = ap.parse_args()
    init_db()
    if args.reembed:
        print(f"Re-embedded {reembed_all()} jobs")
        return
    if args.sample:
        result = run_ingest(raws_override={"sample": load_sample_raws()})
    else:
        srcs = [s.strip() for s in args.sources.split(",")] if args.sources else None
        result = run_ingest(srcs)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
