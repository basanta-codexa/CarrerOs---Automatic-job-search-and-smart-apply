from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.domain.jobs import SearchQuery
from app.integrations.job_sources.base import JobSource
from app.integrations.job_sources.factory import build_source_from_config


@dataclass(frozen=True)
class SourceVerificationResult:
    ok: bool
    source_name: str
    fetched_count: int | None = None
    sample_title: str | None = None
    error: str | None = None


SourceBuilder = Callable[..., JobSource | None]


def verify_source(
    *,
    name: str,
    source_type: str,
    configuration: Mapping[str, Any],
    builder: SourceBuilder = build_source_from_config,
) -> SourceVerificationResult:
    """Probe a source once: build it and fetch a single broad listing.

    Tokens and URLs are never guessed; the caller supplies the exact config
    (for example extracted from a careers page URL) and this only reports
    whether it actually responds.
    """
    try:
        source = builder(
            source_type=source_type, configuration=configuration, name=name
        )
    except Exception as exc:
        return SourceVerificationResult(ok=False, source_name=name, error=str(exc))
    if source is None:
        return SourceVerificationResult(
            ok=False,
            source_name=name,
            error=f"unsupported source configuration for type {source_type!r}",
        )
    try:
        listings = source.search(SearchQuery(titles=[""], limit=1))
    except Exception as exc:
        return SourceVerificationResult(ok=False, source_name=name, error=str(exc))
    return SourceVerificationResult(
        ok=True,
        source_name=source.info.name,
        fetched_count=len(listings),
        sample_title=listings[0].title if listings else None,
    )
