import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.database.repositories.job_sources import JobSourceRepository
from app.database.repositories.jobs import JobRepository, job_fingerprint_for
from app.domain.job_dedupe import dedupe_listings
from app.domain.job_normalization import canonicalize_url
from app.domain.jobs import JobListing, JobStatus, SearchQuery
from app.integrations.job_sources.base import JobSource

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceDiscoveryStats:
    source_name: str
    fetched: int = 0
    new: int = 0
    existing: int = 0
    duplicates_within_run: int = 0
    error: str | None = None


@dataclass(frozen=True)
class DiscoveryReport:
    query_titles: tuple[str, ...]
    per_source: tuple[SourceDiscoveryStats, ...] = field(default_factory=tuple)

    @property
    def fetched(self) -> int:
        return sum(stats.fetched for stats in self.per_source)

    @property
    def new(self) -> int:
        return sum(stats.new for stats in self.per_source)

    @property
    def existing(self) -> int:
        return sum(stats.existing for stats in self.per_source)

    @property
    def errors(self) -> int:
        return sum(1 for stats in self.per_source if stats.error)


class DiscoveryService:
    """Runs job sources, dedupes against the database, and stores new jobs.

    One source failing never stops the others: the failure is recorded in the
    report and in the source registry, then discovery continues.
    """

    def __init__(
        self,
        session: Session,
        *,
        registry: JobSourceRepository | None = None,
    ) -> None:
        self._session = session
        self._jobs = JobRepository(session)
        self._registry = registry or JobSourceRepository(session)

    def discover(
        self, sources: Iterable[JobSource], query: SearchQuery
    ) -> DiscoveryReport:
        stats: list[SourceDiscoveryStats] = []
        for source in sources:
            stats.append(self._discover_from(source, query))
        return DiscoveryReport(
            query_titles=tuple(query.titles), per_source=tuple(stats)
        )

    def _discover_from(
        self, source: JobSource, query: SearchQuery
    ) -> SourceDiscoveryStats:
        name = source.info.name
        try:
            listings = source.search(query)
        except Exception as exc:  # keep other sources running
            logger.warning("job source %s failed: %s", name, exc)
            self._registry.record_error(name, str(exc))
            return SourceDiscoveryStats(source_name=name, error=str(exc))

        unique, duplicates = dedupe_listings(listings)
        new_count = 0
        existing_count = 0
        now = datetime.now(UTC)
        for listing in unique:
            if self._store(listing, now=now) == "new":
                new_count += 1
            else:
                existing_count += 1
        self._session.flush()
        self._registry.record_success(name, fetched_count=len(listings))
        return SourceDiscoveryStats(
            source_name=name,
            fetched=len(listings),
            new=new_count,
            existing=existing_count,
            duplicates_within_run=len(duplicates),
        )

    def _store(self, listing: JobListing, *, now: datetime) -> str:
        existing = self._find_existing(listing)
        if existing is None:
            self._jobs.add(listing)
            return "new"
        existing.last_seen_at = now
        existing.status = JobStatus.ACTIVE.value
        self._session.flush()
        return "existing"

    def _find_existing(self, listing: JobListing):
        by_source = self._jobs.find_by_source(listing.source, listing.external_id)
        if by_source is not None:
            return by_source
        by_url = self._jobs.find_by_canonical_url(
            canonicalize_url(str(listing.canonical_url))
        )
        if by_url is not None:
            return by_url
        return self._jobs.find_by_fingerprint(job_fingerprint_for(listing))
