"""Deterministic first-pass parsing of resume sections into a draft profile.

Everything produced here keeps the default ``extracted_unreviewed``
verification status: a human must confirm it before use. Projects,
education, and experience entries use deliberately rough line-based
heuristics (one line per entry; `` - ``, `` | ``, `` at `` and comma
separators, plus year ranges). Where an institution or organization
cannot be separated from its line, the placeholder ``"Unknown"`` is
used for the human to fix - values are never invented.
"""

import re
from collections.abc import Mapping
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
_SKILL_SPLIT_RE = re.compile(r"[,;|]")
_BULLET_CHARS = "-*•·"


def parse_candidate_profile(sections: Mapping[str, list[str]]) -> CandidateProfile:
    header = sections.get("header", [])
    if not header:
        raise ProfileParseError("no header section to take the candidate name from")

    full_name = header[0].strip()
    if _EMAIL_RE.search(full_name) or _URL_RE.search(full_name):
        raise ProfileParseError("could not find a candidate name in the header section")

    header_text = " ".join(header)
    email_match = _EMAIL_RE.search(header_text)
    summary_lines = sections.get("summary", [])

    return CandidateProfile(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        professional_links=_extract_links(header_text),
        summary=" ".join(summary_lines) if summary_lines else None,
        skills=_parse_skills(sections.get("skills", [])),
        projects=_parse_projects(sections.get("projects", [])),
        education=_parse_education(sections.get("education", [])),
        experiences=_parse_experiences(sections.get("experience", [])),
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


def _parse_skills(lines: list[str]) -> list[Skill]:
    skills: list[Skill] = []
    seen: set[str] = set()
    for line in lines:
        for token in _SKILL_SPLIT_RE.split(line):
            name = token.strip().lstrip(_BULLET_CHARS).strip()
            if not name:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            skills.append(Skill(canonical_name=name))
    return skills


_YEAR_RANGE_RE = re.compile(
    r"\(?\b(\d{4})\s*[-–—]\s*(\d{4}|present)\b\)?", re.IGNORECASE
)
_SINGLE_YEAR_RE = re.compile(r"\(\s*(\d{4})\s*\)")


def _clean_line(line: str) -> str:
    return line.strip().lstrip(_BULLET_CHARS).strip()


def _collapse_spaces(text: str) -> str:
    return " ".join(text.split()).strip(" -|•·,;")


def _extract_dates(line: str) -> tuple[date | None, date | None, str]:
    match = _YEAR_RANGE_RE.search(line)
    if match:
        start = date(int(match.group(1)), 1, 1)
        end_year = match.group(2)
        end = None if end_year.lower() == "present" else date(int(end_year), 12, 31)
        cleaned = _collapse_spaces(line[: match.start()] + " " + line[match.end() :])
        return start, end, cleaned
    match = _SINGLE_YEAR_RE.search(line)
    if match:
        year = int(match.group(1))
        cleaned = _collapse_spaces(line[: match.start()] + " " + line[match.end() :])
        return date(year, 1, 1), date(year, 12, 31), cleaned
    return None, None, line


def _split_once(line: str, separators: tuple[str, ...]) -> tuple[str, str]:
    for separator in separators:
        if separator in line:
            left, right = line.split(separator, 1)
            return left.strip(), right.strip()
    return line.strip(), ""


def _parse_projects(lines: list[str]) -> list[Project]:
    projects: list[Project] = []
    for raw_line in lines:
        start_date, end_date, line = _extract_dates(_clean_line(raw_line))
        if not line:
            continue
        name, description = _split_once(line, (" - ", " | "))
        projects.append(
            Project(
                name=name,
                description=description,
                start_date=start_date,
                end_date=end_date,
            )
        )
    return projects


def _parse_education(lines: list[str]) -> list[Education]:
    entries: list[Education] = []
    for raw_line in lines:
        start_date, end_date, line = _extract_dates(_clean_line(raw_line))
        parts = [part.strip() for part in line.split(",") if part.strip()]
        if not parts:
            continue
        entries.append(
            Education(
                degree=parts[0],
                institution=", ".join(parts[1:]) if len(parts) > 1 else "Unknown",
                start_date=start_date,
                end_date=end_date,
            )
        )
    return entries


def _parse_experiences(lines: list[str]) -> list[Experience]:
    entries: list[Experience] = []
    for raw_line in lines:
        start_date, end_date, line = _extract_dates(_clean_line(raw_line))
        if not line:
            continue
        role, organization = _split_role_org(line)
        entries.append(
            Experience(
                role=role,
                organization=organization,
                start_date=start_date,
                end_date=end_date,
            )
        )
    return entries


def _split_role_org(line: str) -> tuple[str, str]:
    role, organization = _split_once(line, (" | ", " - "))
    if organization:
        return role, organization
    match = re.search(r"\s+at\s+", line, flags=re.IGNORECASE)
    if match:
        return line[: match.start()].strip(), line[match.end() :].strip()
    return line.strip(), "Unknown"
