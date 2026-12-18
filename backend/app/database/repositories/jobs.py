from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import JobRecord
from app.domain.job_normalization import job_fingerprint
from app.domain.jobs import (
    EmploymentType,
    JobListing,
    JobLocation,
    JobStatus,
    Seniority,
    WorkMode,
)


def job_fingerprint_for(listing: JobListing) -> str:
    return job_fingerprint(
        company=listing.company,
        title=listing.title,
        city=listing.location.city,
        country=listing.location.country,
    )


def listing_from_record(record: JobRecord) -> JobListing:
    return JobListing(
        source=record.source,
        external_id=record.external_id,
        company=record.company,
        title=record.title,
        description=record.description,
        canonical_url=record.canonical_url,
        location=JobLocation(
            country=record.country,
            city=record.city,
            work_mode=WorkMode(record.work_mode),
        ),
        employment_type=EmploymentType(record.employment_type),
        seniority=Seniority(record.seniority),
        status=JobStatus(record.status),
        published_at=record.published_at,
        first_seen_at=record.first_seen_at,
        last_seen_at=record.last_seen_at,
    )


class JobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, listing: JobListing) -> JobRecord:
        record = JobRecord(
            source=listing.source,
            external_id=listing.external_id,
            company=listing.company,
            title=listing.title,
            description=listing.description,
            canonical_url=str(listing.canonical_url),
            country=listing.location.country,
            city=listing.location.city,
            work_mode=listing.location.work_mode.value,
            employment_type=listing.employment_type.value,
            seniority=listing.seniority.value,
            status=listing.status.value,
            fingerprint=job_fingerprint_for(listing),
            published_at=listing.published_at,
            first_seen_at=listing.first_seen_at,
            last_seen_at=listing.last_seen_at,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def list(self) -> list[JobRecord]:
        return list(self._session.scalars(select(JobRecord).order_by(JobRecord.id)))

    def get(self, job_id: int) -> JobRecord | None:
        return self._session.get(JobRecord, job_id)

    def find_by_canonical_url(self, canonical_url: str) -> JobRecord | None:
        return self._session.scalars(
            select(JobRecord).where(JobRecord.canonical_url == canonical_url)
        ).first()

    def find_by_fingerprint(self, fingerprint: str) -> JobRecord | None:
        return self._session.scalars(
            select(JobRecord).where(JobRecord.fingerprint == fingerprint)
        ).first()

    def find_by_source(self, source: str, external_id: str | None) -> JobRecord | None:
        if external_id is None:
            return None
        return self._session.scalars(
            select(JobRecord).where(
                JobRecord.source == source,
                JobRecord.external_id == external_id,
            )
        ).first()
