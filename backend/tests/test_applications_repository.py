from datetime import UTC, datetime

import pytest

from app.database.repositories.applications import ApplicationRepository
from app.database.repositories.jobs import JobRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.domain.applications import (
    Application,
    ApplicationStatus,
    approve,
    resume_digest,
)
from app.domain.jobs import JobListing
from app.domain.tailoring import ApprovedBullet, BulletKind

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
MARKDOWN = "# Basanta\n\n- Built a classifier.\n"


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def _application(job_id: int, **overrides) -> Application:
    data = {
        "job_id": job_id,
        "profile_version": 1,
        "company": "Example Co",
        "title": "AI Engineer",
        "canonical_url": "https://example.com/jobs/1",
        "overall_score": 68.0,
        "eligibility_status": "eligible",
        "scoring_version": "matching-v1",
        "required_coverage": 0.5,
        "bullets": [
            ApprovedBullet(
                text="Built a classifier.",
                kind=BulletKind.PROJECT,
                source_label="Classifier",
                requirement="python",
                skills=["python"],
            )
        ],
        "matched_requirements": ["python"],
        "pending_confirmation": ["sql"],
        "gaps": ["kubernetes"],
        "warnings": ["1 required skill(s) rest on unreviewed claims."],
        "factuality_ok": True,
        "resume_markdown": MARKDOWN,
        "resume_sha256": resume_digest(MARKDOWN),
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(overrides)
    return Application(**data)


def _seed_job(factory) -> int:
    with session_scope(factory) as session:
        record = JobRepository(session).add(
            JobListing(
                source="fixture",
                company="Example Co",
                title="AI Engineer",
                canonical_url="https://example.com/jobs/1",
            )
        )
        return record.id


def test_add_and_get_round_trip(factory) -> None:
    job_id = _seed_job(factory)
    with session_scope(factory) as session:
        repo = ApplicationRepository(session)
        saved = repo.add(_application(job_id))

    assert saved.id is not None
    with session_scope(factory) as session:
        loaded = ApplicationRepository(session).get(saved.id)

    assert loaded is not None
    assert loaded.status == ApplicationStatus.READY_FOR_REVIEW
    assert loaded.bullets == saved.bullets
    assert loaded.pending_confirmation == ["sql"]
    assert loaded.gaps == ["kubernetes"]
    assert loaded.warnings == saved.warnings
    assert loaded.factuality_ok is True
    assert loaded.resume_sha256 == resume_digest(MARKDOWN)


def test_find_existing_by_job_profile_and_resume(factory) -> None:
    job_id = _seed_job(factory)
    with session_scope(factory) as session:
        repo = ApplicationRepository(session)
        saved = repo.add(_application(job_id))
        found = repo.find(
            job_id=job_id,
            profile_version=1,
            resume_sha256=saved.resume_sha256,
        )
        missing = repo.find(
            job_id=job_id, profile_version=2, resume_sha256=saved.resume_sha256
        )

    assert found is not None
    assert found.id == saved.id
    assert missing is None


def test_saving_approval_persists_timestamps_and_hash(factory) -> None:
    job_id = _seed_job(factory)
    with session_scope(factory) as session:
        repo = ApplicationRepository(session)
        saved = repo.add(_application(job_id))
        approved = approve(saved, note="Accurate", at=NOW)
        repo.save(approved)

    with session_scope(factory) as session:
        loaded = ApplicationRepository(session).get(saved.id)

    assert loaded is not None
    assert loaded.status == ApplicationStatus.APPROVED
    assert loaded.approved_at == NOW
    assert loaded.approved_resume_sha256 == saved.resume_sha256
    assert loaded.approval_note == "Accurate"


def test_duplicate_job_profile_resume_is_rejected_by_db(factory) -> None:
    from sqlalchemy.exc import IntegrityError

    job_id = _seed_job(factory)
    with pytest.raises(IntegrityError):
        with session_scope(factory) as session:
            repo = ApplicationRepository(session)
            repo.add(_application(job_id))
            repo.add(_application(job_id))


def test_list_filters_by_job_and_status(factory) -> None:
    job_id = _seed_job(factory)
    with session_scope(factory) as session:
        repo = ApplicationRepository(session)
        first = repo.add(_application(job_id))
        repo.add(
            _application(
                job_id,
                profile_version=2,
                resume_sha256=resume_digest("other"),
            )
        )
        repo.save(approve(first, at=NOW))

    with session_scope(factory) as session:
        repo = ApplicationRepository(session)
        all_rows = repo.list()
        approved = repo.list(status=ApplicationStatus.APPROVED)
        other = repo.list(job_id=job_id + 1)

    assert len(all_rows) == 2
    assert [row.id for row in approved] == [first.id]
    assert other == []
