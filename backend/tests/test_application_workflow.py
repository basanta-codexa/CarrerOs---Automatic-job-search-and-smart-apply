from datetime import UTC, datetime

import pytest

from app.domain.applications import (
    Application,
    ApplicationStatus,
    ApplicationTransitionError,
    approve,
    mark_submitted,
    reject,
    resume_digest,
    withdraw,
)

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
MARKDOWN = "# Basanta\n\n- Built a classifier.\n"


def _application(**overrides) -> Application:
    data = {
        "job_id": 1,
        "profile_version": 1,
        "company": "Example Co",
        "title": "AI Engineer",
        "canonical_url": "https://example.com/jobs/1",
        "overall_score": 72.5,
        "eligibility_status": "eligible",
        "scoring_version": "matching-v1",
        "required_coverage": 0.75,
        "factuality_ok": True,
        "resume_markdown": MARKDOWN,
        "resume_sha256": resume_digest(MARKDOWN),
    }
    data.update(overrides)
    return Application(**data)


def test_prepared_application_starts_ready_for_review() -> None:
    application = _application()

    assert application.status == ApplicationStatus.READY_FOR_REVIEW
    assert application.approved_at is None
    assert application.submitted_at is None


def test_approve_records_hash_and_time() -> None:
    application = approve(_application(), note="Looks accurate", at=NOW)

    assert application.status == ApplicationStatus.APPROVED
    assert application.approved_at == NOW
    assert application.approved_resume_sha256 == application.resume_sha256
    assert application.approval_note == "Looks accurate"


def test_cannot_approve_twice_or_after_rejection() -> None:
    approved = approve(_application(), at=NOW)

    with pytest.raises(ApplicationTransitionError):
        approve(approved)

    rejected = reject(_application(), reason="Wrong info", at=NOW)
    with pytest.raises(ApplicationTransitionError):
        approve(rejected)


def test_cannot_approve_when_factuality_failed() -> None:
    with pytest.raises(ApplicationTransitionError):
        approve(_application(factuality_ok=False), at=NOW)


def test_reject_records_reason() -> None:
    rejected = reject(_application(), reason="Not a fit", at=NOW)

    assert rejected.status == ApplicationStatus.REJECTED
    assert rejected.rejected_at == NOW
    assert rejected.rejection_reason == "Not a fit"


def test_submission_requires_approval() -> None:
    with pytest.raises(ApplicationTransitionError):
        mark_submitted(_application(), at=NOW)

    submitted = mark_submitted(approve(_application(), at=NOW), at=NOW)
    assert submitted.status == ApplicationStatus.SUBMITTED
    assert submitted.submitted_at == NOW


def test_resume_change_after_approval_blocks_submission() -> None:
    approved = approve(_application(), at=NOW)
    edited = approved.model_copy(
        update={
            "resume_markdown": MARKDOWN + "- Extra claim.\n",
            "resume_sha256": resume_digest(MARKDOWN + "- Extra claim.\n"),
        }
    )

    with pytest.raises(ApplicationTransitionError, match="changed after approval"):
        mark_submitted(edited, at=NOW)


def test_withdraw_only_from_approved() -> None:
    with pytest.raises(ApplicationTransitionError):
        withdraw(_application(), at=NOW)

    withdrawn = withdraw(approve(_application(), at=NOW), at=NOW)
    assert withdrawn.status == ApplicationStatus.WITHDRAWN
