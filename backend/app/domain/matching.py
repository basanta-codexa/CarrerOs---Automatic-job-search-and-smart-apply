"""Evidence-aware job matching (scoring version ``matching-v1``).

Eligibility is evaluated first and never hidden by a score. Component
weights follow the master spec; components with no underlying data
(e.g. education fit before education requirements exist) are omitted and
the remaining weights renormalize, so sparse listings are not penalized
for missing signals.
"""

from pydantic import BaseModel, Field

from app.domain.candidate import CandidateProfile, VerificationStatus
from app.domain.eligibility import (
    EligibilityResult,
    candidate_level,
    evaluate_eligibility,
)
from app.domain.evidence import EvidenceIndex, EvidenceRef, build_evidence_index
from app.domain.jobs import JobListing, Seniority, WorkMode
from app.domain.requirements import (
    ExtractedRequirements,
    JobRequirement,
    RequirementType,
    extract_requirements,
)

SCORING_VERSION = "matching-v1"

_WEIGHTS = {
    "required_skill_coverage": 35.0,
    "project_evidence": 20.0,
    "seniority_fit": 15.0,
    "preferred_skill_coverage": 10.0,
    "location_fit": 10.0,
}

_STATUS_WEIGHTS = {
    VerificationStatus.CANDIDATE_CONFIRMED: 1.0,
    VerificationStatus.CANDIDATE_CORRECTED: 1.0,
    VerificationStatus.SOURCE_VERIFIED: 1.0,
    VerificationStatus.EXTRACTED_UNREVIEWED: 0.5,
    VerificationStatus.REJECTED: 0.0,
}


class MatchedRequirement(BaseModel):
    requirement: str
    evidence: list[str] = Field(default_factory=list)


class MatchResult(BaseModel):
    canonical_url: str
    company: str
    title: str
    overall_score: float = Field(ge=0.0, le=100.0)
    eligibility: EligibilityResult
    component_scores: dict[str, float] = Field(default_factory=dict)
    strong_matches: list[MatchedRequirement] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    uncertain_requirements: list[str] = Field(default_factory=list)
    explanation: str = ""
    scoring_version: str = SCORING_VERSION


def match_job(
    profile: CandidateProfile,
    listing: JobListing,
    extracted: ExtractedRequirements | None = None,
    evidence_index: EvidenceIndex | None = None,
) -> MatchResult:
    extracted = extracted or extract_requirements(listing)
    index = evidence_index or build_evidence_index(profile)
    eligibility = evaluate_eligibility(profile, listing, extracted)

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
    # A skill mentioned in both segments counts once, as required.
    required_names = {requirement.name for requirement in required}
    preferred = [r for r in preferred if r.name not in required_names]
    all_requirements = required + preferred

    required_units = _requirement_units(required)
    preferred_units = _requirement_units(preferred)

    strong: list[MatchedRequirement] = []
    missing: list[str] = []
    uncertain: list[str] = []
    for requirement in all_requirements:
        refs = index.evidence_for(requirement.name)
        best = _best_weight(refs)
        if best >= 1.0:
            strong.append(
                MatchedRequirement(
                    requirement=requirement.name,
                    evidence=[ref.label for ref in refs if _weight(ref) >= 1.0],
                )
            )
        elif best > 0:
            uncertain.append(requirement.name)
        elif not _alternative_satisfied(requirement, all_requirements, index):
            missing.append(requirement.name)

    components: dict[str, float] = {}
    if required_units:
        components["required_skill_coverage"] = 100.0 * _unit_coverage(
            required_units, index
        )
        components["project_evidence"] = 100.0 * _project_coverage(
            required_units, index
        )
    if preferred_units:
        components["preferred_skill_coverage"] = 100.0 * _unit_coverage(
            preferred_units, index
        )
    seniority_fit = _seniority_fit(profile, listing, extracted)
    if seniority_fit is not None:
        components["seniority_fit"] = seniority_fit
    location_fit = _location_fit(profile, listing, eligibility)
    if location_fit is not None:
        components["location_fit"] = location_fit

    overall = _weighted_average(components)

    return MatchResult(
        canonical_url=str(listing.canonical_url),
        company=listing.company,
        title=listing.title,
        overall_score=round(overall, 1),
        eligibility=eligibility,
        component_scores={key: round(value, 1) for key, value in components.items()},
        strong_matches=strong,
        missing_requirements=missing,
        uncertain_requirements=uncertain,
        explanation=_build_explanation(
            eligibility=eligibility,
            overall=overall,
            strong=strong,
            missing=missing,
            uncertain=uncertain,
            uncertainties=extracted.uncertainties,
        ),
    )


