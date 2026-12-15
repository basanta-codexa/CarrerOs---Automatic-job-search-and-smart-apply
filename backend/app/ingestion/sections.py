SECTION_HEADINGS: dict[str, str] = {
    "summary": "summary",
    "professional summary": "summary",
    "profile summary": "summary",
    "objective": "summary",
    "career objective": "summary",
    "about me": "summary",
    "education": "education",
    "educational background": "education",
    "academic background": "education",
    "academics": "education",
    "skills": "skills",
    "technical skills": "skills",
    "technical expertise": "skills",
    "core skills": "skills",
    "competencies": "skills",
    "projects": "projects",
    "project experience": "projects",
    "personal projects": "projects",
    "selected projects": "projects",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment history": "experience",
    "work history": "experience",
}

HEADER_SECTION = "header"


def canonical_heading(line: str) -> str | None:
    normalized = " ".join(line.strip().rstrip(":").strip().lower().split())
    return SECTION_HEADINGS.get(normalized)


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = HEADER_SECTION

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading = canonical_heading(line)
        if heading is not None:
            current = heading
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)

    return sections
