from app.domain.jobs import JobListing, JobLocation, SearchQuery, WorkMode
from app.integrations.job_sources.fixture import FixtureJobSource


def _job(title: str, city: str, work_mode: WorkMode) -> JobListing:
    return JobListing(
        source="fixture",
        company="Example Co",
        title=title,
        canonical_url=f"https://example.com/jobs/{title.replace(' ', '-')}",
        location=JobLocation(city=city, country="India", work_mode=work_mode),
    )


def _source() -> FixtureJobSource:
    return FixtureJobSource(
        [
            _job("Machine Learning Engineer", "Bengaluru", WorkMode.REMOTE),
            _job("Data Scientist", "Pune", WorkMode.ONSITE),
            _job("Deep Learning Engineer", "Remote", WorkMode.REMOTE),
        ]
    )


def test_filters_by_title_substring() -> None:
    results = _source().search(SearchQuery(titles=["engineer"]))

    assert [job.title for job in results] == [
        "Machine Learning Engineer",
        "Deep Learning Engineer",
    ]


def test_remote_only_filter() -> None:
    results = _source().search(SearchQuery(titles=["engineer"], remote_only=True))

    assert [job.title for job in results] == [
        "Machine Learning Engineer",
        "Deep Learning Engineer",
    ]


def test_location_filter() -> None:
    results = _source().search(SearchQuery(titles=[""], locations=["pune"]))

    assert [job.title for job in results] == ["Data Scientist"]


def test_limit_is_respected() -> None:
    results = _source().search(SearchQuery(titles=[""], limit=2))

    assert len(results) == 2


def test_source_info_is_reported() -> None:
    assert _source().info.name == "fixture"
    assert _source().info.requires_auth is False
