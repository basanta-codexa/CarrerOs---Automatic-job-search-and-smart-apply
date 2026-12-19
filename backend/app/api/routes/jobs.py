from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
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
from app.services.query_planner import QueryPlanningError
from app.services.smart_search import (
    MissingProfileError,
    SmartSearchService,
    UnknownSegmentError,
)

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


class SmartSearchRequest(BaseModel):
    titles: list[str] | None = None
    locations: list[str] = Field(default_factory=list)
    remote_only: bool = False
    limit: int = Field(default=50, ge=1, le=500)
    segments: list[str] | None = None
    seed_sources: bool = True


class SeedOutcomeOut(BaseModel):
    name: str
    source_type: str
    status: str
    sample_title: str | None = None
    error: str | None = None


class SmartSourceStatsOut(BaseModel):
    source_name: str
    segment: str | None = None
    fetched: int
    new: int
    existing: int
    duplicates_within_run: int
    error: str | None = None


class SmartSearchResponse(BaseModel):
    profile_version: int | None
    query_source: str
    query_model: str | None = None
    query_note: str | None = None
    titles: list[str]
    segments: list[str]
    seed_registered: int
    seed_existing: int
    seed_unverified: int
    unverified_sources: list[SeedOutcomeOut]
    fetched: int
    new: int
    existing: int
    errors: int
    per_source: list[SmartSourceStatsOut]


@router.post("/smart-search", response_model=SmartSearchResponse)
def smart_search_jobs(
    request: SmartSearchRequest,
    http_request: Request,
    session: SessionDep,
) -> SmartSearchResponse:
    settings = http_request.app.state.settings
    service = SmartSearchService(session, settings)
    try:
        result = service.run(
            titles=request.titles or (),
            locations=request.locations,
            remote_only=request.remote_only,
            limit=request.limit,
            segments=request.segments,
            seed_sources=request.seed_sources,
        )
    except UnknownSegmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MissingProfileError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPlanningError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    report = result.discovery
    seeds = result.seeds
    unverified = [outcome for outcome in seeds if outcome.status == "unverified"]
    return SmartSearchResponse(
        profile_version=result.profile_version,
        query_source=result.plan.source,
        query_model=result.plan.model,
        query_note=result.plan.note,
        titles=list(result.plan.titles),
        segments=list(result.segments),
        seed_registered=sum(o.status == "registered" for o in seeds),
        seed_existing=sum(o.status == "exists" for o in seeds),
        seed_unverified=len(unverified),
        unverified_sources=[
            SeedOutcomeOut(
                name=outcome.name,
                source_type=outcome.source_type,
                status=outcome.status.value,
                sample_title=outcome.sample_title,
                error=outcome.error,
            )
            for outcome in unverified
        ],
        fetched=report.fetched,
        new=report.new,
        existing=report.existing,
        errors=report.errors,
        per_source=[
            SmartSourceStatsOut(
                source_name=stats.source_name,
                segment=result.source_segments.get(stats.source_name),
                fetched=stats.fetched,
                new=stats.new,
                existing=stats.existing,
                duplicates_within_run=stats.duplicates_within_run,
                error=stats.error,
            )
            for stats in report.per_source
        ],
    )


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
