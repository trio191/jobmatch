"""Daily job fetch inside the API process (no separate worker needed).

Run the API with ONE worker process when the scheduler is on, otherwise each
worker would fetch on its own. On a platform with cron jobs you can instead set
SCHEDULER_ENABLED=false and run `python -m app.ingest.pipeline` from cron.
"""

import logging
import threading

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select

from .config import get_settings
from .db import SessionLocal
from .ingest.pipeline import run_ingest
from .models import Job

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    s = get_settings()
    if s.scheduler_enabled and _scheduler is None:
        _scheduler = BackgroundScheduler(timezone=s.timezone)
        _scheduler.add_job(run_ingest, CronTrigger(hour=s.ingest_hour, minute=0, timezone=s.timezone),
                           id="daily_ingest", replace_existing=True, max_instances=1, coalesce=True)
        _scheduler.start()
        log.info("Scheduler on: daily job fetch at %02d:00 %s", s.ingest_hour, s.timezone)

    if s.ingest_on_startup:
        with SessionLocal() as db:
            count = db.scalar(select(func.count(Job.id))) or 0
        if count == 0:
            log.info("No jobs yet: starting first fetch in the background")
            threading.Thread(target=run_ingest, daemon=True).start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
