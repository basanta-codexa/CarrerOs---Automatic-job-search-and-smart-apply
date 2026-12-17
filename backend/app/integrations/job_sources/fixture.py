from collections.abc import Sequence

from app.domain.jobs import JobListing, SearchQuery
from app.integrations.job_sources.base import JobSource, SourceInfo
from app.integrations.job_sources.filtering import filter_listings


class FixtureJobSource(JobSource):
    """In-memory source for tests and local end-to-end runs."""

    def __init__(self, listings: Sequence[JobListing], name: str = "fixture") -> None:
        self._listings = list(listings)
        self.info = SourceInfo(
            name=name, terms_note="deterministic local fixture source"
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        return filter_listings(self._listings, query)
