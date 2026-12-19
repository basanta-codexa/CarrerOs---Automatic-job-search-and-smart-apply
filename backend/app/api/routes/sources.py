from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.database.models import JobSourceRecord
from app.database.repositories.job_sources import JobSourceRepository
from app.integrations.job_sources.catalog import SEGMENT_STARTUP, catalog_for
from app.services.source_seeding import seed_catalog

router = APIRouter(prefix="/job-sources", tags=["job-sources"])

SessionDep = Annotated[Session, Depends(get_session)]


class JobSourceOut(BaseModel):
    id: int
    name: str
    source_type: str
    company_name: str | None = None
    segment: str | None = None
    enabled: bool
    terms_note: str | None = None
    last_successful_sync_at: datetime | None = None
    last_error: str | None = None
    last_discovered_count: int | None = None


class SeedRequest(BaseModel):
    segment: str = Field(default=SEGMENT_STARTUP, min_length=1)


class SeedOutcomeOut(BaseModel):
    name: str
    source_type: str
    status: str
    sample_title: str | None = None
    error: str | None = None


class SeedResponse(BaseModel):
    segment: str
    registered: int
    existing: int
    unverified: int
    outcomes: list[SeedOutcomeOut]


def _source_out(record: JobSourceRecord) -> JobSourceOut:
    config = record.configuration or {}
    return JobSourceOut(
        id=record.id,
        name=record.name,
        source_type=record.source_type,
        company_name=config.get("company_name"),
        segment=config.get("segment"),
        enabled=record.enabled,
        terms_note=record.terms_note,
        last_successful_sync_at=record.last_successful_sync_at,
        last_error=record.last_error,
        last_discovered_count=record.last_discovered_count,
    )


@router.get("", response_model=list[JobSourceOut])
def list_job_sources(session: SessionDep) -> list[JobSourceOut]:
    return [_source_out(record) for record in JobSourceRepository(session).list()]


@router.post("/seed", response_model=SeedResponse)
def seed_job_sources(request: SeedRequest, session: SessionDep) -> SeedResponse:
    try:
        entries = catalog_for(request.segment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    outcomes = seed_catalog(session, entries, verify=True)
    return SeedResponse(
        segment=request.segment,
        registered=sum(o.status == "registered" for o in outcomes),
        existing=sum(o.status == "exists" for o in outcomes),
        unverified=sum(o.status == "unverified" for o in outcomes),
        outcomes=[
            SeedOutcomeOut(
                name=outcome.name,
                source_type=outcome.source_type,
                status=outcome.status.value,
                sample_title=outcome.sample_title,
                error=outcome.error,
            )
            for outcome in outcomes
        ],
    )
