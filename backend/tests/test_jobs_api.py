from fastapi.testclient import TestClient

from app.config import Settings
from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import session_scope
from app.domain.jobs import JobListing, SearchQuery
from app.integrations.job_sources.fixture import FixtureJobSource
from app.main import create_app
from app.services.discovery import DiscoveryService


def _make_app(tmp_path):
    return create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
        )
    )


def _listing() -> JobListing:
    return JobListing(
        source="fixture",
        external_id="1",
        company="Example Co",
        title="Machine Learning Engineer",
        canonical_url="https://example.com/jobs/1",
    )


def _seeded_client(tmp_path) -> TestClient:
    app = _make_app(tmp_path)
    factory = app.state.session_factory
    with session_scope(factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")
        DiscoveryService(session).discover(
            [FixtureJobSource([_listing()])],
            SearchQuery(titles=[""]),
        )
    return TestClient(app)


def test_list_and_get_jobs(tmp_path) -> None:
    client = _seeded_client(tmp_path)

    listing = client.get("/api/v1/jobs")
    assert listing.status_code == 200
    assert [job["title"] for job in listing.json()] == ["Machine Learning Engineer"]
    assert [job["id"] for job in listing.json()] == [1]

    detail = client.get("/api/v1/jobs/1")
    assert detail.status_code == 200
    assert detail.json()["id"] == 1
    assert detail.json()["company"] == "Example Co"

    assert client.get("/api/v1/jobs/999").status_code == 404


def test_jobs_empty_initially(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    assert client.get("/api/v1/jobs").json() == []


def test_discover_with_no_known_sources_returns_empty_report(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post("/api/v1/jobs/discover", json={"titles": ["AI/ML Engineer"]})

    assert response.status_code == 200
    body = response.json()
    assert body["fetched"] == 0
    assert body["per_source"] == []
    assert "machine learning engineer" in body["titles"]


def test_discover_unknown_source_type_skipped(tmp_path) -> None:
    app = _make_app(tmp_path)
    with session_scope(app.state.session_factory) as session:
        JobSourceRepository(session).add(
            name="custom:thing", source_type="unknown_type"
        )
    client = TestClient(app)

    response = client.post("/api/v1/jobs/discover", json={"titles": ["ML Engineer"]})

    assert response.status_code == 200
    assert response.json()["per_source"] == []


def test_match_job_endpoint(tmp_path) -> None:
    from app.database.repositories.candidate_profiles import (
        CandidateProfileRepository,
    )
    from app.domain.candidate import (
        CandidateProfile,
        Skill,
        VerificationStatus,
    )

    app = _make_app(tmp_path)
    with session_scope(app.state.session_factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")
        DiscoveryService(session).discover(
            [FixtureJobSource([_listing()])],
            SearchQuery(titles=[""]),
        )
        CandidateProfileRepository(session).save(
            CandidateProfile(
                full_name="Basanta",
                skills=[
                    Skill(
                        canonical_name="Python",
                        verification_status=VerificationStatus.CANDIDATE_CONFIRMED,
                    )
                ],
            )
        )
    client = TestClient(app)

    response = client.post("/api/v1/jobs/1/match")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Machine Learning Engineer"
    assert body["scoring_version"] == "matching-v1"
    assert body["overall_score"] >= 0
    assert "explanation" in body


def test_match_job_endpoint_404s(tmp_path) -> None:
    client = _seeded_client(tmp_path)

    # Seeded client has a job but no profile.
    assert client.post("/api/v1/jobs/1/match").status_code == 404
    assert client.post("/api/v1/jobs/999/match").status_code == 404


def test_tailor_endpoint_returns_resume_and_factuality(tmp_path) -> None:
    from app.database.repositories.candidate_profiles import (
        CandidateProfileRepository,
    )
    from app.domain.candidate import (
        CandidateProfile,
        Project,
        Skill,
        VerificationStatus,
    )

    confirmed = VerificationStatus.CANDIDATE_CONFIRMED
    app = _make_app(tmp_path)
    with session_scope(app.state.session_factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")
        DiscoveryService(session).discover(
            [FixtureJobSource([_listing()])],
            SearchQuery(titles=[""]),
        )
        CandidateProfileRepository(session).save(
            CandidateProfile(
                full_name="Basanta Example",
                email="basanta@example.com",
                skills=[Skill(canonical_name="Python", verification_status=confirmed)],
                projects=[
                    Project(
                        name="Image classifier",
                        description="Built a CNN with 92% accuracy.",
                        technologies=["Python", "PyTorch"],
                        verification_status=confirmed,
                    )
                ],
            )
        )
    client = TestClient(app)

    response = client.post("/api/v1/jobs/1/tailor")

    assert response.status_code == 200
    body = response.json()
    assert body["tailoring"]["factuality"]["ok"] is True
    assert body["resume"]["company"] == "Example Co"
    markdown = body["resume"]["markdown"]
    assert markdown.startswith("# Basanta Example")
    assert "- Built a CNN with 92% accuracy." in markdown
    assert "### Image classifier" in markdown


def test_tailor_endpoint_404s_without_profile_or_job(tmp_path) -> None:
    client = _seeded_client(tmp_path)

    assert client.post("/api/v1/jobs/1/tailor").status_code == 404
    assert client.post("/api/v1/jobs/999/tailor").status_code == 404
