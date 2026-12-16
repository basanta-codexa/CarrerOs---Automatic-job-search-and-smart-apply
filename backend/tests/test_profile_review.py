from app.domain.candidate import (
    CandidateProfile,
    Education,
    EvidenceRecord,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)
from app.services.profile_review import confirm_profile


def _draft() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta Example",
        skills=[Skill(canonical_name="Python")],
        projects=[Project(name="Classifier")],
        education=[Education(institution="Example University", degree="B.Tech")],
        experiences=[Experience(organization="Example Org", role="Intern")],
        evidence_records=[
            EvidenceRecord(
                claim="Built a classifier",
                claim_type="project_experience",
                source_type="resume",
                confidence=1.0,
            )
        ],
    )


def test_confirm_marks_all_unreviewed_claims() -> None:
    confirmed = confirm_profile(_draft())

    assert confirmed.skills[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )
    assert confirmed.projects[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )
    assert confirmed.education[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )
    assert confirmed.experiences[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )
    assert confirmed.evidence_records[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )


def test_confirm_does_not_mutate_input() -> None:
    draft = _draft()

    confirm_profile(draft)

    assert draft.skills[0].verification_status == (
        VerificationStatus.EXTRACTED_UNREVIEWED
    )


def test_confirm_is_idempotent_and_respects_rejected() -> None:
    draft = _draft()
    draft = draft.model_copy(
        update={
            "skills": [
                Skill(
                    canonical_name="Python",
                    verification_status=VerificationStatus.REJECTED,
                )
            ]
        }
    )

    once = confirm_profile(draft)
    twice = confirm_profile(once)

    assert twice == once
    assert once.skills[0].verification_status == VerificationStatus.REJECTED
    assert once.projects[0].verification_status == (
        VerificationStatus.CANDIDATE_CONFIRMED
    )
