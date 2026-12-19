from datetime import date

import pytest

from app.domain.candidate import (
    CandidateProfile,
    Education,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.factuality import FactualityIssue, FactualityReport
from app.domain.jobs import JobListing
from app.domain.resume_document import FactualityError, render_resume
from app.domain.tailoring import build_tailoring

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED
PROJECT_TEXT = "Built a CNN that classified 10,000 images with 92% accuracy."
EXPERIENCE_TEXT = "Deployed containerized inference services with Docker."


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta Example",
        email="basanta@example.com",
        location="India",
        summary="ML engineer focused on computer vision.",
        experience_level="fresher",
        skills=[Skill(canonical_name="Python", verification_status=CONFIRMED)],
        projects=[
            Project(
                name="Image classifier",
                description=PROJECT_TEXT,
                technologies=["Python", "PyTorch"],
                verification_status=CONFIRMED,
            ),
            Project(
                name="Unconfirmed project",
                description="Secret unreviewed claim.",
            ),
        ],
        experiences=[
            Experience(
                organization="Example Org",
                role="ML Intern",
                description=EXPERIENCE_TEXT,
                verification_status=CONFIRMED,
            )
        ],
        education=[
            Education(
                institution="Example University",
                degree="B.Tech",
                field_of_study="Computer Science",
                start_date=date(2021, 8, 1),
                end_date=date(2025, 5, 1),
                verification_status=CONFIRMED,
            ),
            Education(
                institution="Draft School",
                degree="Unverified",
            ),
        ],
    )


def _job() -> JobListing:
    return JobListing(
        source="fixture",
        company="Example Co",
        title="Junior ML Engineer",
        description="Requirements: Python, PyTorch.",
        canonical_url="https://example.com/jobs/1",
    )


def _render() -> str:
    profile = _profile()
    tailoring = build_tailoring(profile, _job())
    return render_resume(profile, tailoring).markdown


def test_renders_expected_sections_and_verbatim_claims() -> None:
    markdown = _render()

    assert markdown.startswith("# Basanta Example")
    assert "basanta@example.com | India" in markdown
    assert "## Summary\nML engineer focused on computer vision." in markdown
    assert "## Skills\npython, pytorch" in markdown
    assert "## Experience\n### ML Intern at Example Org" in markdown
    assert f"- {EXPERIENCE_TEXT}" in markdown
    assert "## Projects\n### Image classifier" in markdown
    assert f"- {PROJECT_TEXT}" in markdown


def test_unreviewed_claims_never_reach_the_document() -> None:
    markdown = _render()

    assert "Unconfirmed project" not in markdown
    assert "Secret unreviewed claim" not in markdown
    assert "Draft School" not in markdown


def test_education_line_includes_dates_and_field() -> None:
    markdown = _render()

    assert "- B.Tech, Computer Science - Example University (2021 - 2025)" in markdown


def test_render_refuses_failed_factuality() -> None:
    profile = _profile()
    tailoring = build_tailoring(profile, _job()).model_copy(
        update={
            "factuality": FactualityReport(
                ok=False,
                checked=1,
                issues=[
                    FactualityIssue(
                        code="not_traceable",
                        text="Invented claim",
                        message="Bullet text was not found.",
                    )
                ],
            )
        }
    )

    with pytest.raises(FactualityError):
        render_resume(profile, tailoring)


def test_rendering_is_deterministic() -> None:
    assert _render() == _render()
