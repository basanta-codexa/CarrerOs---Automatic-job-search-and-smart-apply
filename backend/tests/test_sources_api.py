import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import session_scope
from app.domain.jobs import JobListing
from app.integrations.job_sources.catalog import (
    ALL_SEGMENTS,
    SEGMENT_ALL,
    STARTUP_CATALOG,
    catalog_for,
)
from app.main import create_app
from app.services.source_verification import SourceVerificationResult


def _app(tmp_path):
    return create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
        )
    )


@pytest.fixture
def fake_probe(monkeypatch):
    calls: list[str] = []

    def _verify(*, name, source_type, configuration, builder=None):
        calls.append(name)
        return SourceVerificationResult(
            ok=True,
            source_name=name,
            fetched_count=1,
            sample_title="AI Engineer",
        )

    monkeypatch.setattr("app.services.source_seeding.verify_source", _verify)
    return calls


def test_list_sources_empty_initially(tmp_path) -> None:
    client = TestClient(_app(tmp_path))

    response = client.get("/api/v1/job-sources")

    assert response.status_code == 200
    assert response.json() == []


def test_seed_registers_verified_catalog_sources(tmp_path, fake_probe) -> None:
    app = _app(tmp_path)
    client = TestClient(app)

    response = client.post("/api/v1/job-sources/seed", json={"segment": "startup"})

    assert response.status_code == 200
    body = response.json()
    assert body["segment"] == "startup"
    assert body["registered"] == len(STARTUP_CATALOG)
    assert body["existing"] == 0
    assert body["unverified"] == 0
    assert len(fake_probe) == len(STARTUP_CATALOG)
    assert all(o["status"] == "registered" for o in body["outcomes"])
    assert all(o["sample_title"] == "AI Engineer" for o in body["outcomes"])

    listed = client.get("/api/v1/job-sources").json()
    assert len(listed) == len(STARTUP_CATALOG)
    assert all(source["segment"] == "startup" for source in listed)
    assert all(source["company_name"] for source in listed)
    with session_scope(app.state.session_factory) as session:
        repo = JobSourceRepository(session)
        record = repo.get_by_name("ashby:supabase")
        assert record is not None
        assert record.configuration["segment"] == "startup"
        assert record.configuration["company_name"] == "Supabase"


