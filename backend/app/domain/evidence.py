"""Evidence index: which candidate claims support which canonical skills.

Every entry keeps its verification status. Matching later weights
candidate-confirmed evidence above still-unreviewed extraction, and
rejected claims count as no evidence at all.
"""

import re
from dataclasses import dataclass, field

from app.domain.candidate import CandidateProfile, VerificationStatus
from app.domain.skills import SKILL_TAXONOMY, canonical_skill


@dataclass(frozen=True)
class EvidenceRef:
    skill: str
    source_type: str
    label: str
    verification_status: VerificationStatus


@dataclass
class EvidenceIndex:
    by_skill: dict[str, list[EvidenceRef]] = field(default_factory=dict)

    def skills(self) -> set[str]:
        return set(self.by_skill)

    def evidence_for(self, canonical: str) -> list[EvidenceRef]:
        return self.by_skill.get(canonical_skill(canonical), [])


def build_evidence_index(profile: CandidateProfile) -> EvidenceIndex:
    index = EvidenceIndex()

    def add(
        skill: str, source_type: str, label: str, status: VerificationStatus
    ) -> None:
        canonical = canonical_skill(skill)
        if canonical:
            index.by_skill.setdefault(canonical, []).append(
                EvidenceRef(
                    skill=canonical,
                    source_type=source_type,
                    label=label,
                    verification_status=status,
                )
            )

    for skill in profile.skills:
        add(
            skill.canonical_name,
            "skill",
            skill.canonical_name,
            skill.verification_status,
        )

    for project in profile.projects:
        for technology in project.technologies:
            add(technology, "project", project.name, project.verification_status)

    for experience in profile.experiences:
        label = f"{experience.role} at {experience.organization}"
        for canonical in _skills_mentioned(
            f"{experience.role} {experience.description}"
        ):
            add(canonical, "experience", label, experience.verification_status)

    for education in profile.education:
        label = f"{education.degree}, {education.institution}"
        text = f"{education.degree} {education.field_of_study or ''}"
        for canonical in _skills_mentioned(text):
            add(canonical, "education", label, education.verification_status)

    for record in profile.evidence_records:
        for canonical in _skills_mentioned(record.claim):
            add(canonical, "evidence", record.claim[:80], record.verification_status)

    return index


def _skills_mentioned(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for entry in SKILL_TAXONOMY:
        names = (entry.canonical, *entry.aliases)
        if any(_contains_phrase(lowered, name) for name in names):
            found.append(entry.canonical)
    return found


def _contains_phrase(text: str, phrase: str) -> bool:
    pattern = r"\b" + r"\s+".join(re.escape(part) for part in phrase.split()) + r"\b"
    return re.search(pattern, text) is not None
