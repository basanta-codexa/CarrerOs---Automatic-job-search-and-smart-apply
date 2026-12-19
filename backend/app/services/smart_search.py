"""Automated multi-segment search: seed catalogs, plan with Groq, discover."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import Settings
from app.database.models import JobSourceRecord
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.job_sources import JobSourceRepository
from app.domain.jobs import SearchQuery
from app.integrations.job_sources.base import JobSource
from app.integrations.job_sources.catalog import ALL_SEGMENTS, catalog_for
from app.integrations.job_sources.factory import build_source
from app.services.discovery import DiscoveryReport, DiscoveryService
from app.services.query_planner import (
    JsonCompletionClient,
    QueryPlanningError,
    SearchPlan,
    plan_search_titles,
)
from app.services.source_seeding import SeedOutcome, seed_catalog


class UnknownSegmentError(ValueError):
    pass


class MissingProfileError(LookupError):
    pass


@dataclass(frozen=True)
class SmartSearchResult:
    profile_version: int | None
    plan: SearchPlan
    segments: tuple[str, ...]
    seeds: tuple[SeedOutcome, ...]
    discovery: DiscoveryReport
    source_segments: dict[str, str | None]


def resolve_segments(segments: Sequence[str] | None) -> tuple[str, ...]:
    if not segments:
        return ALL_SEGMENTS
    resolved: list[str] = []
    for segment in segments:
        if segment not in ALL_SEGMENTS:
            raise UnknownSegmentError(
                f"unknown segment {segment!r}; expected one of "
                f"{', '.join(ALL_SEGMENTS)}"
            )
        if segment not in resolved:
            resolved.append(segment)
    return tuple(resolved)


class SmartSearchService:
    """Runs the end-to-end automated search for selected company segments.

    Steps: resolve latest profile, plan search titles with Groq (fallback to
    deterministic expansion when requested titles exist), seed missing catalog
    sources with live verification, then discover across matching sources.
    """

    def __init__(
        self,
        session: Session,
        settings: Settings,
        *,
        client: JsonCompletionClient | None = None,
        source_builder: Callable[[JobSourceRecord], JobSource | None] | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._client = client
        self._source_builder = source_builder or build_source

    def run(
        self,
        *,
        titles: Sequence[str] = (),
        locations: Sequence[str] = (),
        remote_only: bool = False,
        limit: int = 50,
        segments: Sequence[str] | None = None,
        seed_sources: bool = True,
    ) -> SmartSearchResult:
        selected = resolve_segments(segments)
        profile = CandidateProfileRepository(self._session).latest()
        if profile is None and not titles:
            raise MissingProfileError(
                "no candidate profile yet; upload/confirm a profile or pass titles"
            )
        plan = plan_search_titles(
            profile,
            settings=self._settings,
            requested_titles=titles,
            segments=selected,
            client=self._client,
        )
        if not plan.titles:
            raise QueryPlanningError(
                "no search titles planned; configure GROQ_API_KEY or pass titles"
            )

        seed_outcomes: tuple[SeedOutcome, ...] = ()
        if seed_sources:
            entries = tuple(
                entry for segment in selected for entry in catalog_for(segment)
            )
            seed_outcomes = tuple(seed_catalog(self._session, entries))

        records = JobSourceRepository(self._session).list(enabled_only=True)
        records = [
            record
            for record in records
            if (record.configuration or {}).get("segment") in selected
        ]
        sources = []
        source_segments: dict[str, str | None] = {}
        for record in records:
            source = self._source_builder(record)
            if source is None:
                continue
            sources.append(source)
            source_segments[source.info.name] = (record.configuration or {}).get(
                "segment"
            )

        query = SearchQuery(
            titles=list(plan.titles),
            locations=list(locations),
            remote_only=remote_only,
            limit=limit,
        )
        report = DiscoveryService(self._session).discover(sources, query)
        return SmartSearchResult(
            profile_version=profile.profile_version if profile else None,
            plan=plan,
            segments=selected,
            seeds=seed_outcomes,
            discovery=report,
            source_segments=source_segments,
        )
