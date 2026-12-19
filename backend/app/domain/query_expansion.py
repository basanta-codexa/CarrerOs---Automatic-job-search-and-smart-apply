"""Curated, inspectable title expansion for job discovery.

Keys are normalized base titles (lowercase, whitespace collapsed); values
are additional title substrings to search for. Tune this list from real
discovery results instead of generating queries with a model.
"""

# Startup and AI-lab boards use a different vocabulary from big-company
# boards: "Member of Technical Staff", "Forward Deployed Engineer", and
# similar titles that rarely contain "AI Engineer" verbatim.
_STARTUP_AI_TITLES: tuple[str, ...] = (
    "member of technical staff",
    "forward deployed engineer",
    "research engineer",
    "applied ai",
    "ai platform engineer",
    "software engineer - ai",
    "software engineer, ai",
    "ai software engineer",
    "ai tooling",
    "ml research",
    "founding engineer",
    "applied machine learning",
    "ai infrastructure",
)

TITLE_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "ai engineer": (
        "machine learning engineer",
        "ml engineer",
        "applied ai engineer",
        "ai/ml engineer",
        "artificial intelligence engineer",
        *_STARTUP_AI_TITLES,
    ),
    "ai/ml engineer": (
        "machine learning engineer",
        "ml engineer",
        "ai engineer",
        "applied ai engineer",
        "artificial intelligence engineer",
        *_STARTUP_AI_TITLES,
    ),
    "machine learning engineer": (
        "ml engineer",
        "ai engineer",
        "applied machine learning engineer",
        "junior machine learning engineer",
        *_STARTUP_AI_TITLES,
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
        *_STARTUP_AI_TITLES,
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
