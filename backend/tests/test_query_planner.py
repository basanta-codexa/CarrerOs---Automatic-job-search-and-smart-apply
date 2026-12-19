import pytest

from app.config import Settings
from app.domain.candidate import (
    CandidateProfile,
    Project,
    Skill,
    VerificationStatus,
)
from app.integrations.llm.groq import GroqError
from app.services.query_planner import QueryPlanningError, plan_search_titles

CONFIRMED = VerificationStatus.CANDIDATE_CONFIRMED
REJECTED = VerificationStatus.REJECTED


def _settings() -> Settings:
    return Settings(_env_file=None)


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Demo Candidate",
        experience_level="fresher",
        summary="Entry-level AI engineer focused on NLP.",
        skills=[
            Skill(canonical_name="Python", verification_status=CONFIRMED),
            Skill(canonical_name="PyTorch", verification_status=CONFIRMED),
            Skill(canonical_name="Java", verification_status=REJECTED),
        ],
        projects=[
            Project(
                name="Resume Q&A assistant",
                description="Built a RAG assistant with Python and PyTorch.",
                technologies=["Python", "PyTorch"],
                verification_status=CONFIRMED,
            )
        ],
    )


class FakeGroq:
    model = "fake-groq-model"

    def __init__(self, response=None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, *, system: str, user: str):
        self.calls.append((system, user))
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response


def test_groq_plan_uses_profile_and_filters_bad_titles() -> None:
    groq = FakeGroq(
        {
            "titles": [
                "AI Engineer",
                "Machine Learning Engineer",
                "AI Engineer",
                "  Data   Scientist ",
                123,
                "This is a very long sentence that cannot be a title",
                "x" * 90,
                "ML Engineer.",
            ]
        }
    )

    plan = plan_search_titles(
        _profile(),
        settings=_settings(),
        requested_titles=["AI Engineer"],
        segments=["startup", "mnc"],
        client=groq,
    )

    assert plan.source == "groq"
    assert plan.model == "fake-groq-model"
    assert plan.titles[0] == "AI Engineer"
    assert plan.titles == (
        "AI Engineer",
        "Machine Learning Engineer",
        "Data Scientist",
    )
    assert plan.note is None
    system, user = groq.calls[0]
    assert "JSON object" in system
    assert "Python" in user
    assert "PyTorch" in user
    assert "Java" not in user
    assert "startup" in user
    assert "mnc" in user


def test_groq_plan_keeps_requested_hint_when_model_omits_it() -> None:
    groq = FakeGroq({"titles": ["Machine Learning Engineer"]})

    plan = plan_search_titles(
        _profile(),
        settings=_settings(),
        requested_titles=["AI Engineer"],
        client=groq,
    )

    assert plan.titles == ("AI Engineer", "Machine Learning Engineer")


def test_groq_plan_respects_max_titles() -> None:
    groq = FakeGroq({"titles": [f"Role {i}" for i in range(30)]})

    plan = plan_search_titles(
        _profile(), settings=_settings(), client=groq, max_titles=5
    )

    assert len(plan.titles) == 5


def test_no_key_falls_back_to_deterministic_expansion() -> None:
    plan = plan_search_titles(
        _profile(), settings=_settings(), requested_titles=["AI Engineer"]
    )

    assert plan.source == "fallback"
    assert plan.titles[0] == "AI Engineer"
    assert "machine learning engineer" in plan.titles
    assert plan.note is not None
    assert "GROQ_API_KEY" in plan.note


def test_no_key_and_no_titles_returns_empty_plan() -> None:
    plan = plan_search_titles(_profile(), settings=_settings())

    assert plan.source == "fallback"
    assert plan.titles == ()
    assert plan.note is not None


def test_groq_failure_with_hints_falls_back() -> None:
    groq = FakeGroq(error=GroqError("HTTP 429"))

    plan = plan_search_titles(
        _profile(),
        settings=_settings(),
        requested_titles=["Data Scientist"],
        client=groq,
    )

    assert plan.source == "fallback"
    lowered = [title.lower() for title in plan.titles]
    assert "data scientist" in lowered
    assert "junior data scientist" in lowered
    assert plan.note is not None
    assert "Groq query planning failed" in plan.note


def test_groq_failure_without_hints_raises() -> None:
    groq = FakeGroq(error=GroqError("HTTP 429"))

    with pytest.raises(QueryPlanningError):
        plan_search_titles(_profile(), settings=_settings(), client=groq)


def test_unusable_groq_payload_without_hints_raises() -> None:
    groq = FakeGroq({"titles": []})

    with pytest.raises(QueryPlanningError):
        plan_search_titles(_profile(), settings=_settings(), client=groq)


def test_unusable_groq_payload_with_hints_falls_back() -> None:
    groq = FakeGroq({"not_titles": "oops"})

    plan = plan_search_titles(
        _profile(),
        settings=_settings(),
        requested_titles=["ML Engineer"],
        client=groq,
    )

    assert plan.source == "fallback"
    assert "machine learning engineer" in plan.titles


def test_missing_profile_with_hints_falls_back_without_calling_ai() -> None:
    groq = FakeGroq({"titles": ["AI Engineer"]})

    plan = plan_search_titles(
        None,
        settings=_settings(),
        requested_titles=["AI Engineer"],
        client=groq,
    )

    assert plan.source == "fallback"
    assert groq.calls == []
    assert plan.note is not None


def test_missing_profile_without_hints_raises() -> None:
    with pytest.raises(QueryPlanningError):
        plan_search_titles(None, settings=_settings(), client=FakeGroq({}))
