"""Select approved evidence for a specific job.

Nothing here writes new prose. Every bullet is a verbatim sentence from the
candidate's own profile, and only claims the candidate has confirmed (or that
were verified at the source) are eligible. Unreviewed claims are listed for
confirmation instead of being used.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.candidate import CandidateProfile, VerificationStatus
from app.domain.evidence import EvidenceIndex, build_evidence_index
from app.domain.factuality import FactualityReport, validate_bullet_texts
from app.domain.jobs import JobListing
from app.domain.requirements import (
    ExtractedRequirements,
    JobRequirement,
    RequirementType,
    extract_requirements,
)
from app.domain.skills import SKILL_TAXONOMY, canonical_skill
from app.domain.verification import is_approved


class BulletKind(StrEnum):
    PROJECT = "project"
    EXPERIENCE = "experience"
    EVIDENCE = "evidence"


class ApprovedBullet(BaseModel):
    text: str
    kind: BulletKind
    source_label: str
    requirement: str | None = None
    skills: list[str] = Field(default_factory=list)


class TailoringResult(BaseModel):
    canonical_url: str
    company: str
    title: str
    skills_line: list[str] = Field(default_factory=list)
    bullets: list[ApprovedBullet] = Field(default_factory=list)
    matched_requirements: list[str] = Field(default_factory=list)
    pending_confirmation: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    required_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    factuality: FactualityReport = Field(default_factory=FactualityReport)


_KIND_ORDER = {BulletKind.PROJECT: 0, BulletKind.EXPERIENCE: 1, BulletKind.EVIDENCE: 2}
_SENTENCE_SPLIT = re.compile(r"(?<=[.;])\s+|\n+")


def build_tailoring(
    profile: CandidateProfile,
    listing: JobListing,
    extracted: ExtractedRequirements | None = None,
    evidence_index: EvidenceIndex | None = None,
    max_bullets: int = 6,
) -> TailoringResult:
    extracted = extracted or extract_requirements(listing)
    index = evidence_index or build_evidence_index(profile)

    candidates = _approved_candidates(profile)
    required = [
        r
        for r in extracted.requirements
        if r.requirement_type == RequirementType.REQUIRED
    ]
    preferred = [
        r
        for r in extracted.requirements
        if r.requirement_type == RequirementType.PREFERRED
    ]
    required_names = {r.name for r in required}
    preferred = [r for r in preferred if r.name not in required_names]

    matched: list[str] = []
    pending: list[str] = []
    gaps: list[str] = []
    for unit in _units(required):
        approved_skill = _approved_skill_in(unit, index)
        if approved_skill:
            matched.append(approved_skill)
            continue
        if any(_has_unreviewed(index, member.name) for member in unit):
            pending.append(unit[0].name)
        else:
            gaps.append(unit[0].name)

    selected = _select_for_requirements(
        candidates, required, index, matched_skills=set(matched)
    )
    used = {_key(bullet) for bullet in selected}
    for requirement in preferred:
        bullet = _best_bullet(candidates, {requirement.name})
        if bullet is not None and _key(bullet) not in used:
            selected.append(bullet.model_copy(update={"requirement": requirement.name}))
            used.add(_key(bullet))

    for bullet in candidates:
        if len(selected) >= max_bullets:
            break
        if _key(bullet) not in used:
            selected.append(bullet)
            used.add(_key(bullet))

    selected = selected[:max_bullets]
    total_units = len(_units(required))
    coverage = len(matched) / total_units if total_units else 0.0

    return TailoringResult(
        canonical_url=str(listing.canonical_url),
        company=listing.company,
        title=listing.title,
        skills_line=_skills_line(profile, required, preferred),
        bullets=selected,
        matched_requirements=matched,
        pending_confirmation=pending,
        gaps=gaps,
        warnings=_warnings(
            profile=profile,
            pending=pending,
            gaps=gaps,
            bullets=selected,
            total_units=total_units,
        ),
        required_coverage=round(coverage, 3),
        factuality=validate_bullet_texts([bullet.text for bullet in selected], profile),
    )


def _approved_candidates(profile: CandidateProfile) -> list[ApprovedBullet]:
    bullets: list[ApprovedBullet] = []
    for project in profile.projects:
        if not is_approved(project.verification_status):
            continue
        skills = _canonical_skills(project.technologies)
        for text in (project.results, project.contribution, project.description):
            for sentence in _sentences(text):
                bullets.append(
                    ApprovedBullet(
                        text=sentence,
                        kind=BulletKind.PROJECT,
                        source_label=project.name,
                        skills=skills,
                    )
                )
    for experience in profile.experiences:
        if not is_approved(experience.verification_status):
            continue
        skills = _canonical_skills(_mentions(experience.description))
        label = f"{experience.role} at {experience.organization}"
        for sentence in _sentences(experience.description):
            bullets.append(
                ApprovedBullet(
                    text=sentence,
                    kind=BulletKind.EXPERIENCE,
                    source_label=label,
                    skills=skills,
                )
            )
    for record in profile.evidence_records:
        if not is_approved(record.verification_status):
            continue
        bullets.append(
            ApprovedBullet(
                text=record.claim.strip(),
                kind=BulletKind.EVIDENCE,
                source_label=record.claim_type,
                skills=_canonical_skills(_mentions(record.claim)),
            )
        )
    return bullets


def _select_for_requirements(
    candidates: list[ApprovedBullet],
    required: list[JobRequirement],
    index: EvidenceIndex,
    matched_skills: set[str],
) -> list[ApprovedBullet]:
    selected: list[ApprovedBullet] = []
    used: set[tuple[str, str]] = set()
    for unit in _units(required):
        approved_skill = _approved_skill_in(unit, index)
        if approved_skill is None or approved_skill not in matched_skills:
            continue
        bullet = _best_bullet(candidates, {member.name for member in unit})
        if bullet is None:
            continue
        if _key(bullet) in used:
            continue
        selected.append(bullet.model_copy(update={"requirement": approved_skill}))
        used.add(_key(bullet))
    return selected


def _best_bullet(
    candidates: list[ApprovedBullet], skill_names: set[str]
) -> ApprovedBullet | None:
    relevant = [
        bullet for bullet in candidates if skill_names.intersection(bullet.skills)
    ]
    if not relevant:
        return None
    return min(
        relevant,
        key=lambda bullet: (
            _KIND_ORDER[bullet.kind],
            -_skill_hits(bullet, skill_names),
            -len(bullet.text),
        ),
    )


def _skill_hits(bullet: ApprovedBullet, skill_names: set[str]) -> int:
    return len(skill_names.intersection(bullet.skills))


def _units(requirements: list[JobRequirement]) -> list[list[JobRequirement]]:
    grouped: dict[str, list[JobRequirement]] = {}
    units: list[list[JobRequirement]] = []
    for requirement in requirements:
        if requirement.alternative_group:
            grouped.setdefault(requirement.alternative_group, []).append(requirement)
        else:
            units.append([requirement])
    units.extend(grouped.values())
    return units


def _approved_skill_in(unit: list[JobRequirement], index: EvidenceIndex) -> str | None:
    for member in unit:
        if any(
            is_approved(ref.verification_status)
            for ref in index.evidence_for(member.name)
        ):
            return member.name
    return None


def _has_unreviewed(index: EvidenceIndex, skill: str) -> bool:
    return any(
        ref.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED
        for ref in index.evidence_for(skill)
    )


def _skills_line(
    profile: CandidateProfile,
    required: list[JobRequirement],
    preferred: list[JobRequirement],
) -> list[str]:
    approved = {
        canonical_skill(skill.canonical_name)
        for skill in profile.skills
        if is_approved(skill.verification_status)
    }
    for project in profile.projects:
        if is_approved(project.verification_status):
            approved.update(_canonical_skills(project.technologies))
    for experience in profile.experiences:
        if is_approved(experience.verification_status):
            approved.update(_canonical_skills(_mentions(experience.description)))

    ordered: list[str] = []
    for requirement in required + preferred:
        if requirement.name in approved and requirement.name not in ordered:
            ordered.append(requirement.name)
    ordered.extend(sorted(approved - set(ordered)))
    return ordered


def _warnings(
    *,
    profile: CandidateProfile,
    pending: list[str],
    gaps: list[str],
    bullets: list[ApprovedBullet],
    total_units: int,
) -> list[str]:
    warnings: list[str] = []
    if not bullets:
        warnings.append(
            "No confirmed projects or experience were found, so only a skills "
            "line can be produced."
        )
    if pending:
        warnings.append(
            f"{len(pending)} required skill(s) rest on unreviewed claims; "
            "confirm them in your profile before using this resume: "
            f"{', '.join(pending)}."
        )
    if gaps and total_units:
        warnings.append(
            f"{len(gaps)} of {total_units} required skill(s) have no supporting "
            f"evidence: {', '.join(gaps)}."
        )
    if profile.summary is None:
        warnings.append("The profile has no summary; the resume will omit one.")
    return warnings


def _canonical_skills(values: list[str]) -> list[str]:
    return [canonical for canonical in map(canonical_skill, values) if canonical]


def _mentions(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for entry in SKILL_TAXONOMY:
        names = (entry.canonical, *entry.aliases)
        if any(_contains(lowered, name) for name in names):
            found.append(entry.canonical)
    return found


def _contains(lowered_text: str, phrase: str) -> bool:
    pattern = (
        r"(?<![a-z0-9])"
        + r"\s+".join(re.escape(part) for part in phrase.lower().split())
        + r"(?![a-z0-9])"
    )
    return re.search(pattern, lowered_text) is not None


def _sentences(text: str | None) -> list[str]:
    if not text:
        return []
    cleaned = text.replace("\u2022", " ")
    parts = [part.strip(" -;\t") for part in _SENTENCE_SPLIT.split(cleaned)]
    return [part for part in parts if len(part.split()) >= 3]


def _key(bullet: ApprovedBullet) -> tuple[str, str]:
    return (bullet.kind.value, " ".join(bullet.text.lower().split()))
