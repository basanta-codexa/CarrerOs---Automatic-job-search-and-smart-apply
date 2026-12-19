import re
from datetime import UTC, datetime
from html import unescape
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.domain.jobs import (
    EmploymentType,
    JobListing,
    JobLocation,
    SearchQuery,
    WorkMode,
)
from app.integrations.job_sources.base import (
    JobSource,
    JobSourceFetchError,
    JobSourceParseError,
    SourceInfo,
)
from app.integrations.job_sources.filtering import filter_listings

_API_BASE = "https://api.ashbyhq.com/posting-api/job-board"

_EMPLOYMENT_TYPE_MAP = {
    "fulltime": EmploymentType.FULL_TIME,
    "parttime": EmploymentType.PART_TIME,
    "contract": EmploymentType.CONTRACT,
    "temporary": EmploymentType.TEMPORARY,
    "internship": EmploymentType.INTERNSHIP,
}


class AshbyJobSource(JobSource):
    """Reads a company's public Ashby job board.

    Ashby does not include the employer display name in the posting feed, so
    the board name is used as the company until confirmed.
    """

    def __init__(
        self,
        board_name: str,
        *,
        company_name: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        name = board_name.strip()
        if not name:
            raise ValueError("board_name is required")
        self._board_name = name
        self._company = (company_name or "").strip() or name
        self._client = client or httpx.Client(timeout=timeout)
        self.info = SourceInfo(
            name=f"ashby:{name}",
            rate_limit_per_minute=60,
            supports_pagination=False,
            terms_note="Ashby public posting API",
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        try:
            response = self._client.get(f"{_API_BASE}/{self._board_name}")
        except httpx.HTTPError as exc:
            raise JobSourceFetchError(f"ashby request failed: {exc}") from exc
        if response.status_code >= 400:
            raise JobSourceFetchError(f"ashby returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise JobSourceParseError("ashby response was not JSON") from exc
        return filter_listings(
            parse_ashby_jobs(payload, self._board_name, company_name=self._company),
            query,
        )


def parse_ashby_jobs(
    payload: Any, board_name: str, *, company_name: str | None = None
) -> list[JobListing]:
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise JobSourceParseError("ashby payload is missing a 'jobs' list")

    listings: list[JobListing] = []
    for raw in payload["jobs"]:
        if not isinstance(raw, dict) or raw.get("isListed") is False:
            continue
        title = _clean_text(raw.get("title"))
        url = _first_string(raw, ("applyUrl", "jobUrl", "url", "link"))
        if not title or not url:
            continue

        location_name = _location_name(raw.get("location"))
        remote = "remote" in f"{title} {location_name}".lower()

        listings.append(
            JobListing(
                source=f"ashby:{board_name}",
                external_id=raw.get("id"),
                company=company_name or board_name,
                title=title,
                description=_description(raw),
                canonical_url=url,
                location=JobLocation(
                    city=location_name or None,
                    work_mode=WorkMode.REMOTE if remote else WorkMode.UNKNOWN,
                ),
                employment_type=_employment_type(raw.get("employmentType")),
                published_at=_parse_datetime(raw.get("publishedAt")),
            )
        )
    return listings


def _description(raw: dict[str, Any]) -> str:
    plain = _clean_text(raw.get("descriptionPlain"))
    if plain:
        return plain
    return _html_to_text(raw.get("descriptionHtml"))


def _location_name(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return _clean_text(value.get("name")) or _clean_text(value.get("location"))
    return ""


def _employment_type(value: Any) -> EmploymentType:
    if not isinstance(value, str):
        return EmploymentType.UNKNOWN
    key = "".join(ch for ch in value.lower() if ch.isalnum())
    return _EMPLOYMENT_TYPE_MAP.get(key, EmploymentType.UNKNOWN)


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _first_string(raw: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _html_to_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    soup = BeautifulSoup(unescape(value), "html.parser")
    text = " ".join(soup.get_text(" ").split())
    return re.sub(r"\s+([.,;:!?%])", r"\1", text)


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""
