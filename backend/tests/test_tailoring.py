from app.domain.candidate import (
    CandidateProfile,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)
from app.domain.jobs import JobListing, JobLocation, WorkMode
from app.domain.tailoring import BulletKind, build_tailoring

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED
PROJECT_TEXT = "Built a CNN that classified 10,000 images with 92% accuracy."
EXPERIENCE_TEXT = "Deployed containerized inference services with Docker on Linux."


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta",
        location="India",
        experience_level="fresher",
        skills=[
            Skill(canonical_name="Python", verification_status=CONFIRMED),
            Skill(canonical_name="SQL"),
            Skill(
                canonical_name="TensorFlow",
                verification_status=VerificationStatus.REJECTED,
            ),
        ],
        projects=[
            Project(
                name="Image classifier",
                description=PROJECT_TEXT,
                technologies=["PyTorch", "Python"],
                verification_status=CONFIRMED,
            ),
            Project(
                name="Unconfirmed side project",
                description="A secret project that must never be used.",
                technologies=["PyTorch"],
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
    )


def _job() -> JobListing:
    return JobListing(
        source="fixture",
        company="Example Co",
        title="Junior Machine Learning Engineer",
        description=(
            "Requirements: Python, PyTorch or TensorFlow, SQL, Kubernetes. "
            "Preferred: Docker."
        ),
        canonical_url="https://example.com/jobs/1",
        location=JobLocation(country="India", work_mode=WorkMode.ONSITE),
    )


def _source_texts(profile: CandidateProfile) -> list[str]:
    texts = [PROJECT_TEXT, EXPERIENCE_TEXT]
    for record in profile.evidence_records:
        texts.append(record.claim)
    return texts


def test_only_confirmed_claims_become_bullets() -> None:
    profile = _profile()

    result = build_tailoring(profile, _job())

    joined = " ".join(bullet.text for bullet in result.bullets)
    assert "secret" not in joined.lower()
    assert "TensorFlow" not in joined
    assert all(
        bullet.kind in (BulletKind.PROJECT, BulletKind.EXPERIENCE)
        for bullet in result.bullets
    )


def test_bullets_are_verbatim_profile_sentences() -> None:
    profile = _profile()

    result = build_tailoring(profile, _job())

    sources = _source_texts(profile)
    for bullet in result.bullets:
        assert any(bullet.text in source for source in sources), bullet.text


def test_requirement_status_is_split_into_matched_pending_gaps() -> None:
    result = build_tailoring(_profile(), _job())

    assert result.matched_requirements == ["python", "pytorch"]
    assert result.pending_confirmation == ["sql"]
    assert result.gaps == ["kubernetes"]
    assert result.required_coverage == 0.5


def test_relevant_bullets_are_ordered_before_extra_ones() -> None:
    result = build_tailoring(_profile(), _job())

    assert result.bullets
    assert result.bullets[0].kind == BulletKind.PROJECT
    assert result.bullets[0].requirement == "python"
    assert any(bullet.requirement == "docker" for bullet in result.bullets)


def test_skills_line_puts_job_requirements_first() -> None:
    result = build_tailoring(_profile(), _job())

    assert result.skills_line[:2] == ["python", "pytorch"]
    assert "docker" in result.skills_line
    assert "tensorflow" not in result.skills_line


def test_warnings_flag_unreviewed_and_missing_evidence() -> None:
    result = build_tailoring(_profile(), _job())

    text = " ".join(result.warnings)
    assert "unreviewed" in text
    assert "sql" in text
    assert "no supporting evidence" in text


def test_no_approved_evidence_produces_skills_only_with_warning() -> None:
    profile = CandidateProfile(
        full_name="Basanta",
        skills=[Skill(canonical_name="Python")],
        projects=[Project(name="Draft", description=PROJECT_TEXT)],
    )

    result = build_tailoring(profile, _job())

    assert result.bullets == []
    assert result.skills_line == []
    assert any("only a skills line" in warning for warning in result.warnings)


def test_max_bullets_is_respected_and_output_is_deterministic() -> None:
    profile = _profile()

    first = build_tailoring(profile, _job(), max_bullets=1)
    second = build_tailoring(profile, _job(), max_bullets=1)

    assert len(first.bullets) == 1
    assert first == second
