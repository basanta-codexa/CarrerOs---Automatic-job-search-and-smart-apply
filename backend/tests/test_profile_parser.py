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


def test_projects_section_ignored_this_step() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Basanta Example"],
            "projects": ["Image classifier built with PyTorch."],
        }
    )

    assert profile.projects == []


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