def test_default_seed_registers_all_catalog_segments(tmp_path, fake_probe) -> None:
    app = _app(tmp_path)
    client = TestClient(app)

    response = client.post("/api/v1/job-sources/seed", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["segment"] == SEGMENT_ALL
    assert body["registered"] == len(catalog_for(SEGMENT_ALL))
    assert body["unverified"] == 0
    listed = client.get("/api/v1/job-sources").json()
    assert {source["segment"] for source in listed} == set(ALL_SEGMENTS)
    assert len(listed) == len(catalog_for(SEGMENT_ALL))
    with session_scope(app.state.session_factory) as session:
        repo = JobSourceRepository(session)
        endava = repo.get_by_name("smartrecruiters:endava")
        assert endava is not None
        assert endava.configuration["company"] == "endava"
        assert endava.configuration["segment"] == "service_based"
        notion = repo.get_by_name("ashby:notion")
        assert notion is not None
        assert notion.configuration["segment"] == "mnc"


def test_reseeding_skips_existing_sources(tmp_path, fake_probe) -> None:
    client = TestClient(_app(tmp_path))
    first = client.post("/api/v1/job-sources/seed", json={}).json()
    calls_before = len(fake_probe)

    second = client.post("/api/v1/job-sources/seed", json={"segment": "startup"})

    assert first["registered"] == len(catalog_for(SEGMENT_ALL))
    assert second.status_code == 200
    body = second.json()
    assert body["registered"] == 0
    assert body["existing"] == len(STARTUP_CATALOG)
    assert len(fake_probe) == calls_before


def test_unverified_sources_are_reported_not_registered(tmp_path, monkeypatch) -> None:
    def _verify(*, name, source_type, configuration, builder=None):
        if name == "ashby:supabase":
            return SourceVerificationResult(
                ok=False, source_name=name, error="HTTP 404"
            )
        return SourceVerificationResult(
            ok=True, source_name=name, fetched_count=1, sample_title="AI Engineer"
        )

    monkeypatch.setattr("app.services.source_seeding.verify_source", _verify)
    app = _app(tmp_path)
    client = TestClient(app)

    body = client.post("/api/v1/job-sources/seed", json={}).json()

    assert body["unverified"] == 1
    assert body["registered"] == len(catalog_for(SEGMENT_ALL)) - 1
    failed = [o for o in body["outcomes"] if o["status"] == "unverified"]
    assert failed == [
        {
            "name": "ashby:supabase",
            "source_type": "ashby",
            "status": "unverified",
            "sample_title": None,
            "error": "HTTP 404",
        }
    ]
    with session_scope(app.state.session_factory) as session:
        assert JobSourceRepository(session).get_by_name("ashby:supabase") is None


def test_unknown_segment_returns_400(tmp_path, fake_probe) -> None:
    client = TestClient(_app(tmp_path))

    response = client.post("/api/v1/job-sources/seed", json={"segment": "unicorn"})

    assert response.status_code == 400
    assert "unknown catalog segment" in response.json()["detail"]
    assert fake_probe == []


def _job(source: str, external_id: str, company: str, title: str) -> JobListing:
    return JobListing(
        source=source,
        external_id=external_id,
        company=company,
        title=title,
        canonical_url=f"https://example.com/{external_id}",
    )


def test_jobs_can_be_filtered_by_source_segment(tmp_path) -> None:
    from app.database.repositories.jobs import JobRepository

    app = _app(tmp_path)
    with session_scope(app.state.session_factory) as session:
        sources = JobSourceRepository(session)
        sources.add(
            name="greenhouse:bigco",
            source_type="greenhouse",
            configuration={"board_token": "bigco", "segment": "top_company"},
        )
        sources.add(
            name="ashby:tiny",
            source_type="ashby",
            configuration={
                "board_name": "tiny",
                "company_name": "Tiny AI",
                "segment": "startup",
            },
        )
        repo = JobRepository(session)
        repo.add(_job("greenhouse:bigco", "1", "BigCo", "AI Engineer"))
        repo.add(_job("ashby:tiny", "2", "Tiny AI", "Applied AI Engineer"))
    client = TestClient(app)

    all_jobs = client.get("/api/v1/jobs").json()
    startup_jobs = client.get("/api/v1/jobs", params={"segment": "startup"}).json()
    top_jobs = client.get("/api/v1/jobs", params={"segment": "top_company"}).json()

    assert {job["company"]: job["segment"] for job in all_jobs} == {
        "BigCo": "top_company",
        "Tiny AI": "startup",
    }
    assert [job["company"] for job in startup_jobs] == ["Tiny AI"]
    assert [job["company"] for job in top_jobs] == ["BigCo"]
    startup_id = startup_jobs[0]["id"]
    assert client.get(f"/api/v1/jobs/{startup_id}").json()["segment"] == "startup"
    assert client.get("/api/v1/jobs/1").json()["segment"] == "top_company"


def test_discover_filters_sources_by_segment(tmp_path, monkeypatch) -> None:
    from app.integrations.job_sources.fixture import FixtureJobSource

    app = _app(tmp_path)
    with session_scope(app.state.session_factory) as session:
        sources = JobSourceRepository(session)
        sources.add(
            name="greenhouse:bigco",
            source_type="greenhouse",
            configuration={"board_token": "bigco"},
        )
        sources.add(
            name="ashby:tiny",
            source_type="ashby",
            configuration={"board_name": "tiny", "segment": "startup"},
        )

    built: list[str] = []

    def _build(record):
        built.append(record.name)
        return FixtureJobSource(
            [
                _job(
                    record.name,
                    f"{record.name}-1",
                    record.configuration.get("company_name", record.name),
                    "AI Engineer",
                )
            ]
        )

    monkeypatch.setattr("app.api.routes.jobs.build_source", _build)
    client = TestClient(app)

    response = client.post(
        "/api/v1/jobs/discover",
        json={"titles": ["AI Engineer"], "segment": "startup"},
    )

    assert response.status_code == 200
    assert built == ["ashby:tiny"]
    names = [stat["source_name"] for stat in response.json()["per_source"]]
    assert names == ["fixture"]
    assert response.json()["new"] == 1
    stored = client.get("/api/v1/jobs", params={"segment": "startup"}).json()
    assert [job["company"] for job in stored] == ["ashby:tiny"]
