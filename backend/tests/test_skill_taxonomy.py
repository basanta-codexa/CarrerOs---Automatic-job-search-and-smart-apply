from app.domain.skills import canonical_skill, skill_category


def test_aliases_map_to_canonical() -> None:
    assert canonical_skill("PyTorch") == "pytorch"
    assert canonical_skill("torch") == "pytorch"
    assert canonical_skill("sklearn") == "scikit-learn"
    assert canonical_skill("Scikit Learn") == "scikit-learn"
    assert canonical_skill("NLP") == "natural language processing"
    assert canonical_skill("k8s") == "kubernetes"
    assert canonical_skill("LLM") == "large language models"


def test_cleaning_strips_bullets_and_punctuation() -> None:
    assert canonical_skill("  • Python. ") == "python"


def test_unknown_skill_passes_through_cleaned() -> None:
    assert canonical_skill("  Some   Obscure Tool ") == "some obscure tool"


def test_related_skills_are_not_equivalent() -> None:
    assert canonical_skill("scikit-learn") != canonical_skill("pytorch")
    assert canonical_skill("machine learning") != canonical_skill("deep learning")


def test_categories() -> None:
    assert skill_category("pytorch") == "framework"
    assert skill_category("torch") == "framework"
    assert skill_category("kubernetes") == "devops"
    assert skill_category("some obscure tool") is None
