from app.domain.query_expansion import expand_titles, normalize_title_query


def test_expand_known_role_includes_variants() -> None:
    expanded = expand_titles(["AI/ML Engineer"])

    assert expanded[0] == "AI/ML Engineer"
    assert "machine learning engineer" in expanded
    assert "ai engineer" in expanded
    assert "applied ai engineer" in expanded


def test_expand_is_case_and_whitespace_insensitive() -> None:
    expanded = expand_titles(["  Machine Learning   Engineer "])

    assert "ml engineer" in expanded
    assert "junior machine learning engineer" in expanded


def test_expand_unknown_title_passes_through() -> None:
    assert expand_titles(["Backend Engineer"]) == ["Backend Engineer"]


def test_expand_dedupes_overlapping_inputs() -> None:
    expanded = expand_titles(["AI Engineer", "ML Engineer", "ai engineer"])

    lowered = [title.lower() for title in expanded]
    assert len(lowered) == len(set(lowered))


def test_expand_includes_startup_and_ai_lab_titles() -> None:
    expanded = expand_titles(["AI Engineer"])
    lowered = [title.lower() for title in expanded]

    for title in (
        "member of technical staff",
        "forward deployed engineer",
        "research engineer",
        "applied ai",
        "ai platform engineer",
        "software engineer - ai",
        "ai tooling",
        "founding engineer",
        "ai infrastructure",
    ):
        assert title in lowered


def test_startup_title_expansion_applies_to_machine_learning_queries() -> None:
    for query in ("ML Engineer", "Machine Learning Engineer", "AI/ML Engineer"):
        lowered = [title.lower() for title in expand_titles([query])]
        assert "member of technical staff" in lowered
        assert "forward deployed engineer" in lowered
        assert "research engineer" in lowered


def test_normalize_title_query() -> None:
    assert normalize_title_query("  Data   Scientist —") == "data scientist"
    assert normalize_title_query("") == ""
