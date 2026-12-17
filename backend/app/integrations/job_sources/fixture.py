from collections.abc import Sequence

from app.domain.jobs import JobListing, SearchQuery, WorkMode
from app.integrations.job_sources.base import JobSource, SourceInfo


class FixtureJobSource(JobSource):
    """In-memory source for tests and local end-to-end runs."""

    def __init__(self, listings: Sequence[JobListing], name: str = "fixture") -> None:
        self._listings = list(listings)
        self.info = SourceInfo(
            name=name, terms_note="deterministic local fixture source"
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        matches: list[JobListing] = []
        for listing in self._listings:
            if not any(
                title.lower() in listing.title.lower() for title in query.titles
            ):
                continue
            if query.remote_only and listing.location.work_mode != WorkMode.REMOTE:
                continue
            if query.locations and not _location_matches(listing, query.locations):
                continue
            matches.append(listing)
            if len(matches) >= query.limit:
                break
        return matches


def _location_matches(listing: JobListing, locations: list[str]) -> bool:
    haystack = " ".join(
        part for part in (listing.location.city, listing.location.country) if part
    ).lower()
    return any(location.lower() in haystack for location in locations)
