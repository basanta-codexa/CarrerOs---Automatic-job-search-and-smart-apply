"""Deterministic first-pass parsing of resume sections into a draft profile.

Everything produced here keeps the default ``extracted_unreviewed``
verification status: a human must confirm it before use. Resume entries are
usually multi-line blocks, so education, experience, and project sections are
grouped into blocks using layout heuristics (entry header lines, bullets,
wrapped continuations) instead of assuming one entry per line. Where a value
cannot be separated reliably, ``"Unknown"`` is used for the human to fix -
values are never invented.
"""

import re
from calendar import monthrange
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from app.domain.candidate import (
    CandidateProfile,
    Education,
    Experience,
    Project,
    Skill,
)


class ProfileParseError(ValueError):
    """Raised when a resume cannot be parsed into a draft profile."""


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?){2,5}\d{2,5}")
_BULLET_CHARS = "-*•·▪◦‣"

_OPENERS = {"(": ")", "[": "]", "{": "}"}


# ---------------------------------------------------------------------------
# Small shared helpers
# ---------------------------------------------------------------------------


def _clean_line(line: str) -> str:
    return line.strip().lstrip(_BULLET_CHARS).strip()


def _is_bullet(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and stripped[0] in _BULLET_CHARS


def _collapse_spaces(text: str) -> str:
    text = re.sub(r"\(\s*\)", " ", text)
    return " ".join(text.split()).strip(" -–—|•·,;:(")


def _paren_balance(text: str) -> int:
    balance = 0
    for char in text:
        if char in _OPENERS:
            balance += 1
        elif char in _OPENERS.values():
            balance -= 1
    return balance


def _split_top_level(text: str) -> list[str]:
    """Split on commas/semicolons/pipes that are outside (), [] or {}."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char in _OPENERS:
            depth += 1
        elif char in _OPENERS.values() and depth:
            depth -= 1
        if char in ",;|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


def _join_wrapped(lines: list[str]) -> list[str]:
    """Merge lines that were wrapped mid-parenthesis or mid-list."""
    joined: list[str] = []
    buffer = ""
    max_width = max((len(line.strip()) for line in lines), default=0)
    wrap_threshold = max(60, int(max_width * 0.9))
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if not buffer:
            buffer = line
            continue
        next_is_category = bool(re.match(r"^[A-Za-z][A-Za-z ,&/()-]{0,46}:", line))
        if next_is_category:
            joined.append(buffer)
            buffer = line
            continue
        candidate = f"{buffer} {line}".strip()
        should_merge = (
            _paren_balance(candidate) > 0
            or buffer.endswith((",", "|", ";"))
            or len(buffer) >= wrap_threshold
        )
        if should_merge:
            buffer = candidate
        else:
            joined.append(buffer)
            buffer = line
    if buffer:
        joined.append(buffer)
    return joined


def _split_once(line: str, separators: tuple[str, ...]) -> tuple[str, str]:
    for separator in separators:
        if separator in line:
            left, right = line.split(separator, 1)
            return left.strip(), right.strip()
    return line.strip(), ""


def _is_prose(line: str) -> bool:
    return len(line) > 90 or len(line.split()) > 12


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_TOKEN = rf"(?:(?:{_MONTH_PATTERN})\.?\s+)?(?:19|20)\d{{2}}"
_DATE_RANGE_RE = re.compile(
    rf"\b({_DATE_TOKEN})\s*(?:-|–|—|to|until)\s*"
    rf"({_DATE_TOKEN}|present|current|now|ongoing)\b",
    re.IGNORECASE,
)
_PAREN_DATE_RE = re.compile(rf"\(\s*({_DATE_TOKEN})\s*\)", re.IGNORECASE)
_ONLY_DATE_RE = re.compile(rf"^\s*({_DATE_TOKEN})\s*$", re.IGNORECASE)
_PRESENT_WORDS = {"present", "current", "now", "ongoing"}


def _parse_date_token(token: str, *, end: bool) -> date | None:
    parts = token.lower().rstrip(".").split()
    if len(parts) == 2:
        month = _MONTHS.get(parts[0].rstrip("."))
        if month is None or not parts[1].isdigit():
            return None
        year = int(parts[1])
        day = monthrange(year, month)[1] if end else 1
        return date(year, month, day)
    if len(parts) == 1 and parts[0].isdigit():
        year = int(parts[0])
        return date(year, 12, 31) if end else date(year, 1, 1)
    return None


def _remove_span(line: str, start: int, end: int) -> str:
    return _collapse_spaces(line[:start] + " " + line[end:])


def _extract_dates(line: str) -> tuple[date | None, date | None, str]:
    """Pull one date or date range out of a line, returning the remainder."""
    match = _DATE_RANGE_RE.search(line)
    if match:
        start = _parse_date_token(match.group(1), end=False)
        end_token = match.group(2).lower()
        end = (
            None
            if end_token in _PRESENT_WORDS
            else _parse_date_token(end_token, end=True)
        )
        if start is not None:
            return start, end, _remove_span(line, match.start(), match.end())
    match = _PAREN_DATE_RE.search(line)
    if match:
        return (
            _parse_date_token(match.group(1), end=False),
            _parse_date_token(match.group(1), end=True),
            _remove_span(line, match.start(), match.end()),
        )
    match = _ONLY_DATE_RE.match(line)
    if match:
        return (
            _parse_date_token(match.group(1), end=False),
            _parse_date_token(match.group(1), end=True),
            "",
        )
    return None, None, line


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

_LINK_WORDS = frozenset(
    {
        "linkedin",
        "github",
        "gitlab",
        "portfolio",
        "website",
        "blog",
        "medium",
        "kaggle",
        "leetcode",
        "hackerrank",
        "codeforces",
        "twitter",
        "devpost",
    }
)

_LEVEL_MARKERS = (
    ("fresher", ("fresher",)),
    (
        "entry-level",
        ("entry level", "entry-level", "new grad", "recent graduate", "early career"),
    ),
    ("student", ("student", "undergraduate")),
)


def _extract_links(text: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for raw_url in _URL_RE.findall(text):
        url = raw_url.rstrip(".,;:!?")
        if url and url not in seen:
            seen.add(url)
            links.append(url)
    return links


def _find_phone(text: str) -> str | None:
    for match in _PHONE_RE.finditer(text):
        candidate = match.group(0).strip(" .-")
        if sum(char.isdigit() for char in candidate) >= 10:
            return candidate
    return None


def _header_segments(line: str) -> list[str]:
    text = _EMAIL_RE.sub(" ", line)
    text = _URL_RE.sub(" ", text)
    phone = _find_phone(text)
    if phone:
        text = text.replace(phone, " ")
    parts = re.split(r"\s*[|•·]\s*", text)
    return [part.strip(" ,.-") for part in parts if part.strip(" ,.-")]


def _find_name(header_lines: list[str]) -> str | None:
    for line in header_lines:
        for segment in _header_segments(line):
            if "," in segment or any(char.isdigit() for char in segment):
                continue
            words = segment.split()
            if not words or len(words) > 5 or len(segment) > 60:
                continue
            if not any(char.isalpha() for char in segment):
                continue
            if segment.lower() in _LINK_WORDS:
                continue
            return segment
    return None


def _find_location(header_lines: list[str]) -> str | None:
    best: tuple[int, str] | None = None
    for line in header_lines:
        for segment in _header_segments(line):
            if any(char.isdigit() for char in segment):
                continue
            if segment.lower() in _LINK_WORDS or "," not in segment:
                continue
            score = segment.count(",")
            if best is None or score > best[0]:
                best = (score, segment)
    return best[1] if best else None


def _infer_experience_level(text: str) -> str | None:
    lowered = text.lower()
    for level, markers in _LEVEL_MARKERS:
        if any(marker in lowered for marker in markers):
            return level
    return None


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

_CATEGORY_WORDS = frozenset(
    {
        "language",
        "languages",
        "programming",
        "skills",
        "skill",
        "tools",
        "tool",
        "technologies",
        "technology",
        "tech",
        "frameworks",
        "framework",
        "libraries",
        "library",
        "databases",
        "database",
        "cloud",
        "devops",
        "backend",
        "frontend",
        "web",
        "ml",
        "ai",
        "machine",
        "learning",
        "data",
        "platform",
        "platforms",
        "software",
        "systems",
        "other",
        "expertise",
        "proficiencies",
        "competencies",
        "concepts",
        "domains",
        "methodologies",
        "interests",
    }
)
_PURE_CATEGORY_TOKENS = frozenset(
    {
        "languages",
        "skills",
        "tools",
        "technologies",
        "frameworks",
        "libraries",
        "databases",
        "platforms",
        "technical skills",
    }
)


def _looks_like_category(prefix: str) -> bool:
    text = prefix.strip()
    if not text or len(text) > 48:
        return False
    if any(char.isdigit() for char in text):
        return False
    words = [
        word.strip("()./&,")
        for word in re.split(r"[\s,/&]+", text)
        if word.strip("()./&,")
    ]
    if not words or len(words) > 8:
        return False
    if any(word.lower() in _CATEGORY_WORDS for word in words):
        return True
    return "," not in text and len(words) >= 2


def _clean_skill(token: str) -> str:
    name = _clean_line(token)
    name = " ".join(name.split()).strip(":;,")
    if not name or len(name) > 80:
        return ""
    if _paren_balance(name) != 0:
        return ""
    if name.lower() in _PURE_CATEGORY_TOKENS:
        return ""
    return name


def _parse_skills(lines: list[str]) -> list[Skill]:
    skills: list[Skill] = []
    seen: set[str] = set()
    for logical in _join_wrapped(lines):
        cleaned = _clean_line(logical)
        if not cleaned:
            continue
        category: str | None = None
        prefix, separator, rest = cleaned.partition(":")
        if separator and _looks_like_category(prefix):
            category = " ".join(prefix.split())
            tokens = _split_top_level(rest)
        elif separator and prefix.strip() and _paren_balance(prefix) == 0:
            tokens = [prefix.strip(), *_split_top_level(rest)]
        else:
            tokens = _split_top_level(cleaned)
        for token in tokens:
            name = _clean_skill(token)
            if not name:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            skills.append(Skill(canonical_name=name, category=category))
    return skills


# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------

_DEGREE_RE = re.compile(
    r"\b(bachelor|master|doctorate|ph\.?\s?d|b\.?\s?tech|m\.?\s?tech|"
    r"b\.?\s?sc|m\.?\s?sc|b\.?\s?ca|m\.?\s?ca|mba|b\.?\s?e|m\.?\s?e|"
    r"b\.?\s?a|m\.?\s?a|b\.?\s?com|m\.?\s?com|diploma|polytechnic|associate|"
    r"high school|higher secondary|senior secondary|intermediate|"
    r"class\s+(?:x|xi|xii)|12th|10th|hsc|ssc)\b",
    re.IGNORECASE,
)
_INSTITUTION_RE = re.compile(
    r"\b(university|college|institute|institution|school|academy|polytechnic|"
    r"iit|nit|iiit|bits)\b",
    re.IGNORECASE,
)
_GRADE_RE = re.compile(
    r"\b(?:cgpa|gpa|grade|percentage|marks)\b\s*[:=-]?\s*"
    r"\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*%?",
    re.IGNORECASE,
)
_LOCATION_LINE_RE = re.compile(
    r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'&-]*(?:,\s*[A-Za-zÀ-ÿ .'&-]+){1,3}$"
)
_FIELD_OF_STUDY_RE = re.compile(r"\bin\s+([A-Za-z][A-Za-z&. ]{2,60})", re.IGNORECASE)


@dataclass
class _EducationEntry:
    institution: str | None = None
    degree: str | None = None
    field_of_study: str | None = None
    grade: str | None = None
    start_date: date | None = None
    end_date: date | None = None

    def has_content(self) -> bool:
        return bool(self.institution or self.degree)

    def has_dates(self) -> bool:
        return self.start_date is not None or self.end_date is not None


def _assign_field_of_study(entry: _EducationEntry) -> None:
    if not entry.degree or entry.field_of_study:
        return
    match = _FIELD_OF_STUDY_RE.search(entry.degree)
    if not match:
        return
    field_name = match.group(1).strip(" .")
    if not field_name or _INSTITUTION_RE.search(field_name):
        return
    entry.field_of_study = field_name


def _education_to_model(entry: _EducationEntry) -> Education | None:
    if not entry.has_content():
        return None
    return Education(
        institution=entry.institution or "Unknown",
        degree=entry.degree or "Unknown",
        field_of_study=entry.field_of_study,
        grade=entry.grade,
        start_date=entry.start_date,
        end_date=entry.end_date,
    )


def _parse_education(lines: list[str]) -> list[Education]:
    entries: list[Education] = []
    current = _EducationEntry()

    def flush() -> None:
        nonlocal current
        model = _education_to_model(current)
        if model is not None:
            entries.append(model)
        current = _EducationEntry()

    for raw in lines:
        start, end, remainder = _extract_dates(_clean_line(raw))
        if start is not None or end is not None:
            if current.has_dates():
                flush()
            current.start_date, current.end_date = start, end
            if not remainder:
                continue
        line = remainder.strip()
        if not line:
            continue
        grade_match = _GRADE_RE.search(line)
        if grade_match:
            if current.grade is None:
                current.grade = grade_match.group(0).strip()
            line = _remove_span(line, grade_match.start(), grade_match.end())
            if not line:
                continue
        has_degree = bool(_DEGREE_RE.search(line))
        has_institution = bool(_INSTITUTION_RE.search(line))
        if has_degree and has_institution and "," in line:
            parts = [part.strip() for part in line.split(",") if part.strip()]
            degree_part = next((p for p in parts if _DEGREE_RE.search(p)), None)
            institution_part = next(
                (p for p in parts if _INSTITUTION_RE.search(p)), None
            )
            if degree_part and institution_part:
                if current.degree or current.institution:
                    flush()
                current.degree = degree_part
                current.institution = institution_part
                _assign_field_of_study(current)
            continue
        if has_degree:
            if current.degree:
                flush()
            current.degree = line
            _assign_field_of_study(current)
        elif has_institution:
            if current.institution:
                flush()
            current.institution = line
        elif _LOCATION_LINE_RE.match(line) and not _DEGREE_RE.search(line):
            continue
        elif current.institution is None and current.degree is None:
            current.institution = line
        elif current.degree is None:
            current.degree = line

    flush()
    return entries


# ---------------------------------------------------------------------------
# Experience
# ---------------------------------------------------------------------------

_ROLE_WORDS = frozenset(
    {
        "intern",
        "engineer",
        "developer",
        "scientist",
        "analyst",
        "consultant",
        "manager",
        "designer",
        "researcher",
        "architect",
        "lead",
        "administrator",
        "specialist",
        "officer",
        "executive",
        "trainee",
        "associate",
        "coordinator",
        "director",
        "head",
        "freelance",
        "founder",
        "instructor",
        "teacher",
        "professor",
        "advocate",
        "accountant",
        "recruiter",
        "strategist",
        "producer",
        "editor",
        "writer",
        "artist",
        "technician",
        "supervisor",
        "advisor",
    }
)
_ORG_WORDS = frozenset(
    {
        "ltd",
        "limited",
        "inc",
        "llc",
        "corp",
        "corporation",
        "technologies",
        "technology",
        "solutions",
        "labs",
        "laboratory",
        "systems",
        "software",
        "services",
        "pvt",
        "private",
        "university",
        "college",
        "institute",
        "company",
        "group",
        "bank",
        "foundation",
        "studio",
        "studios",
        "consulting",
        "agency",
        "school",
        "hospital",
        "media",
    }
)
_REMOTE_WORDS = frozenset(
    {"remote", "hybrid", "on-site", "onsite", "in-office", "in office"}
)
_EMPLOYMENT_TYPES = (
    ("internship", ("intern",)),
    ("contract", ("contract", "contractor")),
    ("part_time", ("part-time", "part time")),
    ("freelance", ("freelance",)),
)


@dataclass
class _ExperienceEntry:
    role: str | None = None
    organization: str | None = None
    description: list[str] = field(default_factory=list)
    start_date: date | None = None
    end_date: date | None = None

    def has_header(self) -> bool:
        return bool(self.role or self.organization)

    def has_dates(self) -> bool:
        return self.start_date is not None or self.end_date is not None


def _word_hits(line: str, vocabulary: frozenset[str]) -> bool:
    words = re.findall(r"[A-Za-z]+", line.lower())
    return any(word in vocabulary for word in words)


def _is_location_line(line: str) -> bool:
    lowered = line.lower().strip()
    if lowered in _REMOTE_WORDS or re.match(r"^remote\b", lowered):
        return True
    return bool(_LOCATION_LINE_RE.match(line) and not _word_hits(line, _ORG_WORDS))


def _classify_experience_line(
    line: str, current: _ExperienceEntry
) -> tuple[str | None, str | None]:
    for separator in (" | ", " - ", " – ", " — "):
        if separator in line:
            left, right = (part.strip() for part in line.split(separator, 1))
            left_org = _word_hits(left, _ORG_WORDS)
            right_org = _word_hits(right, _ORG_WORDS)
            if right_org and not left_org:
                return left, right
            if left_org and not right_org:
                return right, left
            return left, right
    match = re.search(r"\s+at\s+", line, flags=re.IGNORECASE)
    if match:
        return line[: match.start()].strip(), line[match.end() :].strip()
    org_hit = _word_hits(line, _ORG_WORDS)
    role_hit = _word_hits(line, _ROLE_WORDS)
    if org_hit and not role_hit:
        return None, line
    if role_hit:
        return line, None
    if current.role is None:
        return line, None
    if current.organization is None:
        return None, line
    return None, None


def _add_experience_description(
    entry: _ExperienceEntry, text: str, *, bullet: bool
) -> None:
    if not entry.has_header():
        return
    if bullet or not entry.description:
        entry.description.append(text)
    else:
        entry.description[-1] = f"{entry.description[-1]} {text}"


def _experience_to_model(entry: _ExperienceEntry) -> Experience | None:
    if not entry.has_header():
        return None
    role = entry.role or "Unknown"
    lowered = role.lower()
    employment_type = next(
        (
            label
            for label, markers in _EMPLOYMENT_TYPES
            if any(marker in lowered for marker in markers)
        ),
        None,
    )
    return Experience(
        organization=entry.organization or "Unknown",
        role=role,
        employment_type=employment_type,
        description="\n".join(entry.description),
        start_date=entry.start_date,
        end_date=entry.end_date,
    )


def _parse_experiences(lines: list[str]) -> list[Experience]:
    entries: list[Experience] = []
    current = _ExperienceEntry()

    def flush() -> None:
        nonlocal current
        model = _experience_to_model(current)
        if model is not None:
            entries.append(model)
        current = _ExperienceEntry()

    for raw in lines:
        cleaned = _clean_line(raw)
        if not cleaned:
            continue
        bullet = _is_bullet(raw)
        start, end, remainder = _extract_dates(cleaned)
        if start is not None or end is not None:
            if current.has_dates():
                flush()
            current.start_date, current.end_date = start, end
            if not remainder:
                continue
        line = remainder.strip()
        if not line:
            continue
        if bullet or _is_prose(line):
            _add_experience_description(current, line, bullet=bullet)
            continue
        if _is_location_line(line):
            continue
        role, organization = _classify_experience_line(line, current)
        if (role and current.role) or (organization and current.organization):
            flush()
        if role and not current.role:
            current.role = role
        if organization and not current.organization:
            current.organization = organization
        if not role and not organization:
            _add_experience_description(current, line, bullet=False)

    flush()
    return entries


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

_TAG_LINES = frozenset(
    {
        "open source",
        "open-source",
        "personal project",
        "academic project",
        "team project",
        "individual project",
        "hackathon project",
        "side project",
    }
)
_URL_LINE_RE = re.compile(
    r"^(?:(?:https?://|www\.)[\w.-]+|[\w.-]+\.(?:com|org|io|dev|net|ai|in|me|app|co)/)",
    re.IGNORECASE,
)


@dataclass
class _ProjectEntry:
    name: str | None = None
    description: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
    repository_url: str | None = None
    pending_url: str | None = None
    start_date: date | None = None
    end_date: date | None = None

    def has_body(self) -> bool:
        return bool(self.description or self.technologies or self.repository_url)


def _is_url_line(line: str) -> bool:
    return bool(_URL_LINE_RE.match(line.strip()))


def _normalize_url(line: str) -> str:
    url = line.strip().rstrip(".,;:)")
    if not url.lower().startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def _looks_like_tech(line: str) -> bool:
    if len(line) > 120 or line.endswith(".") or ":" in line or "," not in line:
        return False
    parts = _split_top_level(line)
    if len(parts) < 2:
        return False
    return all(len(part.split()) <= 4 for part in parts)


def _is_tag_line(line: str) -> bool:
    return line.lower().strip(" .:") in _TAG_LINES


def _looks_like_continuation(line: str) -> bool:
    if not line:
        return False
    if line[0].islower() or line[0] in "&+":
        return True
    if line.endswith((".", ",", "(", "-", "/", "&")):
        return True
    return line.split()[-1].lower() in {"and", "the", "of", "with", "for"}


def _add_project_description(entry: _ProjectEntry, text: str, *, bullet: bool) -> None:
    if entry.name is None:
        return
    if bullet or not entry.description:
        entry.description.append(text)
    else:
        entry.description[-1] = f"{entry.description[-1]} {text}"


def _project_to_model(entry: _ProjectEntry) -> Project | None:
    if not entry.name:
        return None
    technologies: list[str] = []
    seen: set[str] = set()
    for tech in entry.technologies:
        name = _clean_line(tech)
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        technologies.append(name)
    return Project(
        name=entry.name,
        description="\n".join(entry.description),
        technologies=technologies,
        repository_url=entry.repository_url or entry.pending_url,
        start_date=entry.start_date,
        end_date=entry.end_date,
    )


def _start_project(entry: _ProjectEntry, line: str) -> None:
    name, description = _split_once(line, (" - ", " | "))
    entry.name = name
    if description:
        entry.description.append(description)
    if entry.pending_url is not None:
        entry.repository_url = entry.pending_url
        entry.pending_url = None


def _parse_projects(lines: list[str]) -> list[Project]:
    projects: list[Project] = []
    current = _ProjectEntry()

    def flush() -> None:
        nonlocal current
        model = _project_to_model(current)
        if model is not None:
            projects.append(model)
        current = _ProjectEntry()

    for raw in lines:
        bullet = _is_bullet(raw)
        cleaned = _clean_line(raw)
        if not cleaned:
            continue
        start, end, remainder = _extract_dates(cleaned)
        if start is not None or end is not None:
            current.start_date = start
            current.end_date = end
            cleaned = remainder.strip()
            if not cleaned:
                continue
        if _is_url_line(cleaned):
            if current.name is None:
                current.pending_url = _normalize_url(cleaned)
            elif current.repository_url is None:
                current.repository_url = _normalize_url(cleaned)
            else:
                _add_project_description(current, cleaned, bullet=False)
            continue
        if bullet or _is_prose(cleaned):
            _add_project_description(current, cleaned, bullet=bullet)
            continue
        if _is_tag_line(cleaned):
            continue
        if (
            current.name is not None
            and not current.technologies
            and _looks_like_tech(cleaned)
        ):
            current.technologies = _split_top_level(cleaned)
            continue
        if current.name is None or (
            not _looks_like_continuation(cleaned) and current.has_body()
        ):
            if current.name is not None:
                flush()
            _start_project(current, cleaned)
        else:
            _add_project_description(current, cleaned, bullet=False)

    flush()
    return projects


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


def parse_candidate_profile(sections: Mapping[str, list[str]]) -> CandidateProfile:
    header = sections.get("header", [])
    if not header:
        raise ProfileParseError("no header section to take the candidate name from")
    full_name = _find_name(header)
    if full_name is None:
        raise ProfileParseError("could not find a candidate name in the header section")

    header_text = " ".join(header)
    email_match = _EMAIL_RE.search(header_text)
    summary_lines = sections.get("summary", [])
    summary = (
        " ".join(_clean_line(line) for line in summary_lines if line.strip()) or None
    )

    return CandidateProfile(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone=_find_phone(header_text),
        location=_find_location(header),
        summary=summary,
        experience_level=_infer_experience_level("\n".join([*header, *summary_lines])),
        professional_links=_extract_links(header_text),
        skills=_parse_skills(sections.get("skills", [])),
        projects=_parse_projects(sections.get("projects", [])),
        education=_parse_education(sections.get("education", [])),
        experiences=_parse_experiences(sections.get("experience", [])),
    )
