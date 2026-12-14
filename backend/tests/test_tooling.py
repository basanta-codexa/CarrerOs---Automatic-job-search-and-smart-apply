import tomllib
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _pyproject() -> dict:
    return tomllib.loads((BACKEND_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_ruff_is_configured() -> None:
    ruff = _pyproject()["tool"]["ruff"]

    assert ruff["line-length"] == 88
    assert ruff["target-version"] == "py312"
    assert {"E", "F", "I"} <= set(ruff["lint"]["select"])


def test_ruff_is_a_dev_dependency() -> None:
    dev = _pyproject()["project"]["optional-dependencies"]["dev"]

    assert "ruff" in dev
