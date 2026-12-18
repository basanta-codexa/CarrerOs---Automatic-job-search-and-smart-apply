"""Fixed evaluation cases for extraction + matching.

These synthetic cases are the regression dataset from the spec: if a
taxonomy, extraction, or scoring change alters these outcomes, the test
failure is the signal to review before shipping.
"""

from app.domain.candidate import (
    CandidateProfile,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.eligibility import EligibilityStatus
from app.domain.jobs import JobListing, JobLocation, WorkMode
from app.domain.matching import match_job
from app.domain.requirements import RequirementType, extract_requirements

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED


def _candidate() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta",
        location="India",
        experience_level="fresher",
        skills=[
            Skill(canonical_name="Python", verification_status=CONFIRMED),
            Skill(canonical_name="Docker", verification_status=CONFIRMED),
        ],
        projects=[
            Project(
                name="Image classifier",
                technologies=["PyTorch"],
                verification_status=CONFIRMED,
            )
        ],
    )


def _job(title: str, description: str, url_id: int) -> JobListing:
    return JobListing(
        source="eval",
        company="Example Co",
        title=title,
        description=description,
        canonical_url=f"https://example.com/eval/{url_id}",
        location=JobLocation(country="India", work_mode=WorkMode.HYBRID),
    )


JOBS = {
    "perfect": _job(
        "Junior ML Engineer",
        "Requirements: Python, PyTorch. Preferred: Docker.",
        1,
    ),
    "partial": _job(
        "Junior ML Engineer",
        "Requirements: Python, TensorFlow, Kubernetes. Preferred: AWS.",
        2,
    ),
    "mismatch": _job(
        "Senior Data Engineer",
        "Requirements: Spark, Kafka, SQL. Preferred: Airflow-not-a-skill.",
        3,
    ),
}


def test_extraction_expected_sets() -> None:
    perfect = extract_requirements(JOBS["perfect"])
    required = {
        req.name
        for req in perfect.requirements
        if req.requirement_type == RequirementType.REQUIRED
    }
    preferred = {
        req.name
        for req in perfect.requirements
        if req.requirement_type == RequirementType.PREFERRED
    }

    assert required == {"python", "pytorch"}
    assert preferred == {"docker"}


def test_ranking_order_perfect_above_partial_above_mismatch() -> None:
    profile = _candidate()
    scores = {key: match_job(profile, job).overall_score for key, job in JOBS.items()}

    assert scores["perfect"] > scores["partial"] > scores["mismatch"]


def test_senior_mismatch_job_is_ineligible_for_fresher() -> None:
    result = match_job(_candidate(), JOBS["mismatch"])

    assert result.eligibility.status == EligibilityStatus.INELIGIBLE
    assert result.explanation.startswith("Recommendation: Not eligible")


def test_scores_reproducible_for_same_inputs() -> None:
    profile = _candidate()

    first = match_job(profile, JOBS["partial"])
    second = match_job(profile, JOBS["partial"])

    assert first == second
    assert first.scoring_version == "matching-v1"
