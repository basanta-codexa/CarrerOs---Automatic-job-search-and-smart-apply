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
        update={"title": "Machine Learning Engineer", "description": "Senior role."}
    )
    assert extract_requirements(senior).seniority == Seniority.SENIOR

    plain = _listing().model_copy(
        update={"title": "Machine Learning Engineer", "description": "Build models."}
    )
    assert extract_requirements(plain).seniority == Seniority.UNKNOWN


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
