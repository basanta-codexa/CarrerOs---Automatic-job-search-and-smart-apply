"""Register catalog sources, verifying each board before trusting it."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.orm import Session

from app.database.repositories.job_sources import JobSourceRepository
from app.integrations.job_sources.catalog import CatalogSource
from app.integrations.job_sources.factory import build_source_from_config
from app.services.source_verification import SourceBuilder, verify_source


class SeedStatus(StrEnum):
    REGISTERED = "registered"
    EXISTS = "exists"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class SeedOutcome:
    name: str
    source_type: str
    status: SeedStatus
    sample_title: str | None = None
    error: str | None = None


def seed_catalog(
    session: Session,
    entries: Sequence[CatalogSource],
    *,
    verify: bool = True,
    builder: SourceBuilder = build_source_from_config,
) -> list[SeedOutcome]:
    repository = JobSourceRepository(session)
    outcomes: list[SeedOutcome] = []
    for entry in entries:
        if repository.get_by_name(entry.name) is not None:
            outcomes.append(
                SeedOutcome(
                    name=entry.name,
                    source_type=entry.source_type,
                    status=SeedStatus.EXISTS,
                )
            )
            continue

        sample_title: str | None = None
        if verify:
            result = verify_source(
                name=entry.name,
                source_type=entry.source_type,
                configuration=entry.configuration(),
                builder=builder,
            )
            if not result.ok:
                outcomes.append(
                    SeedOutcome(
                        name=entry.name,
                        source_type=entry.source_type,
                        status=SeedStatus.UNVERIFIED,
                        error=result.error,
                    )
                )
                continue
            sample_title = result.sample_title

        repository.add(
            name=entry.name,
            source_type=entry.source_type,
            configuration=entry.configuration(),
            terms_note=entry.terms_note,
        )
        outcomes.append(
            SeedOutcome(
                name=entry.name,
                source_type=entry.source_type,
                status=SeedStatus.REGISTERED,
                sample_title=sample_title,
            )
        )
    return outcomes
