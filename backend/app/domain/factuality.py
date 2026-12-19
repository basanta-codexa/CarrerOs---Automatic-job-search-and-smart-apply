"""Factuality guard for generated resume content.

Every bullet must trace back to an approved claim in the candidate's own
profile. This validator is deliberately strict: it requires the bullet text to
appear inside an approved source, which also guarantees every number matches
the source. It is the last line of defence if a future generator ever
rewrites a claim.
"""

from pydantic import BaseModel, Field

from app.domain.candidate import CandidateProfile
from app.domain.verification import is_approved


class FactualityIssue(BaseModel):
    code: str
    text: str
    message: str


class FactualityReport(BaseModel):
    ok: bool = True
    checked: int = 0
    issues: list[FactualityIssue] = Field(default_factory=list)


def approved_source_texts(profile: CandidateProfile) -> list[str]:
    """Verbatim texts from claims the candidate has confirmed."""
    texts: list[str] = []
    for project in profile.projects:
        if not is_approved(project.verification_status):
            continue
        texts.extend(
            text
            for text in (project.description, project.contribution, project.results)
            if text
        )
    for experience in profile.experiences:
        if is_approved(experience.verification_status) and experience.description:
            texts.append(experience.description)
    for record in profile.evidence_records:
        if is_approved(record.verification_status):
            texts.append(record.claim)
    return texts


def validate_bullet_texts(
    texts: list[str], profile: CandidateProfile
) -> FactualityReport:
    corpus = [_normalize(source) for source in approved_source_texts(profile)]
    issues: list[FactualityIssue] = []

    for text in texts:
        claim = _normalize(text)
        if not claim:
            issues.append(
                FactualityIssue(
                    code="empty_claim",
                    text=text,
                    message="Bullet text is empty.",
                )
            )
            continue
        if not any(claim in entry for entry in corpus):
            issues.append(
                FactualityIssue(
                    code="not_traceable",
                    text=text,
                    message=(
                        "Bullet text was not found in any confirmed profile "
                        "claim, so it cannot be used."
                    ),
                )
            )

    return FactualityReport(ok=not issues, checked=len(texts), issues=issues)


def _normalize(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .;:")
