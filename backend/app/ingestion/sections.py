SECTION_HEADINGS: dict[str, str] = {
    # summary
    "summary": "summary",
    "professional summary": "summary",
    "profile summary": "summary",
    "profile": "summary",
    "objective": "summary",
    "career objective": "summary",
    "about me": "summary",
    "about": "summary",
    # education
    "education": "education",
    "educational background": "education",
    "academic background": "education",
    "academics": "education",
    "academic qualifications": "education",
    "qualifications": "education",
    "education and training": "education",
    # skills
    "skills": "skills",
    "technical skills": "skills",
    "technical expertise": "skills",
    "core skills": "skills",
    "competencies": "skills",
    "skills and tools": "skills",
    "skills and interests": "skills",
    "tools and technologies": "skills",
    "technologies": "skills",
    "tech stack": "skills",
    "expertise": "skills",
    "proficiencies": "skills",
    # projects
    "projects": "projects",
    "project experience": "projects",
    "personal projects": "projects",
    "selected projects": "projects",
    "open source": "projects",
    "open source contributions": "projects",
    "research": "projects",
    "research projects": "projects",
    # experience
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment history": "experience",
    "work history": "experience",
    "internships": "experience",
    "internship": "experience",
    "internship experience": "experience",
    "research experience": "experience",
    "teaching experience": "experience",
    "leadership experience": "experience",
    "volunteer experience": "experience",
    "extracurricular experience": "experience",
}

# Headings that end the previous section but are not parsed into the profile.
IGNORED_SECTION_HEADINGS: dict[str, str] = {
    "certifications": "certifications",
    "certificates": "certifications",
    "licenses and certifications": "certifications",
    "achievements": "achievements",
    "awards": "achievements",
    "honors": "achievements",
    "honors and awards": "achievements",
    "accomplishments": "achievements",
    "publications": "publications",
    "languages": "languages",
    "interests": "interests",
    "hobbies": "interests",
    "activities": "activities",
    "leadership": "leadership",
    "volunteer": "volunteer",
    "references": "references",
    "coursework": "coursework",
    "relevant coursework": "coursework",
}

HEADER_SECTION = "header"


def _normalize_heading(line: str) -> str:
    normalized = line.strip().rstrip(":").strip().lower()
    normalized = normalized.replace("&", " and ")
    return " ".join(normalized.split())


def canonical_heading(line: str) -> str | None:
    normalized = _normalize_heading(line)
    if normalized in SECTION_HEADINGS:
        return SECTION_HEADINGS[normalized]
    if normalized in IGNORED_SECTION_HEADINGS:
        return IGNORED_SECTION_HEADINGS[normalized]
    return None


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
