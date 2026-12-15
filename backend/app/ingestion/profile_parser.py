"""Deterministic first-pass parsing of resume sections into a draft profile.

Everything produced here keeps the default ``extracted_unreviewed``
verification status: a human must confirm it before use. Parsing of
projects, education, and experience entries is a later step; those
sections are intentionally ignored here.
"""

import re
from collections.abc import Mapping

from app.domain.candidate import CandidateProfile, Skill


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