def _weight(ref: EvidenceRef) -> float:
    return _STATUS_WEIGHTS.get(ref.verification_status, 0.0)


def _best_weight(refs: list[EvidenceRef]) -> float:
    return max((_weight(ref) for ref in refs), default=0.0)


def _requirement_units(
    requirements: list[JobRequirement],
) -> list[list[JobRequirement]]:
    grouped: dict[str, list[JobRequirement]] = {}
    units: list[list[JobRequirement]] = []
    for requirement in requirements:
        if requirement.alternative_group:
            grouped.setdefault(requirement.alternative_group, []).append(requirement)
        else:
            units.append([requirement])
    units.extend(grouped.values())
    return units


def _unit_coverage(units: list[list[JobRequirement]], index: EvidenceIndex) -> float:
    if not units:
        return 0.0
    scores = [
        max(_best_weight(index.evidence_for(req.name)) for req in unit)
        for unit in units
    ]
    return sum(scores) / len(scores)


def _project_coverage(units: list[list[JobRequirement]], index: EvidenceIndex) -> float:
    if not units:
        return 0.0
    scores = []
    for unit in units:
        best = 0.0
        for requirement in unit:
            for ref in index.evidence_for(requirement.name):
                if ref.source_type == "project" and _weight(ref) > best:
                    best = _weight(ref)
        scores.append(best)
    return sum(scores) / len(scores)


def _alternative_satisfied(
    requirement: JobRequirement,
    all_requirements: list[JobRequirement],
    index: EvidenceIndex,
) -> bool:
    if not requirement.alternative_group:
        return False
    return any(
        _best_weight(index.evidence_for(other.name)) > 0
        for other in all_requirements
        if other.alternative_group == requirement.alternative_group
    )


def _seniority_fit(
    profile: CandidateProfile,
    listing: JobListing,
    extracted: ExtractedRequirements,
) -> float | None:
    job_level = extracted.seniority
    if job_level == Seniority.UNKNOWN:
        job_level = listing.seniority
    if job_level == Seniority.UNKNOWN:
        return None
    candidate = candidate_level(profile)
    if candidate == Seniority.UNKNOWN:
        return 50.0
    if candidate == job_level:
        return 100.0
    order = {
        Seniority.ENTRY_LEVEL: 0,
        Seniority.JUNIOR: 1,
        Seniority.MID: 2,
        Seniority.SENIOR: 3,
        Seniority.LEAD: 4,
    }
    distance = abs(order[candidate] - order[job_level])
    return {1: 70.0, 2: 35.0}.get(distance, 0.0)


def _location_fit(
    profile: CandidateProfile,
    listing: JobListing,
    eligibility: EligibilityResult,
) -> float | None:
    codes = {issue.code for issue in eligibility.issues}
    if "country_not_eligible" in codes:
        return 0.0
    if "relocation_unknown" in codes:
        return 40.0
    if "eligible_countries_unknown" in codes:
        return 50.0
    if listing.location.work_mode == WorkMode.UNKNOWN and not listing.location.country:
        if not listing.location.eligible_countries:
            return None
    return 85.0


def _weighted_average(components: dict[str, float]) -> float:
    total_weight = sum(_WEIGHTS[name] for name in components)
    if total_weight == 0:
        return 0.0
    return (
        sum(score * _WEIGHTS[name] for name, score in components.items()) / total_weight
    )


def _build_explanation(
    *,
    eligibility: EligibilityResult,
    overall: float,
    strong: list[MatchedRequirement],
    missing: list[str],
    uncertain: list[str],
    uncertainties: list[str],
) -> str:
    lines: list[str] = []
    if eligibility.status.value == "ineligible":
        recommendation = "Not eligible"
    elif overall >= 70:
        recommendation = "Strong match"
    elif overall >= 45:
        recommendation = "Review"
    else:
        recommendation = "Weak match"
    lines.append(f"Recommendation: {recommendation} (score {overall:.1f})")

    if strong:
        lines.append("Strong alignment:")
        for item in strong[:5]:
            lines.append(f"- {item.requirement} ({', '.join(item.evidence[:2])})")
    if missing:
        lines.append("Gaps:")
        for name in missing[:5]:
            lines.append(f"- {name}")
    if uncertain:
        lines.append("Unconfirmed evidence:")
        for name in uncertain[:5]:
            lines.append(f"- {name} (extracted, not yet confirmed)")

    lines.append("Eligibility:")
    if eligibility.issues:
        for issue in eligibility.issues:
            lines.append(f"- {issue.message}")
    else:
        lines.append("- No eligibility issues detected.")

    if uncertainties:
        lines.append("Limitations:")
        for note in uncertainties:
            lines.append(f"- {note}")

    return "\n".join(lines)
