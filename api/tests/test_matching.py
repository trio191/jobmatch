from app.db import SessionLocal
from app.models import Job, Profile
from app.services.matching import Filters, build_ctx, location_score, rank_jobs, score_single, title_score
from app.services.profiles import refresh_embedding


def _profile(**kw):
    p = Profile(user_id=999, headline="Full Stack Developer | AI Integration",
                desired_titles=["Full Stack Developer", "AI Engineer"],
                skills=["Python", "FastAPI", "Next.js", "React", "Node.js", "LLMs", "Prompt Engineering", "PostgreSQL"],
                years_experience=3, location="Islamabad", country="Pakistan", remote_only=True,
                job_types=["full_time", "contract"], summary="", cv_text="", version=1)
    for k, v in kw.items():
        setattr(p, k, v)
    refresh_embedding(p)
    return p


def test_title_score_normalises_roles():
    ctx = build_ctx(_profile())
    assert title_score(ctx, "Senior Full-Stack Engineer") > 0.9
    assert title_score(ctx, "Digital Marketing Specialist") < 0.2


def test_ai_dev_ranks_ai_jobs_on_top(client):
    db = SessionLocal()
    results, total = rank_jobs(db, _profile(), Filters(), 1, 5)
    assert total > 0
    top_titles = [r.job.title for r in results]
    assert any("AI" in t or "LLM" in t or "Full Stack" in t for t in top_titles[:3]), top_titles
    assert all(0 <= r.score <= 100 for r in results)
    db.close()


def test_region_restricted_job_scores_lower(client):
    db = SessionLocal()
    p = _profile()
    ctx = build_ctx(p)
    us_only = db.query(Job).filter(Job.title == "Backend Engineer (Python)").one()
    worldwide = db.query(Job).filter(Job.title == "AI Integration Engineer").one()
    assert location_score(ctx, us_only) < 0.3
    assert location_score(ctx, worldwide) == 1.0
    assert score_single(db, p, us_only).score < score_single(db, p, worldwide).score
    db.close()


def test_onsite_job_in_own_city(client):
    db = SessionLocal()
    p = _profile(location="Lahore", remote_only=False, desired_titles=["Laravel Developer"], skills=["PHP", "Laravel", "MySQL"])
    job = db.query(Job).filter(Job.title == "Laravel Developer").one()
    r = score_single(db, p, job)
    assert r.breakdown["location"] == 100
    assert r.score >= 70, r
    db.close()


def test_filters_and_marketing_profile(client):
    db = SessionLocal()
    p = _profile(headline="Digital Marketer", desired_titles=["Digital Marketing Specialist", "SEO Specialist"],
                 skills=["SEO", "Meta Ads", "Google Ads", "Content Marketing", "Google Analytics", "Copywriting"])
    results, _ = rank_jobs(db, p, Filters(), 1, 3)
    assert results[0].job.title in ("Digital Marketing Specialist", "SEO Content Writer"), [r.job.title for r in results]
    results, total = rank_jobs(db, p, Filters(q="Shopify"), 1, 10)
    assert total == 1 and results[0].job.title == "Shopify Developer"
    db.close()
