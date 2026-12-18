"""Hard-constraint eligibility, evaluated before any relevance scoring.

Outcomes: eligible / ineligible / needs_review. A hard ineligibility is
never hidden by a high skill score later.
"""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.candidate import CandidateProfile
from app.domain.jobs import JobListing, JobStatus, Seniority, WorkMode
from app.domain.requirements import ExtractedRequirements


class EligibilityStatus(StrEnum):
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    NEEDS_REVIEW = "needs_review"


class EligibilityIssue(BaseModel):
    code: str
    message: str
    blocking: bool = False


class EligibilityResult(BaseModel):
    status: EligibilityStatus = EligibilityStatus.ELIGIBLE
    issues: list[EligibilityIssue] = Field(default_factory=list)

    @property
    def is_blocked(self) -> bool:
        return self.status == EligibilityStatus.INELIGIBLE


_ENTRY_MARKERS = ("fresher", "entry", "junior", "student", "graduate", "intern")
_SENIOR_MARKERS = ("senior", "lead", "principal", "staff", "architect")


def candidate_level(profile: CandidateProfile) -> Seniority:
    raw = (profile.experience_level or "").lower()
    if any(marker in raw for marker in _ENTRY_MARKERS):
        return Seniority.ENTRY_LEVEL
    if any(marker in raw for marker in _SENIOR_MARKERS):
        return Seniority.SENIOR
    if profile.experiences:
        return Seniority.MID
    return Seniority.UNKNOWN


def evaluate_eligibility(
    profile: CandidateProfile,
    listing: JobListing,
    extracted: ExtractedRequirements | None = None,
) -> EligibilityResult:
    issues: list[EligibilityIssue] = []

    if listing.status == JobStatus.CONFIRMED_CLOSED:
        issues.append(
            EligibilityIssue(
                code="listing_closed",
                message="This listing is confirmed closed.",
                blocking=True,
            )
        )

    issues.extend(_seniority_issues(profile, listing, extracted))
    issues.extend(_location_issues(profile, listing))
    if listing.location.work_authorization_required:
        issues.append(
            EligibilityIssue(
                code="work_authorization_unknown",
                message=(
                    "The listing mentions work authorization requirements; "
                    "confirm you are eligible to work in the job country."
                ),
            )
        )

    if any(issue.blocking for issue in issues):
        status = EligibilityStatus.INELIGIBLE
    elif issues:
        status = EligibilityStatus.NEEDS_REVIEW
    else:
        status = EligibilityStatus.ELIGIBLE
    return EligibilityResult(status=status, issues=issues)


def _seniority_issues(
    profile: CandidateProfile,
    listing: JobListing,
    extracted: ExtractedRequirements | None = None,
) -> list[EligibilityIssue]:
    job_level = listing.seniority
    if extracted is not None and extracted.seniority != Seniority.UNKNOWN:
        job_level = extracted.seniority
    if job_level == Seniority.UNKNOWN:
        return []
    level = candidate_level(profile)
    job_is_senior = job_level in (Seniority.SENIOR, Seniority.LEAD)
    if job_is_senior and level == Seniority.ENTRY_LEVEL:
        return [
            EligibilityIssue(
                code="seniority_mismatch",
                message=(
                    "This is a senior-level role and your profile is entry-level."
                ),
                blocking=True,
            )
        ]
    if job_is_senior and level == Seniority.UNKNOWN:
        return [
            EligibilityIssue(
                code="seniority_unknown",
                message=(
                    "This is a senior-level role and your experience level "
                    "is not set; confirm it fits."
                ),
            )
        ]
    return []


def _location_issues(
    profile: CandidateProfile, listing: JobListing
) -> list[EligibilityIssue]:
    location = listing.location
    candidate_location = (profile.location or "").lower()
    eligible = [country.lower() for country in location.eligible_countries]

    if location.work_mode == WorkMode.REMOTE and eligible:
        if not candidate_location:
            return [
                EligibilityIssue(
                    code="eligible_countries_unknown",
                    message=(
                        "Remote role restricted to "
                        f"{', '.join(location.eligible_countries)}; "
                        "your location is not set."
                    ),
                )
            ]
        if not any(country in candidate_location for country in eligible):
            return [
                EligibilityIssue(
                    code="country_not_eligible",
                    message=(
                        "Remote role is only open to applicants in "
                        f"{', '.join(location.eligible_countries)}."
                    ),
                    blocking=True,
                )
            ]
        return []

    if location.work_mode in (WorkMode.ONSITE, WorkMode.HYBRID):
        job_country = (location.country or "").lower()
        job_city = (location.city or "").lower()
        if candidate_location and job_country:
            if (
                job_country not in candidate_location
                and job_city not in candidate_location
            ):
                return [
                    EligibilityIssue(
                        code="relocation_unknown",
                        message=(
                            "Role is based in "
                            f"{location.city or location.country}; confirm "
                            "relocation or remote exceptions."
                        ),
                    )
                ]
    return []
