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


def test_header_extracts_phone_location_and_level() -> None:
    profile = parse_candidate_profile(
        {
            "header": [
                "Jane Doe",
                "jane@example.com | +1 (415) 555-0134 | San Francisco, CA, USA"
                " | LinkedIn | GitHub",
            ],
            "summary": ["Entry-level ML engineer and recent graduate."],
        }
    )

    assert profile.full_name == "Jane Doe"
    assert profile.phone == "+1 (415) 555-0134"
    assert profile.location == "San Francisco, CA, USA"
    assert profile.experience_level == "entry-level"


def test_header_name_found_when_first_line_mixes_contacts() -> None:
    profile = parse_candidate_profile(
        {"header": ["jane@example.com | Jane Doe | https://github.com/jane"]}
    )

    assert profile.full_name == "Jane Doe"


def test_skills_with_categories_and_parentheses() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Jane Doe"],
            "skills": [
                "Languages: Python, SQL, C",
                "AI & ML: PyTorch, Hugging Face (Transformers, PEFT, Datasets),"
                " Vector DBs (Qdrant,",
                "Pinecone)",
                "Tools: Docker; Git",
            ],
        }
    )

    skills = [(skill.category, skill.canonical_name) for skill in profile.skills]
    assert ("Languages", "Python") in skills
    assert ("AI & ML", "Hugging Face (Transformers, PEFT, Datasets)") in skills
    assert ("AI & ML", "Vector DBs (Qdrant, Pinecone)") in skills
    assert ("Tools", "Docker") in skills
    assert ("Tools", "Git") in skills


def test_skills_without_category_keep_prefix_as_skill() -> None:
    profile = parse_candidate_profile(
        {"header": ["Jane Doe"], "skills": ["Node.js: Express, Koa"]}
    )

    assert [skill.canonical_name for skill in profile.skills] == [
        "Node.js",
        "Express",
        "Koa",
    ]
    assert all(skill.category is None for skill in profile.skills)


def test_skills_drop_dangling_fragments() -> None:
    profile = parse_candidate_profile(
        {"header": ["Jane Doe"], "skills": ["Python, Datasets)"]}
    )

    assert [skill.canonical_name for skill in profile.skills] == ["Python"]


def test_experience_month_year_range() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Jane Doe"],
            "experience": ["Acme Labs", "Aug 2025 – Nov 2025", "ML Intern", "Remote"],
        }
    )

    entry = profile.experiences[0]
    assert entry.role == "ML Intern"
    assert entry.organization == "Acme Labs"
    assert entry.employment_type == "internship"
    assert entry.start_date == date(2025, 8, 1)
    assert entry.end_date == date(2025, 11, 30)


def test_experience_block_groups_bullets_and_wrapped_lines() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Jane Doe"],
            "experience": [
                "Acme Solutions Pvt Ltd",
                "Jan 2024 – Mar 2024",
                "Data Analyst",
                "• Built dashboards with SQL and Python.",
                "• Automated weekly reports, cutting manual effort by",
                "80% across three teams.",
                "Beta Corp",
                "Jun 2023 – Dec 2023",
                "Software Engineer Intern",
            ],
        }
    )

    first, second = profile.experiences
    assert (first.role, first.organization) == (
        "Data Analyst",
        "Acme Solutions Pvt Ltd",
    )
    assert first.description == (
        "Built dashboards with SQL and Python.\n"
        "Automated weekly reports, cutting manual effort by 80% across three teams."
    )
    assert (second.role, second.organization) == (
        "Software Engineer Intern",
        "Beta Corp",
    )


def test_education_multiline_blocks_grouped() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Jane Doe"],
            "education": [
                "Example Institute of Technology",
                "2022 – 2026",
                "Bachelor of Technology in Computer Science",
                "CGPA: 8.7 / 10.0",
                "Mumbai, India",
                "City College",
                "2020 – 2022",
                "Higher Secondary (12th)",
            ],
        }
    )

    first, second = profile.education
    assert first.institution == "Example Institute of Technology"
    assert first.degree == "Bachelor of Technology in Computer Science"
    assert first.field_of_study == "Computer Science"
    assert first.grade == "CGPA: 8.7 / 10.0"
    assert first.start_date == date(2022, 1, 1)
    assert first.end_date == date(2026, 12, 31)
    assert second.institution == "City College"
    assert second.degree == "Higher Secondary (12th)"


def test_projects_multiline_blocks_grouped() -> None:
    profile = parse_candidate_profile(
        {
            "header": ["Jane Doe"],
            "projects": [
                "Deep Research Agent & Evaluation Harness",
                "github.com/jane/deep-research-agent",
                "Python, FastAPI, Pydantic, Pytest",
                "Open Source",
                "• Built a multi-stage research pipeline with span verification.",
                "• Added a 30-question benchmark with SHA-256 run manifests.",
                "SWARNA Programming Language & Bytecode VM",
                "github.com/jane/swarna",
                "Python, Compiler Design, Bytecode VM",
                "• Implemented a lexer, parser, and typed HIR.",
            ],
        }
    )

    first, second = profile.projects
    assert first.name == "Deep Research Agent & Evaluation Harness"
    assert str(first.repository_url) == "https://github.com/jane/deep-research-agent"
    assert first.technologies == ["Python", "FastAPI", "Pydantic", "Pytest"]
    assert first.description == (
        "Built a multi-stage research pipeline with span verification.\n"
        "Added a 30-question benchmark with SHA-256 run manifests."
    )
    assert second.name == "SWARNA Programming Language & Bytecode VM"
    assert second.technologies == ["Python", "Compiler Design", "Bytecode VM"]


MESSY_RESUME = """\
JANE DOE
jane@example.com | +1 (415) 555-0134 | Austin, TX, USA | LinkedIn | GitHub

WORK EXPERIENCE
Acme Solutions Pvt Ltd
Jan 2024 – Mar 2024
Data Analyst
Remote
• Built dashboards with SQL and Python.
• Automated weekly reports.

PROJECTS
RAG Assistant
github.com/jane/rag-assistant
Python, FastAPI, Qdrant
Open Source
• Built a retrieval augmented assistant with hybrid search.

TECHNICAL SKILLS
Languages: Python, SQL
AI: PyTorch, Hugging Face (Transformers, PEFT,
Datasets)

EDUCATION
Example University
2020 – 2024
Bachelor of Science in Computer Science
Austin, TX, USA

CERTIFICATIONS
• Cloud Fundamentals - Example Cloud Provider
"""


def test_end_to_end_messy_resume_text() -> None:
    profile = parse_candidate_profile(split_sections(MESSY_RESUME))

    assert profile.full_name == "JANE DOE"
    assert profile.email == "jane@example.com"
    assert profile.phone == "+1 (415) 555-0134"
    assert profile.location == "Austin, TX, USA"
    assert len(profile.experiences) == 1
    assert profile.experiences[0].description == (
        "Built dashboards with SQL and Python.\nAutomated weekly reports."
    )
    assert len(profile.projects) == 1
    assert profile.projects[0].name == "RAG Assistant"
    assert len(profile.education) == 1
    assert profile.education[0].institution == "Example University"
    assert [skill.canonical_name for skill in profile.skills][:4] == [
        "Python",
        "SQL",
        "PyTorch",
        "Hugging Face (Transformers, PEFT, Datasets)",
    ]
