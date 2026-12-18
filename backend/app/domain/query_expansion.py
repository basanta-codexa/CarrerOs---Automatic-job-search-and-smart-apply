"""Curated, inspectable title expansion for job discovery.

Keys are normalized base titles (lowercase, whitespace collapsed); values
are additional title substrings to search for. Tune this list from real
discovery results instead of generating queries with a model.
"""

TITLE_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "ai engineer": (
        "machine learning engineer",
        "ml engineer",
        "applied ai engineer",
        "ai/ml engineer",
        "artificial intelligence engineer",
    ),
    "ai/ml engineer": (
        "machine learning engineer",
        "ml engineer",
        "ai engineer",
        "applied ai engineer",
        "artificial intelligence engineer",
    ),
    "machine learning engineer": (
        "ml engineer",
        "ai engineer",
        "applied machine learning engineer",
        "junior machine learning engineer",
    ),
    "data scientist": (
        "junior data scientist",
        "associate data scientist",
        "data science",
    ),
    "deep learning engineer": (
        "machine learning engineer",
        "computer vision engineer",
        "nlp engineer",
    ),
    "ml engineer": (
        "machine learning engineer",
        "ai engineer",
        "applied ml engineer",
    ),
}


def normalize_title_query(title: str) -> str:
    return " ".join(title.lower().split()).strip(" -–—,;:|")


def expand_titles(titles: list[str]) -> list[str]:
    """Return titles plus curated variants, deduped case-insensitively."""
    expanded: list[str] = []
    seen: set[str] = set()
    for title in titles:
        candidates = [title, *TITLE_EXPANSIONS.get(normalize_title_query(title), ())]
        for candidate in candidates:
            key = normalize_title_query(candidate)
            if key and key not in seen:
                seen.add(key)
                expanded.append(candidate.strip())
    return expanded
