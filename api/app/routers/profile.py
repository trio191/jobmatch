from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import Profile, User
from ..schemas import CVParseOut, ProfileIn, ProfileOut
from ..services.cv_parser import CVError, extract_text, parse_cv
from ..services.profiles import profile_completeness, refresh_embedding
from ..services.skills import canonicalize_list, suggest

router = APIRouter(prefix="/api", tags=["profile"])

MAX_UPLOAD = 5 * 1024 * 1024


def profile_out(p: Profile) -> ProfileOut:
    return ProfileOut(
        headline=p.headline,
        summary=p.summary,
        desired_titles=p.desired_titles or [],
        skills=p.skills or [],
        years_experience=p.years_experience or 0,
        location=p.location,
        country=p.country,
        remote_only=p.remote_only,
        job_types=p.job_types or [],
        min_salary=p.min_salary,
        has_cv=bool(p.cv_text),
        completeness=profile_completeness(p),
        version=p.version,
        updated_at=p.updated_at,
    )


@router.get("/profile", response_model=ProfileOut | None)
def get_profile(user: User = Depends(current_user)):
    return profile_out(user.profile) if user.profile else None


@router.put("/profile", response_model=ProfileOut)
def save_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = user.profile
    if p is None:
        p = Profile(user_id=user.id, version=0)
        db.add(p)
    p.headline = body.headline.strip()
    p.summary = body.summary.strip()
    p.desired_titles = body.desired_titles
    p.skills = canonicalize_list(body.skills)
    p.years_experience = body.years_experience
    p.location = body.location.strip()
    p.country = body.country.strip()
    p.remote_only = body.remote_only
    p.job_types = list(dict.fromkeys(body.job_types))
    p.min_salary = body.min_salary
    p.version = (p.version or 0) + 1  # new version -> old AI insights are not reused
    refresh_embedding(p)
    db.commit()
    db.refresh(p)
    return profile_out(p)


@router.post("/profile/cv", response_model=CVParseOut)
async def upload_cv(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 5 MB")
    try:
        text = extract_text(file.filename or "", data)
    except CVError as e:
        raise HTTPException(422, str(e))
    parsed = parse_cv(text)

    # Keep the CV text on the profile (used for semantic matching). Form fields are
    # returned to the frontend so the user can review them before saving.
    p = user.profile
    if p is None:
        p = Profile(user_id=user.id, version=0)
        db.add(p)
    p.cv_text = text
    if parsed.get("name") and not user.name:
        user.name = parsed["name"][:120]
    db.commit()
    return CVParseOut(**{k: v for k, v in parsed.items() if k in CVParseOut.model_fields}, chars=len(text))


@router.get("/skills/suggest", response_model=list[str])
def skills_suggest(q: str = ""):
    return suggest(q)
