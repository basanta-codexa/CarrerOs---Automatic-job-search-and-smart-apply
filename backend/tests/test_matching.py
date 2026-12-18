from app.domain.candidate import (
    CandidateProfile,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.eligibility import EligibilityStatus
from app.domain.jobs import JobListing, JobLocation, JobStatus, WorkMode
from app.domain.matching import match_job


def _job(**overrides) -> JobListing:
    data = {
        "source": "fixture",
        "company": "Example Co",
        "title": "Junior Machine Learning Engineer",
        "description": (
            "Requirements: Python, PyTorch or TensorFlow. Preferred: Docker."
        ),
        "canonical_url": "https://example.com/jobs/1",
        "location": JobLocation(country="India", work_mode=WorkMode.ONSITE),
    }
    data.update(overrides)
    return JobListing(**data)


def _strong_profile() -> CandidateProfile:
    confirmed = VerificationStatus.CANDIDATE_CONFIRMED
    return CandidateProfile(
        full_name="Basanta",
        email="basanta@example.com",
        location="India",
        experience_level="fresher",
        skills=[Skill(canonical_name="Python", verification_status=confirmed)],
        projects=[
            Project(
                name="Image classifier",
                technologies=["PyTorch"],
                verification_status=confirmed,
            )
        ],
    )


def test_strong_candidate_scores_high_with_evidence() -> None:
    result = match_job(_strong_profile(), _job())

    assert result.eligibility.status == EligibilityStatus.ELIGIBLE
    assert result.overall_score >= 70
    assert result.scoring_version == "matching-v1"
    matched = {item.requirement: item.evidence for item in result.strong_matches}
    assert matched["python"] == ["Python"]
    assert matched["pytorch"] == ["Image classifier"]
    assert "tensorflow" not in result.missing_requirements
    assert "docker" in result.missing_requirements
    assert "Strong alignment:" in result.explanation


def test_unreviewed_evidence_is_uncertain_not_strong() -> None:
    profile = CandidateProfile(
        full_name="Basanta",
        experience_level="fresher",
        skills=[Skill(canonical_name="Python")],
    )

    result = match_job(profile, _job())

    assert "python" in result.uncertain_requirements
    assert result.missing_requirements


def test_rejected_evidence_counts_as_missing() -> None:
    profile = CandidateProfile(
        full_name="Basanta",
        experience_level="fresher",
        skills=[
            Skill(
                canonical_name="Python",
                verification_status=VerificationStatus.REJECTED,
            )
        ],
    )

    result = match_job(profile, _job())

    assert "python" in result.missing_requirements
    assert "python" not in result.uncertain_requirements


def test_ineligible_job_still_explains_why() -> None:
    result = match_job(_strong_profile(), _job(status=JobStatus.CONFIRMED_CLOSED))

    assert result.eligibility.status == EligibilityStatus.INELIGIBLE
    assert result.explanation.startswith("Recommendation: Not eligible")


def test_duplicate_skill_across_segments_counted_once() -> None:
    from app.domain.requirements import (
        ExtractedRequirements,
        JobRequirement,
        RequirementType,
    )

    extracted = ExtractedRequirements(
        requirements=[
            JobRequirement(name="python", requirement_type=RequirementType.REQUIRED),
            JobRequirement(name="python", requirement_type=RequirementType.PREFERRED),
            JobRequirement(name="docker", requirement_type=RequirementType.PREFERRED),
        ]
    )
    profile = CandidateProfile(full_name="Basanta", experience_level="fresher")

    result = match_job(profile, _job(), extracted=extracted)

    assert result.missing_requirements == ["python", "docker"]


def test_component_scores_are_weighted_and_present() -> None:
    result = match_job(_strong_profile(), _job())

    assert result.component_scores["required_skill_coverage"] == 100.0
    assert result.component_scores["project_evidence"] == 50.0
    assert result.component_scores["preferred_skill_coverage"] == 0.0
