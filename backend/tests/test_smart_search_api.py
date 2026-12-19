import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import session_scope
from app.domain.candidate import CandidateProfile, Project, Skill, VerificationStatus
from app.domain.jobs import JobListing
from app.integrations.job_sources.catalog import (
    ALL_SEGMENTS,
    SEGMENT_ALL,
    SERVICE_BASED_CATALOG,
    STARTUP_CATALOG,
    catalog_for,
)
from app.integrations.job_sources.fixture import FixtureJobSource
from app.integrations.llm.groq import GroqError
from app.main import create_app
from app.services.source_verification import SourceVerificationResult

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED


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


def _app(tmp_path, *, groq_key: str | None = None):
    kwargs: dict = {}
    if groq_key is not None:
        kwargs["groq_api_key"] = groq_key
    return create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
            **kwargs,
        )
    )


def _add_profile(app) -> int:
    with session_scope(app.state.session_factory) as session:
        saved = CandidateProfileRepository(session).save(
            CandidateProfile(
                full_name="Demo Candidate",
                experience_level="fresher",
                summary="Entry-level AI engineer focused on NLP.",
                skills=[
                    Skill(canonical_name="Python", verification_status=CONFIRMED),
                    Skill(canonical_name="PyTorch", verification_status=CONFIRMED),
                ],
                projects=[
                    Project(
                        name="RAG assistant",
                        description="Built a RAG assistant with Python and PyTorch.",
                        technologies=["Python", "PyTorch"],
                        verification_status=CONFIRMED,
                    )
                ],
            )
        )
        return saved.profile_version


def _install_fake_sources(monkeypatch, *, title: str = "AI Engineer") -> None:
    def _build(record):
        company = (record.configuration or {}).get("company_name") or record.name
        slug = record.name.replace(":", "-")
        return FixtureJobSource(
            [
                JobListing(
                    source=record.name,
                    external_id="1",
                    company=company,
                    title=title,
                    canonical_url=f"https://example.com/{slug}/1",
                )
            ],
            name=record.name,
        )

    monkeypatch.setattr("app.services.smart_search.build_source", _build)


def test_smart_search_requires_profile_when_no_titles(tmp_path, fake_probe) -> None:
    app = _app(tmp_path)
    client = TestClient(app)

    response = client.post("/api/v1/jobs/smart-search", json={})

    assert response.status_code == 404
    assert "no candidate profile" in response.json()["detail"]
    assert fake_probe == []
    assert client.get("/api/v1/job-sources").json() == []


def test_unknown_segment_returns_400(tmp_path, fake_probe) -> None:
    app = _app(tmp_path)
    _add_profile(app)
    client = TestClient(app)

    response = client.post("/api/v1/jobs/smart-search", json={"segments": ["unicorn"]})

    assert response.status_code == 400
    assert "unknown segment" in response.json()["detail"]
    assert fake_probe == []


