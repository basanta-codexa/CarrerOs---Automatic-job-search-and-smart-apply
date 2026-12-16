from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

_NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class VerificationStatus(StrEnum):
    EXTRACTED_UNREVIEWED = "extracted_unreviewed"
    CANDIDATE_CONFIRMED = "candidate_confirmed"
    CANDIDATE_CORRECTED = "candidate_corrected"
    SOURCE_VERIFIED = "source_verified"
    REJECTED = "rejected"


class _DateRange(BaseModel):
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _check_date_order(self) -> Self:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class Skill(BaseModel):
    canonical_name: _NonEmptyStr
    category: str | None = None
    proficiency: Literal["beginner", "intermediate", "advanced", "expert"] | None = None
    verification_status: VerificationStatus = VerificationStatus.EXTRACTED_UNREVIEWED


class Project(_DateRange):
    name: _NonEmptyStr
    description: str = ""
    contribution: str | None = None
    technologies: list[str] = Field(default_factory=list)
    results: str | None = None
    repository_url: AnyHttpUrl | None = None
    verification_status: VerificationStatus = VerificationStatus.EXTRACTED_UNREVIEWED

    @field_validator("technologies", mode="before")
    @classmethod
    def _clean_technologies(cls, value: object) -> object:
        if not isinstance(value, (list, tuple)):
            return value
        return [
            item.strip() for item in value if isinstance(item, str) and item.strip()
        ]


class Education(_DateRange):
    institution: _NonEmptyStr
    degree: _NonEmptyStr
    field_of_study: str | None = None
    graduation_status: str | None = None
    grade: str | None = None
    verification_status: VerificationStatus = VerificationStatus.EXTRACTED_UNREVIEWED


class Experience(_DateRange):
    organization: _NonEmptyStr
    role: _NonEmptyStr
    employment_type: str | None = None
    description: str = ""
    verification_status: VerificationStatus = VerificationStatus.EXTRACTED_UNREVIEWED


class EvidenceRecord(BaseModel):
    claim: _NonEmptyStr
    claim_type: _NonEmptyStr
    source_type: _NonEmptyStr
    source_id: str | None = None
    verification_status: VerificationStatus = VerificationStatus.EXTRACTED_UNREVIEWED
    confidence: float = Field(ge=0.0, le=1.0)


class CandidateProfile(BaseModel):
    full_name: _NonEmptyStr
    email: EmailStr | None = None
    phone: str | None = None
    location: str | None = None
    summary: str | None = None
    experience_level: str | None = None
    professional_links: list[AnyHttpUrl] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    experiences: list[Experience] = Field(default_factory=list)
    evidence_records: list[EvidenceRecord] = Field(default_factory=list)
    profile_version: int = Field(default=1, ge=1)
