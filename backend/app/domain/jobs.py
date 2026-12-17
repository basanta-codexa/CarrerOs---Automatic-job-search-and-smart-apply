from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
)

_NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class WorkMode(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"
    UNKNOWN = "unknown"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"
    OTHER = "other"
    UNKNOWN = "unknown"


class Seniority(StrEnum):
    ENTRY_LEVEL = "entry_level"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class JobStatus(StrEnum):
    ACTIVE = "active"
    POSSIBLY_CLOSED = "possibly_closed"
    CONFIRMED_CLOSED = "confirmed_closed"
    UNKNOWN = "unknown"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class JobLocation(BaseModel):
    country: str | None = None
    city: str | None = None
    work_mode: WorkMode = WorkMode.UNKNOWN
    eligible_countries: list[str] = Field(default_factory=list)
    work_authorization_required: bool | None = None
    sponsorship_available: bool | None = None
    timezone_restrictions: list[str] = Field(default_factory=list)


class JobListing(BaseModel):
    source: _NonEmptyStr
    external_id: str | None = None
    company: _NonEmptyStr
    title: _NonEmptyStr
    description: str = ""
    canonical_url: AnyHttpUrl
    location: JobLocation = Field(default_factory=JobLocation)
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    seniority: Seniority = Seniority.UNKNOWN
    published_at: datetime | None = None
    expires_at: datetime | None = None
    first_seen_at: datetime = Field(default_factory=_utcnow)
    last_seen_at: datetime = Field(default_factory=_utcnow)
    status: JobStatus = JobStatus.ACTIVE

    @field_validator("external_id", mode="before")
    @classmethod
    def _stringify_external_id(cls, value: object) -> object:
        if isinstance(value, (int, float)):
            return str(value)
        return value


class SearchQuery(BaseModel):
    titles: list[str] = Field(min_length=1)
    locations: list[str] = Field(default_factory=list)
    remote_only: bool = False
    limit: int = Field(default=50, ge=1, le=500)
