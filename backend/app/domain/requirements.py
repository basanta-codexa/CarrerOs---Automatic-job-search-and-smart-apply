"""Deterministic requirement extraction from job descriptions.

Rule-based first pass: taxonomy phrase matching inside required/preferred
segments of the description. "PyTorch or TensorFlow" becomes an
alternative group satisfied by either skill - never both required.
Seniority comes from the title first; the description is only trusted for
role-intent phrases and explicit experience thresholds.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.jobs import JobListing, Seniority
from app.domain.skills import SKILL_TAXONOMY, skill_category

_REQUIRED_MARKERS = (
    "requirements",
    "qualifications",
    "must have",
    "what you'll bring",
    "what you bring",
    "you have",
    "skills required",
)
_PREFERRED_MARKERS = (
    "preferred",
    "nice to have",
    "bonus",
    "good to have",
    "a plus",
    "plus points",
)

# Title markers are the strongest signal: a title describes the role itself.
_TITLE_SENIORITY_PATTERNS = (
    (
        Seniority.LEAD,
        ("lead", "principal", "staff", "architect", "head of", "director"),
    ),
    (Seniority.SENIOR, ("senior", "sr")),
    (Seniority.JUNIOR, ("junior", "jr", "associate")),
    (
        Seniority.ENTRY_LEVEL,
        (
            "entry level",
            "entry-level",
            "fresher",
            "graduate",
            "intern",
            "internship",
            "trainee",
        ),
    ),
)

# Description markers must state something about *this* role. Bare words like
# "lead" or "senior engineers" usually describe teammates, so only role-intent
# phrases and explicit experience thresholds count here.
_DESCRIPTION_SENIORITY_PATTERNS = (
    (
        Seniority.LEAD,
        (
            "senior level",
            "senior-level",
            "staff level",
            "principal level",
            "tech lead",
            "team lead",
            "engineering lead",
            "lead engineer",
            "principal engineer",
            "staff engineer",
            "head of engineering",
            "engineering manager",
            "10+ years",
            "12+ years",
        ),
    ),
    (
        Seniority.SENIOR,
        (
            "senior level",
            "senior-level",
            "looking for a senior",
            "seeking a senior",
            "hiring a senior",
            "5+ years",
            "6+ years",
            "7+ years",
            "8+ years",
            "minimum of 5 years",
            "at least 5 years",
            "minimum of 7 years",
            "at least 7 years",
        ),
    ),
    (
        Seniority.ENTRY_LEVEL,
        (
            "entry level",
            "entry-level",
            "new grad",
            "new graduate",
            "recent graduate",
            "0-1 years",
            "0-2 years",
            "no prior experience",
        ),
    ),
)


class RequirementType(StrEnum):
    REQUIRED = "required"
    PREFERRED = "preferred"


class Importance(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class JobRequirement(BaseModel):
    name: str
    category: str | None = None
    requirement_type: RequirementType = RequirementType.REQUIRED
    importance: Importance = Importance.MEDIUM
    source_text: str = ""
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    alternative_group: str | None = None


class ExtractedRequirements(BaseModel):
    requirements: list[JobRequirement] = Field(default_factory=list)
    seniority: Seniority = Seniority.UNKNOWN
    uncertainties: list[str] = Field(default_factory=list)


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    inner = r"\s+".join(re.escape(part) for part in phrase.lower().split())
    return re.compile(rf"(?<![a-z0-9]){inner}(?![a-z0-9])")


_SKILL_PATTERNS = [
    (
        entry.canonical,
        [_phrase_pattern(name) for name in (entry.canonical, *entry.aliases)],
    )
    for entry in SKILL_TAXONOMY
]


def extract_requirements(listing: JobListing) -> ExtractedRequirements:
    uncertainties: list[str] = []
    description = listing.description or ""
    if not description.strip():
        uncertainties.append("job description is empty; skills could not be extracted")

    required_text, preferred_text = _split_segments(description)
    requirements: list[JobRequirement] = []
    requirements.extend(_extract_from_segment(required_text, RequirementType.REQUIRED))
    requirements.extend(
        _extract_from_segment(preferred_text, RequirementType.PREFERRED)
    )

    if description.strip() and not requirements:
        uncertainties.append("no known skills were recognized in the description")

    return ExtractedRequirements(
        requirements=requirements,
        seniority=_detect_seniority(listing),
        uncertainties=uncertainties,
    )


def _split_segments(description: str) -> tuple[str, str]:
    lowered = description.lower()
    preferred_start = _find_marker(lowered, _PREFERRED_MARKERS)
    required_start = _find_marker(lowered, _REQUIRED_MARKERS)

    if preferred_start is not None:
        preferred_text = description[preferred_start:]
        head = description[:preferred_start]
    else:
        preferred_text = ""
        head = description

    if required_start is not None and required_start < len(head):
        return head[required_start:], preferred_text
    return head, preferred_text


def _find_marker(lowered: str, markers: tuple[str, ...]) -> int | None:
    positions = [lowered.find(marker) for marker in markers]
    found = [pos for pos in positions if pos >= 0]
    return min(found) if found else None


def _extract_from_segment(
    text: str, requirement_type: RequirementType
) -> list[JobRequirement]:
    if not text.strip():
        return []
    lowered = text.lower()
    spans = [
        (match.start(), match.group(0).strip())
        for match in re.finditer(r"[^.;\n]+(?:[.;\n]+|$)", text)
        if match.group(0).strip()
    ]
    sentences = [sentence for _, sentence in spans]

    found: dict[str, JobRequirement] = {}
    for canonical, patterns in _SKILL_PATTERNS:
        match = next((p.search(lowered) for p in patterns if p.search(lowered)), None)
        if match is None:
            continue
        sentence = _sentence_containing(spans, match.start())
        found[canonical] = JobRequirement(
            name=canonical,
            category=skill_category(canonical),
            requirement_type=requirement_type,
            importance=(
                Importance.HIGH
                if requirement_type == RequirementType.REQUIRED
                else Importance.LOW
            ),
            source_text=sentence[:200],
        )

    _mark_alternatives(found, sentences)
    return list(found.values())


def _mark_alternatives(found: dict[str, JobRequirement], sentences: list[str]) -> None:
    group_counter = 0
    for sentence in sentences:
        lowered = sentence.lower()
        if " or " not in f" {lowered} ":
            continue
        parts = lowered.split(" or ")
        for left_text, right_text in zip(parts, parts[1:], strict=False):
            left_skills = _skills_in_text(left_text, found)
            right_skills = _skills_in_text(right_text, found)
            if not left_skills or not right_skills:
                continue
            left_name = left_skills[-1][1]
            right_name = right_skills[0][1]
            group = (
                found[left_name].alternative_group
                or found[right_name].alternative_group
            )
            if group is None:
                group_counter += 1
                group = f"alt-{group_counter}"
            found[left_name].alternative_group = group
            found[right_name].alternative_group = group


def _skills_in_text(
    lowered_text: str, found: dict[str, JobRequirement]
) -> list[tuple[int, str]]:
    positioned: list[tuple[int, str]] = []
    for name, patterns in _SKILL_PATTERNS:
        if name not in found:
            continue
        matches = [pattern.search(lowered_text) for pattern in patterns]
        starts = [match.start() for match in matches if match]
        if starts:
            positioned.append((min(starts), name))
    return sorted(positioned)


def _sentence_containing(spans: list[tuple[int, str]], char_pos: int) -> str:
    last = spans[0][1] if spans else ""
    for start, sentence in spans:
        if start <= char_pos:
            last = sentence
        else:
            break
    else:
        last = spans[-1][1] if spans else ""
    return last


def _detect_seniority(listing: JobListing) -> Seniority:
    """Title first, then only unambiguous description phrases.

    Returns ``UNKNOWN`` when neither source is explicit; an unknown level is
    safer than a wrong one, because a false senior signal blocks candidates.
    """
    for seniority, phrases in _TITLE_SENIORITY_PATTERNS:
        if any(_contains_phrase(listing.title.lower(), phrase) for phrase in phrases):
            return seniority
    for seniority, phrases in _DESCRIPTION_SENIORITY_PATTERNS:
        if any(
            _contains_phrase(listing.description.lower(), phrase) for phrase in phrases
        ):
            return seniority
    return listing.seniority


def _contains_phrase(lowered_text: str, phrase: str) -> bool:
    inner = r"\s+".join(re.escape(part) for part in phrase.lower().split())
    return re.search(rf"(?<![a-z0-9]){inner}(?![a-z0-9])", lowered_text) is not None