def test_smart_search_fallback_seeds_and_searches_all_segments(
    tmp_path, fake_probe, monkeypatch
) -> None:
    app = _app(tmp_path)
    _add_profile(app)
    _install_fake_sources(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/api/v1/jobs/smart-search", json={"titles": ["AI Engineer"]}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["profile_version"] == 1
    assert body["query_source"] == "fallback"
    assert "GROQ_API_KEY" in body["query_note"]
    assert body["titles"][0] == "AI Engineer"
    assert "machine learning engineer" in body["titles"]
    assert set(body["segments"]) == set(ALL_SEGMENTS)
    total_sources = len(catalog_for(SEGMENT_ALL))
    assert body["seed_registered"] == total_sources
    assert body["seed_existing"] == 0
    assert body["seed_unverified"] == 0
    assert body["unverified_sources"] == []
    assert body["new"] == total_sources
    assert body["errors"] == 0
    assert len(body["per_source"]) == total_sources
    assert {row["segment"] for row in body["per_source"]} == set(ALL_SEGMENTS)

    stored = client.get("/api/v1/jobs").json()
    assert len(stored) == total_sources
    service_jobs = client.get(
        "/api/v1/jobs", params={"segment": "service_based"}
    ).json()
    assert len(service_jobs) == len(SERVICE_BASED_CATALOG)


def test_smart_search_uses_groq_planned_titles(
    tmp_path, fake_probe, monkeypatch
) -> None:
    app = _app(tmp_path, groq_key="gsk_test_only")
    _add_profile(app)
    _install_fake_sources(monkeypatch, title="Forward Deployed Engineer")
    calls: list[tuple[str, str]] = []

    def fake_complete_json(self, *, system, user, **kwargs):
        calls.append((self.model, user))
        return {"titles": ["Forward Deployed Engineer", "AI Engineer"]}

    monkeypatch.setattr(
        "app.integrations.llm.groq.GroqClient.complete_json", fake_complete_json
    )
    client = TestClient(app)

    response = client.post("/api/v1/jobs/smart-search", json={"segments": ["startup"]})

    assert response.status_code == 200
    body = response.json()
    assert body["query_source"] == "groq"
    assert body["query_model"] == "openai/gpt-oss-20b"
    assert body["query_note"] is None
    assert body["titles"] == ["Forward Deployed Engineer", "AI Engineer"]
    assert body["segments"] == ["startup"]
    assert body["seed_registered"] == len(STARTUP_CATALOG)
    assert body["new"] == len(STARTUP_CATALOG)
    assert len(calls) == 1
    assert "Python" in calls[0][1]
    assert "PyTorch" in calls[0][1]


def test_smart_search_groq_failure_without_titles_returns_503(
    tmp_path, fake_probe, monkeypatch
) -> None:
    app = _app(tmp_path, groq_key="gsk_test_only")
    _add_profile(app)

    def fake_complete_json(self, *, system, user, **kwargs):
        raise GroqError("HTTP 429")

    monkeypatch.setattr(
        "app.integrations.llm.groq.GroqClient.complete_json", fake_complete_json
    )
    client = TestClient(app)

    response = client.post("/api/v1/jobs/smart-search", json={})

    assert response.status_code == 503
    assert "Groq query planning failed" in response.json()["detail"]
    assert fake_probe == []
    assert client.get("/api/v1/job-sources").json() == []


def test_smart_search_groq_failure_with_titles_falls_back(
    tmp_path, fake_probe, monkeypatch
) -> None:
    app = _app(tmp_path, groq_key="gsk_test_only")
    _add_profile(app)
    _install_fake_sources(monkeypatch)

    def fake_complete_json(self, *, system, user, **kwargs):
        raise GroqError("HTTP 429")

    monkeypatch.setattr(
        "app.integrations.llm.groq.GroqClient.complete_json", fake_complete_json
    )
    client = TestClient(app)

    response = client.post(
        "/api/v1/jobs/smart-search",
        json={"titles": ["AI Engineer"], "segments": ["startup"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["query_source"] == "fallback"
    assert "Groq query planning failed" in body["query_note"]
    assert body["seed_registered"] == len(STARTUP_CATALOG)
    assert body["new"] == len(STARTUP_CATALOG)


def test_smart_search_can_skip_seeding(tmp_path, fake_probe, monkeypatch) -> None:
    app = _app(tmp_path)
    _add_profile(app)
    _install_fake_sources(monkeypatch)
    with session_scope(app.state.session_factory) as session:
        JobSourceRepository(session).add(
            name="ashby:onlyone",
            source_type="ashby",
            configuration={
                "board_name": "onlyone",
                "company_name": "Only One",
                "segment": "startup",
            },
        )
    client = TestClient(app)

    response = client.post(
        "/api/v1/jobs/smart-search",
        json={
            "titles": ["AI Engineer"],
            "segments": ["startup"],
            "seed_sources": False,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert fake_probe == []
    assert body["seed_registered"] == 0
    assert [row["source_name"] for row in body["per_source"]] == ["ashby:onlyone"]
    assert body["new"] == 1
