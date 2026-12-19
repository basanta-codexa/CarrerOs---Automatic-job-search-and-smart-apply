from fastapi.testclient import TestClient

from app.config import Settings
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import session_scope
from app.domain.candidate import (
    CandidateProfile,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.jobs import JobListing, SearchQuery
from app.integrations.job_sources.fixture import FixtureJobSource
from app.main import create_app
from app.services.discovery import DiscoveryService

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED


def _app(tmp_path, *, with_profile: bool = True):
    app = create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
        )
    )
    with session_scope(app.state.session_factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")
        DiscoveryService(session).discover(
            [
                FixtureJobSource(
                    [
                        JobListing(
                            source="fixture",
                            external_id="1",
                            company="Example Co",
                            title="AI Engineer",
                            description=(
                                "Requirements: Python, PyTorch. Preferred: Docker."
                            ),
                            canonical_url="https://example.com/jobs/1",
                        )
                    ]
                )
            ],
            SearchQuery(titles=[""]),
        )
        if with_profile:
            CandidateProfileRepository(session).save(
                CandidateProfile(
                    full_name="Basanta Example",
                    skills=[
                        Skill(canonical_name="Python", verification_status=CONFIRMED)
                    ],
                    projects=[
                        Project(
                            name="Image classifier",
                            description="Built a CNN with 92% accuracy.",
                            technologies=["Python", "PyTorch"],
                            verification_status=CONFIRMED,
                        )
                    ],
                )
            )
    return app


def test_prepare_application_returns_reviewable_record(tmp_path) -> None:
    client = TestClient(_app(tmp_path))

    response = client.post("/api/v1/applications", json={"job_id": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready_for_review"
    assert body["company"] == "Example Co"
    assert body["title"] == "AI Engineer"
    assert body["factuality_ok"] is True
    assert body["bullets"]
    assert body["approved_at"] is None
    assert body["resume_sha256"]
    assert "# Basanta Example" in body["resume_markdown"]
    assert "- Built a CNN with 92% accuracy." in body["resume_markdown"]


def test_prepare_is_idempotent_for_same_content(tmp_path) -> None:
    client = TestClient(_app(tmp_path))

    first = client.post("/api/v1/applications", json={"job_id": 1}).json()
    second = client.post("/api/v1/applications", json={"job_id": 1}).json()

    assert first["id"] == second["id"]
    assert len(client.get("/api/v1/applications").json()) == 1


def test_profile_update_produces_new_application_version(tmp_path) -> None:
    app = _app(tmp_path)
    client = TestClient(app)
    first = client.post("/api/v1/applications", json={"job_id": 1}).json()

    with session_scope(app.state.session_factory) as session:
        CandidateProfileRepository(session).save(
            CandidateProfile(
                full_name="Basanta Example",
                skills=[Skill(canonical_name="Python", verification_status=CONFIRMED)],
                projects=[
                    Project(
                        name="Image classifier",
                        description="Built a CNN with 94% accuracy.",
                        technologies=["Python", "PyTorch"],
                        verification_status=CONFIRMED,
                    )
                ],
            )
        )
    second = client.post("/api/v1/applications", json={"job_id": 1}).json()

    assert second["id"] != first["id"]
    assert second["profile_version"] == first["profile_version"] + 1
    assert "94%" in second["resume_markdown"]


def test_approve_records_approval_and_blocks_second_decision(tmp_path) -> None:
    client = TestClient(_app(tmp_path))
    prepared = client.post("/api/v1/applications", json={"job_id": 1}).json()

    approved = client.post(
        f"/api/v1/applications/{prepared['id']}/approve",
        json={"note": "Reviewed, accurate"},
    )

    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "approved"
    assert body["approved_at"] is not None
    assert body["approved_resume_sha256"] == body["resume_sha256"]
    assert body["approval_note"] == "Reviewed, accurate"
    assert (
        client.post(f"/api/v1/applications/{prepared['id']}/approve").status_code == 409
    )


def test_reject_records_reason_and_is_terminal(tmp_path) -> None:
    client = TestClient(_app(tmp_path))
    prepared = client.post("/api/v1/applications", json={"job_id": 1}).json()

    rejected = client.post(
        f"/api/v1/applications/{prepared['id']}/reject",
        json={"reason": "Not a fit"},
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["rejection_reason"] == "Not a fit"
    assert (
        client.post(f"/api/v1/applications/{prepared['id']}/approve").status_code == 409
    )


def test_list_filters_by_status(tmp_path) -> None:
    client = TestClient(_app(tmp_path))
    prepared = client.post("/api/v1/applications", json={"job_id": 1}).json()

    ready = client.get("/api/v1/applications", params={"status": "ready_for_review"})
    approved = client.get("/api/v1/applications", params={"status": "approved"})

    assert [row["id"] for row in ready.json()] == [prepared["id"]]
    assert approved.json() == []


def test_missing_records_return_404(tmp_path) -> None:
    no_profile = TestClient(_app(tmp_path, with_profile=False))
    assert (
        no_profile.post("/api/v1/applications", json={"job_id": 1}).status_code == 404
    )

    client = TestClient(_app(tmp_path))
    assert client.post("/api/v1/applications", json={"job_id": 999}).status_code == 404
    assert client.get("/api/v1/applications/999").status_code == 404
    assert client.post("/api/v1/applications/999/approve").status_code == 404
    assert client.post("/api/v1/applications/999/reject").status_code == 404
