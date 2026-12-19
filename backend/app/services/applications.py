"""Prepare reviewable applications and record human approval decisions.

Preparing is idempotent: the same job, profile version, and resume hash
return the existing record instead of creating a duplicate. Nothing here
submits an application; that requires an approved record.
"""

from sqlalchemy.orm import Session

from app.database.repositories.applications import ApplicationRepository
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.jobs import JobRepository, listing_from_record
from app.domain.applications import (
    Application,
    ApplicationStatus,
    approve,
    reject,
    resume_digest,
)
from app.domain.matching import match_job
from app.domain.resume_document import render_resume
from app.domain.tailoring import build_tailoring


class JobNotFoundError(LookupError):
    pass


class ProfileNotFoundError(LookupError):
    pass


class ApplicationNotFoundError(LookupError):
    pass


class ApplicationService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._applications = ApplicationRepository(session)
        self._jobs = JobRepository(session)
        self._profiles = CandidateProfileRepository(session)

    def prepare(self, job_id: int) -> Application:
        record = self._jobs.get(job_id)
        if record is None:
            raise JobNotFoundError(f"job {job_id} not found")
        profile = self._profiles.latest()
        if profile is None:
            raise ProfileNotFoundError("no candidate profile yet")

        listing = listing_from_record(record)
        match = match_job(profile, listing)
        tailoring = build_tailoring(profile, listing)
        resume = render_resume(profile, tailoring)
        digest = resume_digest(resume.markdown)

        existing = self._applications.find(
            job_id=job_id,
            profile_version=profile.profile_version,
            resume_sha256=digest,
        )
        if existing is not None:
            return existing

        return self._applications.add(
            Application(
                job_id=job_id,
                profile_version=profile.profile_version,
                company=listing.company,
                title=listing.title,
                canonical_url=str(listing.canonical_url),
                overall_score=match.overall_score,
                eligibility_status=match.eligibility.status.value,
                scoring_version=match.scoring_version,
                required_coverage=tailoring.required_coverage,
                bullets=tailoring.bullets,
                matched_requirements=tailoring.matched_requirements,
                pending_confirmation=tailoring.pending_confirmation,
                gaps=tailoring.gaps,
                warnings=tailoring.warnings,
                factuality_ok=tailoring.factuality.ok,
                resume_markdown=resume.markdown,
                resume_sha256=digest,
            )
        )

    def get(self, application_id: int) -> Application:
        application = self._applications.get(application_id)
        if application is None:
            raise ApplicationNotFoundError(f"application {application_id} not found")
        return application

    def list(
        self,
        *,
        job_id: int | None = None,
        status: ApplicationStatus | None = None,
    ) -> list[Application]:
        return self._applications.list(job_id=job_id, status=status)

    def approve(self, application_id: int, *, note: str | None = None) -> Application:
        application = self.get(application_id)
        return self._applications.save(approve(application, note=note))

    def reject(self, application_id: int, *, reason: str | None = None) -> Application:
        application = self.get(application_id)
        return self._applications.save(reject(application, reason=reason))
