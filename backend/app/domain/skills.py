"""Curated skill taxonomy for the ML/data domain.

Equivalence is exact: a candidate skill matches a requirement only when
both normalize to the same canonical name. Related-but-different skills
(e.g. scikit-learn vs PyTorch) never count as substitutes.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SkillTaxonomyEntry:
    canonical: str
    aliases: tuple[str, ...]
    category: str


_ENTRIES: tuple[SkillTaxonomyEntry, ...] = (
    SkillTaxonomyEntry("python", ("python programming",), "programming_language"),
    SkillTaxonomyEntry("pytorch", ("torch",), "framework"),
    SkillTaxonomyEntry("tensorflow", ("tf", "tensor flow"), "framework"),
    SkillTaxonomyEntry("scikit-learn", ("sklearn", "scikit learn"), "ml_library"),
    SkillTaxonomyEntry("numpy", (), "data_library"),
    SkillTaxonomyEntry("pandas", (), "data_library"),
    SkillTaxonomyEntry("sql", ("mysql", "postgresql", "postgres"), "database"),
    SkillTaxonomyEntry("machine learning", ("ml", "machine-learning"), "concept"),
    SkillTaxonomyEntry("deep learning", ("dl", "deep-learning"), "concept"),
    SkillTaxonomyEntry(
        "natural language processing",
        ("nlp", "natural-language-processing"),
        "concept",
    ),
    SkillTaxonomyEntry("computer vision", ("cv", "computer-vision"), "concept"),
    SkillTaxonomyEntry(
        "large language models", ("llm", "llms", "large language model"), "concept"
    ),
    SkillTaxonomyEntry(
        "generative ai", ("genai", "gen-ai", "generative-ai"), "concept"
    ),
    SkillTaxonomyEntry(
        "retrieval augmented generation",
        ("rag", "retrieval-augmented generation"),
        "concept",
    ),
    SkillTaxonomyEntry(
        "transformers", ("transformer models", "transformer architecture"), "concept"
    ),
    SkillTaxonomyEntry("docker", (), "devops"),
    SkillTaxonomyEntry("kubernetes", ("k8s", "k8"), "devops"),
    SkillTaxonomyEntry("aws", ("amazon web services",), "cloud"),
    SkillTaxonomyEntry("gcp", ("google cloud platform", "google cloud"), "cloud"),
    SkillTaxonomyEntry("azure", ("microsoft azure",), "cloud"),
    SkillTaxonomyEntry("git", ("github", "gitlab"), "tool"),
    SkillTaxonomyEntry("linux", (), "tool"),
    SkillTaxonomyEntry("fastapi", (), "framework"),
    SkillTaxonomyEntry("flask", (), "framework"),
    SkillTaxonomyEntry("django", (), "framework"),
    SkillTaxonomyEntry("spark", ("apache spark", "pyspark"), "data_engineering"),
    SkillTaxonomyEntry("kafka", ("apache kafka",), "data_engineering"),
    SkillTaxonomyEntry("mongodb", ("mongo", "mongo db"), "database"),
    SkillTaxonomyEntry("statistics", ("statistical analysis",), "concept"),
    SkillTaxonomyEntry("data analysis", ("data analytics",), "concept"),
    SkillTaxonomyEntry("data visualization", ("dataviz",), "concept"),
    SkillTaxonomyEntry(
        "model deployment", ("deploying ml models", "ml deployment"), "mlops"
    ),
    SkillTaxonomyEntry("mlops", ("ml ops",), "mlops"),
    SkillTaxonomyEntry("fine-tuning", ("fine tuning", "finetuning"), "concept"),
    SkillTaxonomyEntry(
        "cnn",
        ("convolutional neural network", "convolutional neural networks"),
        "concept",
    ),
    SkillTaxonomyEntry(
        "rnn", ("recurrent neural network", "recurrent neural networks"), "concept"
    ),
)

_ALIAS_TO_ENTRY: dict[str, SkillTaxonomyEntry] = {}
for _entry in _ENTRIES:
    _ALIAS_TO_ENTRY[_entry.canonical.lower()] = _entry
    for _alias in _entry.aliases:
        _ALIAS_TO_ENTRY[_alias.lower()] = _entry

SKILL_TAXONOMY: tuple[SkillTaxonomyEntry, ...] = _ENTRIES


def _clean_skill_name(name: str) -> str:
    cleaned = " ".join(name.strip().lower().split())
    return cleaned.strip(" .,;:•-*")


def canonical_skill(name: str) -> str:
    cleaned = _clean_skill_name(name)
    entry = _ALIAS_TO_ENTRY.get(cleaned)
    return entry.canonical if entry else cleaned


def skill_category(canonical: str) -> str | None:
    entry = _ALIAS_TO_ENTRY.get(_clean_skill_name(canonical))
    return entry.category if entry else None
