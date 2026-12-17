from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.domain.jobs import JobListing, SearchQuery


class JobSourceError(RuntimeError):
    """Base error for job source integrations."""


class JobSourceFetchError(JobSourceError):
    """The source could not be reached or returned an error response."""


class JobSourceParseError(JobSourceError):
    """The source response did not match the expected format."""


@dataclass(frozen=True)
class SourceInfo:
    name: str
    requires_auth: bool = False
    rate_limit_per_minute: int | None = None
    supports_pagination: bool = False
    terms_note: str | None = None


class JobSource(ABC):
    """Common interface every job source integration implements."""

    info: SourceInfo

    @abstractmethod
    def search(self, query: SearchQuery) -> list[JobListing]:
        """Return listings matching the query."""
