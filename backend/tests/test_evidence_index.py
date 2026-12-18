from app.domain.candidate import (
    CandidateProfile,
    Education,
    EvidenceRecord,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.evidence import build_evidence_index


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta Example",
        skills=[
            Skill(
                canonical_name="PyTorch",
                verification_status=VerificationStatus.CANDIDATE_CONFIRMED,
            ),
            Skill(canonical_name="Docker"),
        ],
        projects=[
            Project(
                name="Image classifier",
                technologies=["torch", "Python"],
                verification_status=VerificationStatus.CANDIDATE_CONFIRMED,
            )
        ],
        experiences=[
            Experience(
                organization="Example Org",
                role="ML Intern",
                description="Deployed models with Docker and Kubernetes.",
            )
        ],
        education=[
            Education(
                institution="Example University",
                degree="B.Tech",
                field_of_study="Machine Learning",
            )
        ],
        evidence_records=[
            EvidenceRecord(
                claim="Used scikit-learn for tabular models",
                claim_type="project_experience",
                source_type="resume",
                confidence=1.0,
            )
        ],
    )


def test_skill_evidence_from_skills_and_project_technologies() -> None:
    index = build_evidence_index(_profile())

    refs = index.evidence_for("PyTorch")
    assert {(ref.source_type, ref.label) for ref in refs} == {
        ("skill", "PyTorch"),
        ("project", "Image classifier"),
    }
    assert index.evidence_for("python")[0].source_type == "project"


def test_text_mentions_become_experience_education_evidence() -> None:
    index = build_evidence_index(_profile())

    assert any(ref.source_type == "experience" for ref in index.evidence_for("docker"))
    assert index.evidence_for("kubernetes")[0].source_type == "experience"
    assert any(
        ref.source_type == "education" for ref in index.evidence_for("machine learning")
    )
    assert index.evidence_for("scikit-learn")[0].source_type == "evidence"


def test_verification_statuses_preserved() -> None:
    index = build_evidence_index(_profile())

    statuses = {
        (ref.source_type, ref.verification_status)
        for ref in index.evidence_for("docker")
    }
    assert ("skill", VerificationStatus.EXTRACTED_UNREVIEWED) in statuses
    assert ("experience", VerificationStatus.EXTRACTED_UNREVIEWED) in statuses


def test_no_profile_no_evidence() -> None:
    index = build_evidence_index(CandidateProfile(full_name="Basanta"))

    assert index.skills() == set()
    assert index.evidence_for("python") == []
