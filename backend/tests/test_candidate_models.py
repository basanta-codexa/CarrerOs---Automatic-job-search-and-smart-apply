from datetime import date

import pytest
from pydantic import ValidationError

from app.domain.candidate import (
    CandidateProfile,
    Education,
    EvidenceRecord,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)


def test_verification_status_values_match_spec() -> None:
    assert {status.value for status in VerificationStatus} == {
        "extracted_unreviewed",
        "candidate_confirmed",
        "candidate_corrected",
        "source_verified",
        "rejected",
    }


def test_profile_defaults_and_name_stripped() -> None:
    profile = CandidateProfile(full_name="  Basanta  ")

    assert profile.full_name == "Basanta"
    assert profile.profile_version == 1
    assert profile.skills == []
    assert profile.projects == []
    assert profile.email is None


def test_blank_full_name_rejected() -> None:
    with pytest.raises(ValidationError):
        CandidateProfile(full_name="   ")


def test_invalid_email_rejected() -> None:
    with pytest.raises(ValidationError):
        CandidateProfile(full_name="Basanta", email="not-an-email")


def test_valid_email_accepted() -> None:
    profile = CandidateProfile(full_name="Basanta", email="basanta@example.com")

    assert profile.email == "basanta@example.com"


def test_skill_defaults_to_unreviewed_and_validates_proficiency() -> None:
    skill = Skill(canonical_name="PyTorch", proficiency="intermediate")

    assert skill.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED

    with pytest.raises(ValidationError):
        Skill(canonical_name="PyTorch", proficiency="wizard")


def test_project_technologies_are_cleaned() -> None:
    project = Project(name="Classifier", technologies=[" Python ", "", "PyTorch"])

    assert project.technologies == ["Python", "PyTorch"]


def test_project_repository_url_validated() -> None:
    with pytest.raises(ValidationError):
        Project(name="Classifier", repository_url="not-a-url")


def test_end_date_before_start_rejected() -> None:
    with pytest.raises(ValidationError):
        Education(
            institution="Example University",
            degree="B.Tech",
            start_date=date(2025, 1, 1),
            end_date=date(2024, 1, 1),
        )
    with pytest.raises(ValidationError):
        Experience(
            organization="Example Org",
            role="Intern",
            start_date=date(2025, 6, 1),
            end_date=date(2025, 1, 1),
        )


def test_education_and_experience_default_to_unreviewed() -> None:
    education = Education(institution="Example University", degree="B.Tech")
    experience = Experience(organization="Example Org", role="Intern")

    assert education.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED
    assert experience.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED


def test_evidence_confidence_bounds() -> None:
    record = EvidenceRecord(
        claim="Built a classifier with PyTorch",
        claim_type="project_experience",
        source_type="candidate_confirmed_project",
        confidence=0.8,
    )

    assert record.confidence == 0.8

    for bad_confidence in (-0.1, 1.5):
        with pytest.raises(ValidationError):
            EvidenceRecord(
                claim="Built a classifier with PyTorch",
                claim_type="project_experience",
                source_type="candidate_confirmed_project",
                confidence=bad_confidence,
            )


def test_profile_json_roundtrip() -> None:
    profile = CandidateProfile(
        full_name="Basanta",
        email="basanta@example.com",
        skills=[Skill(canonical_name="Python", proficiency="advanced")],
        projects=[
            Project(
                name="Image classifier",
                technologies=["Python", "PyTorch"],
                repository_url="https://github.com/example/classifier",
            )
        ],
        education=[Education(institution="Example University", degree="B.Tech")],
    )

    restored = CandidateProfile.model_validate(profile.model_dump(mode="json"))

    assert restored == profile
