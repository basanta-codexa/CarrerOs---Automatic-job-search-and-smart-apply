from app.domain.candidate import (
    CandidateProfile,
    Education,
    EvidenceRecord,
    Experience,
    Project,
    Skill,
    VerificationStatus,
)

_UNREVIEWED = VerificationStatus.EXTRACTED_UNREVIEWED
_CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED


def confirm_profile(profile: CandidateProfile) -> CandidateProfile:
    """Mark every still-unreviewed claim in the profile as candidate confirmed.

    Claims already rejected or otherwise reviewed keep their status. The input
    profile is never mutated.
    """
    return profile.model_copy(
        update={
            "skills": [_confirm(item) for item in profile.skills],
            "projects": [_confirm(item) for item in profile.projects],
            "education": [_confirm(item) for item in profile.education],
            "experiences": [_confirm(item) for item in profile.experiences],
            "evidence_records": [_confirm(item) for item in profile.evidence_records],
        }
    )


def _confirm[T: (Skill, Project, Education, Experience, EvidenceRecord)](item: T) -> T:
    if item.verification_status != _UNREVIEWED:
        return item
    return item.model_copy(update={"verification_status": _CONFIRMED})
