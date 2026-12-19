from app.domain.jobs import JobListing, Seniority
from app.domain.requirements import (
    RequirementType,
    extract_requirements,
)


def _listing() -> JobListing:
    return JobListing(
        source="fixture",
        company="Example Co",
        title="Junior Machine Learning Engineer",
        description=(
            "Requirements: Experience with Python, PyTorch or TensorFlow, "
            "and model deployment is required. "
            "Preferred: Docker, Kubernetes (k8s), and SQL."
        ),
        canonical_url="https://example.com/jobs/1",
    )


def _by_name(extracted) -> dict:
    return {req.name: req for req in extracted.requirements}


def test_extracts_required_and_preferred_skills() -> None:
    extracted = extract_requirements(_listing())
    by_name = _by_name(extracted)

    assert by_name["python"].requirement_type == RequirementType.REQUIRED
    assert by_name["docker"].requirement_type == RequirementType.PREFERRED
    assert by_name["kubernetes"].category == "devops"
    assert by_name["docker"].source_text


def test_or_alternatives_share_a_group() -> None:
    extracted = extract_requirements(_listing())
    by_name = _by_name(extracted)

    assert by_name["pytorch"].alternative_group is not None
    assert (
        by_name["pytorch"].alternative_group == by_name["tensorflow"].alternative_group
    )
    assert by_name["python"].alternative_group is None


def test_seniority_from_title() -> None:
    assert extract_requirements(_listing()).seniority == Seniority.JUNIOR


def test_seniority_from_description_and_listing_fallback() -> None:
    senior = _listing().model_copy(
        update={
            "title": "Machine Learning Engineer",
            "description": "We are looking for a senior machine learning engineer.",
        }
    )
    assert extract_requirements(senior).seniority == Seniority.SENIOR

    plain = _listing().model_copy(
        update={"title": "Machine Learning Engineer", "description": "Build models."}
    )
    assert extract_requirements(plain).seniority == Seniority.UNKNOWN


def test_experience_threshold_in_description_sets_seniority() -> None:
    job = _listing().model_copy(
        update={
            "title": "Machine Learning Engineer",
            "description": "You have 5+ years of production ML experience.",
        }
    )

    assert extract_requirements(job).seniority == Seniority.SENIOR


def test_entry_level_phrases_in_description() -> None:
    job = _listing().model_copy(
        update={
            "title": "Machine Learning Engineer",
            "description": "This is a new grad position for 2027.",
        }
    )

    assert extract_requirements(job).seniority == Seniority.ENTRY_LEVEL


def test_lead_words_in_description_do_not_upgrade_a_plain_title() -> None:
    # Regression from a live Airbnb listing: "Machine Learning Engineer,
    # Assistance Engineering" whose body says "lead the design" and mentions
    # "senior engineers" as teammates.
    job = _listing().model_copy(
        update={
            "title": "Machine Learning Engineer, Assistance Engineering",
            "description": (
                "You will lead the design of new systems and partner with "
                "senior engineers across the org."
            ),
        }
    )

    assert extract_requirements(job).seniority == Seniority.UNKNOWN


def test_title_markers_win_over_description() -> None:
    job = _listing().model_copy(
        update={
            "title": "Senior Machine Learning Engineer",
            "description": "This is an entry level role for new grads.",
        }
    )

    assert extract_requirements(job).seniority == Seniority.SENIOR


def test_lead_titles_are_detected() -> None:
    for title in ("Staff ML Engineer", "Principal Data Scientist", "Tech Lead, ML"):
        job = _listing().model_copy(update={"title": title})
        assert extract_requirements(job).seniority == Seniority.LEAD


def test_empty_description_records_uncertainty() -> None:
    job = _listing().model_copy(update={"description": ""})

    extracted = extract_requirements(job)

    assert extracted.requirements == []
    assert extracted.uncertainties


def test_unrecognized_description_records_uncertainty() -> None:
    job = _listing().model_copy(update={"description": "Join our friendly team."})

    extracted = extract_requirements(job)

    assert extracted.requirements == []
    assert any("no known skills" in note for note in extracted.uncertainties)
