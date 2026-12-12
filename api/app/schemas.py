"""Request / response models."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator


def ensure_utc(d: datetime | None) -> datetime | None:
    """SQLite drops timezone info; mark naive datetimes as UTC so browsers show correct times."""
    if d is not None and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


UTCDatetime = Annotated[datetime, AfterValidator(ensure_utc)]

JobTypeLit = Literal["full_time", "part_time", "contract", "freelance", "internship"]


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    is_admin: bool = False
    has_profile: bool = False


class TokenOut(BaseModel):
    token: str
    user: UserOut


class ProfileIn(BaseModel):
    headline: str = Field(default="", max_length=200)
    summary: str = Field(default="", max_length=3000)
    desired_titles: list[str] = Field(default_factory=list, max_length=6)
    skills: list[str] = Field(default_factory=list, max_length=60)
    years_experience: float = Field(default=0, ge=0, le=50)
    location: str = Field(default="", max_length=120)
    country: str = Field(default="", max_length=80)
    remote_only: bool = True
    job_types: list[JobTypeLit] = Field(default_factory=list)
    min_salary: int | None = Field(default=None, ge=0, le=2_000_000)

    @field_validator("desired_titles", "skills")
    @classmethod
    def strip_items(cls, v: list[str]) -> list[str]:
        return [x.strip()[:80] for x in v if x and x.strip()]


class ProfileOut(ProfileIn):
    has_cv: bool = False
    completeness: int = 0
    version: int = 1
    updated_at: UTCDatetime | None = None


class CVParseOut(BaseModel):
    parsed_with: str
    name: str = ""
    headline: str = ""
    summary: str = ""
    desired_titles: list[str] = []
    skills: list[str] = []
    years_experience: float = 0
    location: str = ""
    country: str = ""
    chars: int = 0


class JobBrief(BaseModel):
    id: int
    title: str
    company: str
    location: str
    remote: bool
    region: str
    job_type: str
    level: str
    salary_text: str
    salary_min: int | None
    salary_max: int | None
    source: str
    source_label: str
    url: str
    posted_at: UTCDatetime
    skills: list[str]


class Breakdown(BaseModel):
    semantic: int
    skills: int
    title: int | None
    experience: int
    location: int
    job_type_ok: bool
    salary_ok: bool


class MatchOut(BaseModel):
    job: JobBrief
    score: int
    breakdown: Breakdown
    matched_skills: list[str]
    missing_skills: list[str]
    status: str | None = None


class MatchList(BaseModel):
    items: list[MatchOut]
    total: int
    page: int
    size: int
    total_active_jobs: int
    profile_ready: bool


class JobDetail(MatchOut):
    description: str
    category: str
    tags: list[str]
    insight: str
    insight_source: Literal["ai", "rules"]


class InsightOut(BaseModel):
    job_id: int
    title: str
    company: str
    score: int
    insight: str
    insight_source: Literal["ai", "rules"]


class StatusIn(BaseModel):
    status: Literal["saved", "applied", "hidden", "none"]


class StatsOut(BaseModel):
    total_active: int
    by_source: dict[str, int]
    new_last_24h: int
    last_run: dict | None
    llm_enabled: bool
    embedding_backend: str
    my_saved: int = 0
    my_applied: int = 0
