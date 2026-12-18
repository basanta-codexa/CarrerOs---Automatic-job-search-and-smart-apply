from app.database.models import JobSourceRecord
from app.integrations.job_sources.ashby import AshbyJobSource
from app.integrations.job_sources.base import JobSource
from app.integrations.job_sources.generic_web import GenericWebJobSource
from app.integrations.job_sources.greenhouse import GreenhouseJobSource
from app.integrations.job_sources.http_fetching import PoliteFetcher
from app.integrations.job_sources.lever import LeverJobSource


def build_source(record: JobSourceRecord) -> JobSource | None:
    """Build a live adapter from a registry row; None for unknown types."""
    if not record.enabled:
        return None
    config = record.configuration or {}
    if record.source_type == "greenhouse" and config.get("board_token"):
        return GreenhouseJobSource(str(config["board_token"]))
    if record.source_type == "lever" and config.get("site"):
        return LeverJobSource(str(config["site"]))
    if record.source_type == "ashby" and config.get("board_name"):
        return AshbyJobSource(str(config["board_name"]))
    if (
        record.source_type == "generic_web"
        and config.get("company")
        and config.get("careers_url")
    ):
        return GenericWebJobSource(
            company=str(config["company"]),
            careers_url=str(config["careers_url"]),
            fetcher=PoliteFetcher(),
            name=record.name,
        )
    return None
