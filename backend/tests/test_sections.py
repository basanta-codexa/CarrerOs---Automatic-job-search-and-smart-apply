import pytest

from app.ingestion.sections import (
    HEADER_SECTION,
    canonical_heading,
    split_sections,
)

SAMPLE_RESUME = """\
Basanta Example
basanta@example.com

Summary
ML engineer focused on applied deep learning.

Skills
Python, PyTorch

Projects
Image classifier built with PyTorch.

Experience
ML Intern at Example Org.

Education
B.Tech, Example University.
"""


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Education", "education"),
        ("EDUCATION:", "education"),
        ("  Technical Skills  ", "skills"),
        ("Work Experience", "experience"),
        ("Projects", "projects"),
        ("Professional Summary", "summary"),
    ],
)
def test_canonical_heading_matches_known_variants(line: str, expected: str) -> None:
    assert canonical_heading(line) == expected


@pytest.mark.parametrize(
    "line",
    ["Python, PyTorch", "Skills: Python", "Basanta Example", ""],
)
def test_canonical_heading_rejects_content_lines(line: str) -> None:
    assert canonical_heading(line) is None


def test_split_sections_groups_lines_under_headings() -> None:
    sections = split_sections(SAMPLE_RESUME)

    assert sections["header"] == ["Basanta Example", "basanta@example.com"]
    assert sections["summary"] == ["ML engineer focused on applied deep learning."]
    assert sections["skills"] == ["Python, PyTorch"]
    assert sections["projects"] == ["Image classifier built with PyTorch."]
    assert sections["experience"] == ["ML Intern at Example Org."]
    assert sections["education"] == ["B.Tech, Example University."]


def test_heading_lines_are_not_section_content() -> None:
    sections = split_sections(SAMPLE_RESUME)

    assert "Education" not in sections["education"]
    assert "Skills" not in sections["skills"]


def test_no_header_key_when_text_starts_with_heading() -> None:
    sections = split_sections("Skills\nPython")

    assert "header" not in sections
    assert sections["skills"] == ["Python"]


def test_text_without_headings_lands_in_header() -> None:
    sections = split_sections("Basanta\nPython Developer")

    assert sections == {"header": ["Basanta", "Python Developer"]}


def test_repeated_heading_merges_content() -> None:
    sections = split_sections("Projects\nFirst project.\nProjects\nSecond project.")

    assert sections["projects"] == ["First project.", "Second project."]


def test_blank_lines_are_ignored() -> None:
    sections = split_sections("\n\nSkills\n\nPython\n\n")

    assert sections == {"skills": ["Python"]}


def test_heading_variants_are_canonicalized() -> None:
    assert canonical_heading("WORK EXPERIENCE") == "experience"
    assert canonical_heading("Technical Skills:") == "skills"
    assert canonical_heading("Internships") == "experience"
    assert canonical_heading("Open Source Contributions") == "projects"
    assert canonical_heading("Academic Qualifications") == "education"
    assert canonical_heading("Skills & Tools") == "skills"


def test_ignored_headings_are_recognized() -> None:
    assert canonical_heading("CERTIFICATIONS") == "certifications"
    assert canonical_heading("Honors & Awards") == "achievements"
    assert canonical_heading("Publications") == "publications"
    assert canonical_heading("Languages") == "languages"
    assert canonical_heading("Hobbies:") == "interests"


def test_unknown_line_is_not_a_heading() -> None:
    assert canonical_heading("AICore Solutions Pvt Ltd") is None
    assert canonical_heading("Python, PyTorch") is None


def test_ignored_heading_ends_previous_section() -> None:
    sections = split_sections(
        "Jane Doe\n"
        "EDUCATION\n"
        "Example University\n"
        "CERTIFICATIONS\n"
        "Generative AI - Google Cloud\n"
        "SKILLS\n"
        "Python\n"
    )

    assert sections[HEADER_SECTION] == ["Jane Doe"]
    assert sections["education"] == ["Example University"]
    assert sections["certifications"] == ["Generative AI - Google Cloud"]
    assert sections["skills"] == ["Python"]


def test_repeated_section_heading_keeps_collecting_lines() -> None:
    sections = split_sections(
        "Jane Doe\nSkills\nPython\nProjects\nAgent demo\nSkills\nSQL\n"
    )

    assert sections["skills"] == ["Python", "SQL"]
    assert sections["projects"] == ["Agent demo"]
