import pytest

from app.domain.jobs import JobListing, SearchQuery
from app.integrations.job_sources.base import (
    JobSource,
    JobSourceFetchError,
    JobSourceParseError,
    SourceInfo,
)


def test_job_source_is_abstract() -> None:
    with pytest.raises(TypeError):
        JobSource()  # type: ignore[abstract]


def test_source_errors_share_a_base() -> None:
    assert issubclass(JobSourceFetchError, RuntimeError)
    assert issubclass(JobSourceParseError, RuntimeError)
    assert not issubclass(JobSourceFetchError, JobSourceParseError)


def test_concrete_source_implements_search() -> None:
    class EmptySource(JobSource):
        info = SourceInfo(name="empty", rate_limit_per_minute=10)

        def search(self, query: SearchQuery) -> list[JobListing]:
            return []

    source = EmptySource()

    assert source.search(SearchQuery(titles=["ML Engineer"])) == []
    assert source.info.name == "empty"
    assert source.info.requires_auth is False
    assert source.info.supports_pagination is False
