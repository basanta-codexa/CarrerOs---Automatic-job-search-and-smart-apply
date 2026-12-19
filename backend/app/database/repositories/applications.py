from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ApplicationRecord
from app.domain.applications import Application, ApplicationStatus
from app.domain.tailoring import ApprovedBullet


class ApplicationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, application: Application) -> Application:
        record = _to_record(application)
        self._session.add(record)
        self._session.flush()
        return _to_domain(record)

    def save(self, application: Application) -> Application:
        if application.id is None:
            raise ValueError("cannot save an application without an id")
        record = self._session.get(ApplicationRecord, application.id)
        if record is None:
            raise ValueError(f"application {application.id} does not exist")
        self._apply(record, application)
        self._session.flush()
        return _to_domain(record)

    def get(self, application_id: int) -> Application | None:
        record = self._session.get(ApplicationRecord, application_id)
        return _to_domain(record) if record is not None else None

    def find(
        self, *, job_id: int, profile_version: int, resume_sha256: str
    ) -> Application | None:
        record = self._session.scalars(
            select(ApplicationRecord).where(
                ApplicationRecord.job_id == job_id,
                ApplicationRecord.profile_version == profile_version,
                ApplicationRecord.resume_sha256 == resume_sha256,
            )
        ).first()
        return _to_domain(record) if record is not None else None

    def list(
        self,
        *,
        job_id: int | None = None,
        status: ApplicationStatus | None = None,
    ) -> list[Application]:
        statement = select(ApplicationRecord).order_by(ApplicationRecord.id.asc())
        if job_id is not None:
            statement = statement.where(ApplicationRecord.job_id == job_id)
        if status is not None:
            statement = statement.where(ApplicationRecord.status == status.value)
        return [_to_domain(record) for record in self._session.scalars(statement)]

    def _apply(self, record: ApplicationRecord, application: Application) -> None:
        record.status = application.status.value
        record.overall_score = application.overall_score
        record.eligibility_status = application.eligibility_status
        record.scoring_version = application.scoring_version
        record.required_coverage = application.required_coverage
        record.payload_json = _payload(application)
        record.resume_markdown = application.resume_markdown
        record.resume_sha256 = application.resume_sha256
        record.created_at = application.created_at
        record.updated_at = application.updated_at
        record.approved_at = application.approved_at
        record.approved_resume_sha256 = application.approved_resume_sha256
        record.approval_note = application.approval_note
        record.rejected_at = application.rejected_at
        record.rejection_reason = application.rejection_reason
        record.submitted_at = application.submitted_at


def _payload(application: Application) -> dict[str, object]:
    return {
        "bullets": [bullet.model_dump(mode="json") for bullet in application.bullets],
        "matched_requirements": application.matched_requirements,
        "pending_confirmation": application.pending_confirmation,
        "gaps": application.gaps,
        "warnings": application.warnings,
        "factuality_ok": application.factuality_ok,
    }


def _to_record(application: Application) -> ApplicationRecord:
    return ApplicationRecord(
        job_id=application.job_id,
        profile_version=application.profile_version,
        company=application.company,
        title=application.title,
        canonical_url=application.canonical_url,
        status=application.status.value,
        overall_score=application.overall_score,
        eligibility_status=application.eligibility_status,
        scoring_version=application.scoring_version,
        required_coverage=application.required_coverage,
        payload_json=_payload(application),
        resume_markdown=application.resume_markdown,
        resume_sha256=application.resume_sha256,
        created_at=application.created_at,
        updated_at=application.updated_at,
        approved_at=application.approved_at,
        approved_resume_sha256=application.approved_resume_sha256,
        approval_note=application.approval_note,
        rejected_at=application.rejected_at,
        rejection_reason=application.rejection_reason,
        submitted_at=application.submitted_at,
    )


def _to_domain(record: ApplicationRecord) -> Application:
    payload = record.payload_json or {}
    return Application(
        id=record.id,
        job_id=record.job_id,
        profile_version=record.profile_version,
        company=record.company,
        title=record.title,
        canonical_url=record.canonical_url,
        status=ApplicationStatus(record.status),
        overall_score=record.overall_score,
        eligibility_status=record.eligibility_status,
        scoring_version=record.scoring_version,
        required_coverage=record.required_coverage,
        bullets=[
            ApprovedBullet.model_validate(item) for item in payload.get("bullets", [])
        ],
        matched_requirements=list(payload.get("matched_requirements", [])),
        pending_confirmation=list(payload.get("pending_confirmation", [])),
        gaps=list(payload.get("gaps", [])),
        warnings=list(payload.get("warnings", [])),
        factuality_ok=bool(payload.get("factuality_ok", False)),
        resume_markdown=record.resume_markdown,
        resume_sha256=record.resume_sha256,
        created_at=_as_utc(record.created_at),
        updated_at=_as_utc(record.updated_at),
        approved_at=_as_utc_optional(record.approved_at),
        approved_resume_sha256=record.approved_resume_sha256,
        approval_note=record.approval_note,
        rejected_at=_as_utc_optional(record.rejected_at),
        rejection_reason=record.rejection_reason,
        submitted_at=_as_utc_optional(record.submitted_at),
    )


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _as_utc_optional(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None
