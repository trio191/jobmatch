"""Profile helpers shared by the API and the ingest CLI."""

from ..models import Profile
from .embeddings import get_embedder, profile_text, to_bytes


def refresh_embedding(p: Profile) -> None:
    text = profile_text(p.headline or "", p.desired_titles or [], p.skills or [], p.summary or "", p.cv_text or "")
    if len(text.strip(". ,")) < 5:
        p.embedding = None
        return
    p.embedding = to_bytes(get_embedder().embed([text])[0])


def profile_completeness(p: Profile | None) -> int:
    if p is None:
        return 0
    checks = [
        bool(p.headline),
        bool(p.desired_titles),
        len(p.skills or []) >= 3,
        p.years_experience is not None and p.years_experience > 0,
        bool(p.location or p.country),
        bool(p.summary or p.cv_text),
        bool(p.job_types),
    ]
    return int(round(100 * sum(checks) / len(checks)))
