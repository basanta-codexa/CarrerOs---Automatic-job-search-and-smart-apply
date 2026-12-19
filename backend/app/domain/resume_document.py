"""Render a reviewable resume draft from approved tailoring output.

The document contains no generated prose: headings and labels are fixed,
and every claim is copied verbatim from the candidate's approved profile
data. Rendering refuses to run if the tailoring failed factuality checks.
"""

from datetime import date

from pydantic import BaseModel

from app.domain.candidate import CandidateProfile, Education
from app.domain.tailoring import BulletKind, TailoringResult
from app.domain.verification import is_approved


class FactualityError(ValueError):
    """Raised when a tailoring result has unresolved factuality issues."""


class RenderedResume(BaseModel):
    company: str
    title: str
    job_url: str
    markdown: str


def render_resume(
    profile: CandidateProfile, tailoring: TailoringResult
) -> RenderedResume:
    if not tailoring.factuality.ok:
        raise FactualityError(
            "refusing to render a resume with unresolved factuality issues"
        )

    lines: list[str] = [f"# {profile.full_name}", ""]
    contact = _contact_line(profile)
    if contact:
        lines.extend([contact, ""])

    if profile.summary:
        lines.extend(["## Summary", profile.summary.strip(), ""])

    if tailoring.skills_line:
        lines.extend(["## Skills", ", ".join(tailoring.skills_line), ""])

    experience = _grouped_bullets(tailoring, BulletKind.EXPERIENCE)
    if experience:
        lines.extend(["## Experience"])
        for label, texts in experience:
            lines.append(f"### {label}")
            lines.extend(f"- {text}" for text in texts)
        lines.append("")

    projects = _grouped_bullets(tailoring, BulletKind.PROJECT)
    if projects:
        lines.extend(["## Projects"])
        for label, texts in projects:
            lines.append(f"### {label}")
            lines.extend(f"- {text}" for text in texts)
        lines.append("")

    other = _grouped_bullets(tailoring, BulletKind.EVIDENCE)
    if other:
        lines.extend(["## Additional Experience"])
        for label, texts in other:
            lines.append(f"### {label}")
            lines.extend(f"- {text}" for text in texts)
        lines.append("")

    education = [
        entry for entry in profile.education if is_approved(entry.verification_status)
    ]
    if education:
        lines.append("## Education")
        lines.extend(f"- {_education_line(entry)}" for entry in education)
        lines.append("")

    return RenderedResume(
        company=tailoring.company,
        title=tailoring.title,
        job_url=tailoring.canonical_url,
        markdown="\n".join(lines).strip() + "\n",
    )


def _contact_line(profile: CandidateProfile) -> str:
    parts = [
        part
        for part in (
            str(profile.email) if profile.email else None,
            profile.phone,
            profile.location,
            *(str(link) for link in profile.professional_links),
        )
        if part
    ]
    return " | ".join(parts)


def _grouped_bullets(
    tailoring: TailoringResult, kind: BulletKind
) -> list[tuple[str, list[str]]]:
    groups: dict[str, list[str]] = {}
    for bullet in tailoring.bullets:
        if bullet.kind != kind:
            continue
        groups.setdefault(bullet.source_label, []).append(bullet.text)
    return list(groups.items())


def _education_line(entry: Education) -> str:
    degree = f"{entry.degree}"
    if entry.field_of_study:
        degree = f"{degree}, {entry.field_of_study}"
    dates = _date_range(entry.start_date, entry.end_date)
    suffix = f" ({dates})" if dates else ""
    grade = f" - {entry.grade}" if entry.grade else ""
    return f"{degree} - {entry.institution}{suffix}{grade}"


def _date_range(start: date | None, end: date | None) -> str:
    if start and end:
        return f"{start.year} - {end.year}"
    if end:
        return f"{end.year}"
    if start:
        return f"{start.year} - present"
    return ""
