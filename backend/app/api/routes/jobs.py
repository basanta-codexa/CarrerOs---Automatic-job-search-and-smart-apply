from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.job_sources import JobSourceRepository
from app.database.repositories.jobs import JobRepository, listing_from_record
from app.domain.jobs import JobListing, SearchQuery
from app.domain.matching import MatchResult, match_job
from app.domain.query_expansion import expand_titles
from app.domain.resume_document import FactualityError, RenderedResume, render_resume
from app.domain.tailoring import TailoringResult, build_tailoring
from app.integrations.job_sources.factory import build_source
from app.services.discovery import DiscoveryService

router = APIRouter(prefix="/jobs", tags=["jobs"])

SessionDep = Annotated[Session, Depends(get_session)]


class DiscoverRequest(BaseModel):
    titles: list[str] = Field(min_length=1)
    locations: list[str] = Field(default_factory=list)
    remote_only: bool = False
    limit: int = Field(default=50, ge=1, le=500)
    source_names: list[str] | None = None
    segment: str | None = None


class SourceStatsOut(BaseModel):
    source_name: str
    fetched: int
    new: int
    existing: int
    duplicates_within_run: int
    error: str | None = None


class DiscoverResponse(BaseModel):
    titles: list[str]
    fetched: int
    new: int
    existing: int
    errors: int
    per_source: list[SourceStatsOut]


class StoredJob(JobListing):
    id: int
    segment: str | None = None


def _source_segments(session: Session) -> dict[str, str | None]:
    return {
        record.name: (record.configuration or {}).get("segment")
        for record in JobSourceRepository(session).list()
    }


def _stored_job(record, segments: dict[str, str | None]) -> StoredJob:
    listing = listing_from_record(record)
    return StoredJob(
        id=record.id, segment=segments.get(record.source), **listing.model_dump()
    )


@router.get("", response_model=list[StoredJob])
def list_jobs(session: SessionDep, segment: str | None = None) -> list[StoredJob]:
    segments = _source_segments(session)
    jobs = [_stored_job(record, segments) for record in JobRepository(session).list()]
    if segment is not None:
        jobs = [job for job in jobs if job.segment == segment]
    return jobs


@router.get("/{job_id}", response_model=StoredJob)
def get_job(job_id: int, session: SessionDep) -> StoredJob:
    record = JobRepository(session).get(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _stored_job(record, _source_segments(session))


@router.post("/{job_id}/match", response_model=MatchResult)
def match_stored_job(job_id: int, session: SessionDep) -> MatchResult:
    record = JobRepository(session).get(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="job not found")
    profile = CandidateProfileRepository(session).latest()
    if profile is None:
        raise HTTPException(status_code=404, detail="no candidate profile yet")
    return match_job(profile, listing_from_record(record))


class TailorResponse(BaseModel):
    tailoring: TailoringResult
    resume: RenderedResume


@router.post("/{job_id}/tailor", response_model=TailorResponse)
def tailor_job(job_id: int, session: SessionDep) -> TailorResponse:
    record = JobRepository(session).get(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="job not found")
    profile = CandidateProfileRepository(session).latest()
    if profile is None:
        raise HTTPException(status_code=404, detail="no candidate profile yet")
    tailoring = build_tailoring(profile, listing_from_record(record))
    try:
        resume = render_resume(profile, tailoring)
    except FactualityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return TailorResponse(tailoring=tailoring, resume=resume)


@router.post("/discover", response_model=DiscoverResponse)
def discover_jobs(request: DiscoverRequest, session: SessionDep) -> DiscoverResponse:
    titles = expand_titles(request.titles)
    query = SearchQuery(
        titles=titles,
        locations=request.locations,
        remote_only=request.remote_only,
        limit=request.limit,
    )

    records = JobSourceRepository(session).list(enabled_only=True)
    if request.source_names is not None:
        wanted = set(request.source_names)
        records = [record for record in records if record.name in wanted]
    if request.segment is not None:
        records = [
            record
            for record in records
            if (record.configuration or {}).get("segment") == request.segment
        ]

    sources = [
        source for record in records if (source := build_source(record)) is not None
    ]
    report = DiscoveryService(session).discover(sources, query)

    return DiscoverResponse(
        titles=titles,
        fetched=report.fetched,
        new=report.new,
        existing=report.existing,
        errors=report.errors,
        per_source=[
            SourceStatsOut(
                source_name=stats.source_name,
                fetched=stats.fetched,
                new=stats.new,
                existing=stats.existing,
                duplicates_within_run=stats.duplicates_within_run,
                error=stats.error,
            )
            for stats in report.per_source
        ],
    )
