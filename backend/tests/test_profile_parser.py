from datetime import date

import pytest

from app.domain.candidate import VerificationStatus
from app.ingestion.profile_parser import ProfileParseError, parse_candidate_profile
from app.ingestion.sections import split_sections


def test_parses_name_email_and_links_from_header() -> None:
    profile = parse_candidate_profile(
        {
            "header": [
                "Basanta Example",
                "basanta@example.com | https://github.com/basanta,"
                " https://github.com/basanta",
            ]
        }
    )

    assert profile.full_name == "Basanta Example"
    assert profile.email == "basanta@example.com"
    assert [str(link) for link in profile.professional_links] == [
        "https://github.com/basanta"
    ]


def test_summary_lines_joined() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "summary": ["ML engineer focused on", "applied deep learning."],
        }
    )

    assert profile.summary == "ML engineer focused on applied deep learning."


def test_skills_split_cleaned_and_deduped_case_insensitively() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "skills": ["Python, PyTorch, Machine Learning", "• Docker; Git", "python"],
        }
    )

    assert [skill.canonical_name for skill in profile.skills] == [
        "Python",
        "PyTorch",
        "Machine Learning",
        "Docker",
        "Git",
    ]
    assert all(
        skill.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED
        for skill in profile.skills
    )
    assert all(skill.proficiency is None for skill in profile.skills)


def test_missing_sections_yield_empty_draft_fields() -> None:
    profile = parse_candidate_profile({"header": ["Basanta Example"]})

    assert profile.email is None
    assert profile.professional_links == []
    assert profile.summary is None
    assert profile.skills == []


def test_projects_parsed_one_line_per_entry() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "projects": [
                "Image classifier - Built with PyTorch",
                "Object detection | CNN model",
                "Standalone project",
            ],
        }
    )

    assert [(p.name, p.description) for p in profile.projects] == [
        ("Image classifier", "Built with PyTorch"),
        ("Object detection", "CNN model"),
        ("Standalone project", ""),
    ]
    assert all(
        p.verification_status == VerificationStatus.EXTRACTED_UNREVIEWED
        for p in profile.projects
    )


def test_project_year_range_parsed() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "projects": ["Vision system (2023-2024)"],
        }
    )

    project = profile.projects[0]
    assert project.name == "Vision system"
    assert project.start_date == date(2023, 1, 1)
    assert project.end_date == date(2024, 12, 31)


def test_experience_parsing_separators_and_unknown_org() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "experience": [
                "ML Intern | Example Org (2024-2025)",
                "Data Analyst at Data Co",
                "Freelance",
            ],
        }
    )

    first, second, third = profile.experiences
    assert (first.role, first.organization) == ("ML Intern", "Example Org")
    assert first.start_date == date(2024, 1, 1)
    assert first.end_date == date(2025, 12, 31)
    assert (second.role, second.organization) == ("Data Analyst", "Data Co")
    assert (third.role, third.organization) == ("Freelance", "Unknown")


def test_education_parsing_degree_institution_and_unknown() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "education": ["B.Tech, Example University (2021-2025)", "High School"],
        }
    )

    first, second = profile.education
    assert (first.degree, first.institution) == ("B.Tech", "Example University")
    assert first.start_date == date(2021, 1, 1)
    assert first.end_date == date(2025, 12, 31)
    assert (second.degree, second.institution) == ("High School", "Unknown")


def test_missing_header_rejected() -> None:
    with pytest.raises(ProfileParseError):
        parse_candidate_profile({"skills": ["Python"]})


def test_email_as_first_header_line_rejected() -> None:
    with pytest.raises(ProfileParseError):
        parse_candidate_profile({"header": ["basanta@example.com"]})


def test_end_to_end_from_raw_text() -> None:
    sections = split_sections(
        "Basanta Example\n"
        "basanta@example.com\n"
        "\n"
        "Summary\n"
        "ML engineer.\n"
        "\n"
        "Skills\n"
        "Python, PyTorch\n"
    )

    profile = parse_candidate_profile(sections)

    assert profile.full_name == "Basanta Example"
    assert profile.email == "basanta@example.com"
    assert profile.summary == "ML engineer."
    assert [skill.canonical_name for skill in profile.skills] == ["Python", "PyTorch"]
