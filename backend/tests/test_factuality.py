from app.domain.candidate import (
    CandidateProfile,
    Experience,
    Project,
    VerificationStatus,
)
from app.domain.factuality import approved_source_texts, validate_bullet_texts
from app.domain.jobs import JobListing
from app.domain.tailoring import build_tailoring

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED
CLAIM = "Built a classifier that reached 92% accuracy on 10,000 images."
UNREVIEWED_CLAIM = "Improved latency by 300%."


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta",
        skills=[],
        projects=[
            Project(
                name="Classifier",
                description=CLAIM,
                verification_status=CONFIRMED,
            ),
            Project(
                name="Draft",
                description=UNREVIEWED_CLAIM,
            ),
        ],
        experiences=[
            Experience(
                organization="Example Org",
                role="Intern",
                description="Wrote data pipelines in Python.",
                verification_status=CONFIRMED,
            )
        ],
    )


def test_verbatim_confirmed_claims_pass() -> None:
    report = validate_bullet_texts(
        [CLAIM, "Wrote data pipelines in Python."], _profile()
    )

    assert report.ok is True
    assert report.checked == 2
    assert report.issues == []


def test_invented_text_is_flagged_as_not_traceable() -> None:
    report = validate_bullet_texts(
        ["Led a team of five engineers to deliver a platform."], _profile()
    )

    assert report.ok is False
    assert report.issues[0].code == "not_traceable"


def test_changed_number_is_rejected() -> None:
    altered = CLAIM.replace("92%", "97%")

    report = validate_bullet_texts([altered], _profile())

    assert report.ok is False
    assert report.issues[0].code == "not_traceable"


def test_unreviewed_claims_are_not_valid_sources() -> None:
    report = validate_bullet_texts([UNREVIEWED_CLAIM], _profile())

    assert report.ok is False
    assert report.issues[0].code == "not_traceable"


def test_empty_bullet_is_flagged() -> None:
    report = validate_bullet_texts(["   "], _profile())

    assert report.ok is False
    assert report.issues[0].code == "empty_claim"


def test_whitespace_and_case_differences_are_tolerated() -> None:
    report = validate_bullet_texts(
        ["built a   classifier that reached 92% accuracy on 10,000 images"],
        _profile(),
    )

    assert report.ok is True


def test_approved_source_texts_exclude_unreviewed_claims() -> None:
    texts = approved_source_texts(_profile())

    assert CLAIM in texts
    assert UNREVIEWED_CLAIM not in texts


def test_tailored_output_passes_its_own_factuality_check() -> None:
    job = JobListing(
        source="fixture",
        company="Example Co",
        title="ML Engineer",
        description="Requirements: Python.",
        canonical_url="https://example.com/jobs/9",
    )

    result = build_tailoring(_profile(), job)

    assert result.factuality.ok is True
    assert result.factuality.checked == len(result.bullets)
    assert result.bullets
