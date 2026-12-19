from collections.abc import Mapping
from typing import Any

from app.database.models import JobSourceRecord
from app.integrations.job_sources.ashby import AshbyJobSource
from app.integrations.job_sources.base import JobSource
from app.integrations.job_sources.generic_web import GenericWebJobSource
from app.integrations.job_sources.greenhouse import GreenhouseJobSource
from app.integrations.job_sources.http_fetching import PoliteFetcher
from app.integrations.job_sources.lever import LeverJobSource
from app.integrations.job_sources.smartrecruiters import SmartRecruitersJobSource


def build_source(record: JobSourceRecord) -> JobSource | None:
    """Build a live adapter from a registry row; None for unknown types."""
    if not record.enabled:
        return None
    return build_source_from_config(
        source_type=record.source_type,
        configuration=record.configuration or {},
        name=record.name,
    )


def build_source_from_config(
    *,
    source_type: str,
    configuration: Mapping[str, Any],
    name: str | None = None,
) -> JobSource | None:
    """Build an adapter from plain config; None if the type/config is unknown."""
    config = configuration or {}
    company_name = config.get("company_name")
    display = str(company_name) if company_name else None
    if source_type == "greenhouse" and config.get("board_token"):
        return GreenhouseJobSource(str(config["board_token"]), company_name=display)
    if source_type == "lever" and config.get("site"):
        return LeverJobSource(str(config["site"]), company_name=display)
    if source_type == "ashby" and config.get("board_name"):
        return AshbyJobSource(str(config["board_name"]), company_name=display)
    if source_type == "smartrecruiters" and config.get("company"):
        return SmartRecruitersJobSource(str(config["company"]), company_name=display)
    if (
        source_type == "generic_web"
        and config.get("company")
        and config.get("careers_url")
    ):
        return GenericWebJobSource(
            company=str(config["company"]),
            careers_url=str(config["careers_url"]),
            fetcher=PoliteFetcher(),
            name=name,
        )
    return None
