from datetime import UTC, datetime
from typing import Any

import httpx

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

_API_BASE = "https://api.lever.co/v0/postings"

_COMMITMENT_TO_EMPLOYMENT = {
    "full-time": EmploymentType.FULL_TIME,
    "full time": EmploymentType.FULL_TIME,
    "part-time": EmploymentType.PART_TIME,
    "part time": EmploymentType.PART_TIME,
    "contract": EmploymentType.CONTRACT,
    "internship": EmploymentType.INTERNSHIP,
    "temporary": EmploymentType.TEMPORARY,
}


class LeverJobSource(JobSource):
    """Reads a company's public Lever postings feed.

    Lever does not include the employer name in the feed, so the site name is
    used as the company until confirmed.
    """

    def __init__(
        self,
        site: str,
        *,
        company_name: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        site_name = site.strip()
        if not site_name:
            raise ValueError("site is required")
        self._site = site_name
        self._company = (company_name or "").strip() or site_name
        self._client = client or httpx.Client(timeout=timeout)
        self.info = SourceInfo(
            name=f"lever:{site_name}",
            rate_limit_per_minute=60,
            supports_pagination=False,
            terms_note="Lever public postings API",
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        try:
            response = self._client.get(
                f"{_API_BASE}/{self._site}", params={"mode": "json"}
            )
        except httpx.HTTPError as exc:
            raise JobSourceFetchError(f"lever request failed: {exc}") from exc
        if response.status_code >= 400:
            raise JobSourceFetchError(f"lever returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise JobSourceParseError("lever response was not JSON") from exc
        return filter_listings(
            parse_lever_postings(payload, self._site, company_name=self._company),
            query,
        )


def parse_lever_postings(
    payload: Any, site: str, *, company_name: str | None = None
) -> list[JobListing]:
    if not isinstance(payload, list):
        raise JobSourceParseError("lever payload was not a list of postings")

    listings: list[JobListing] = []
    for raw in payload:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("text"))
        hosted_url = raw.get("hostedUrl")
        if not title or not isinstance(hosted_url, str):
            continue

        categories = raw.get("categories")
        categories = categories if isinstance(categories, dict) else {}
        location_name = _clean_text(categories.get("location"))
        remote = "remote" in f"{title} {location_name}".lower()

        listings.append(
            JobListing(
                source=f"lever:{site}",
                external_id=raw.get("id"),
                company=company_name or site,
                title=title,
                description=_description(raw),
                canonical_url=hosted_url,
                location=JobLocation(
                    city=location_name or None,
                    work_mode=WorkMode.REMOTE if remote else WorkMode.UNKNOWN,
                ),
                employment_type=_employment_type(categories.get("commitment")),
                published_at=_parse_epoch_millis(raw.get("createdAt")),
            )
        )
    return listings


def _description(raw: dict[str, Any]) -> str:
    parts = [
        _clean_text(raw.get("descriptionPlain")),
        _clean_text(raw.get("additionalPlain")),
    ]
    return " ".join(part for part in parts if part)


def _employment_type(commitment: Any) -> EmploymentType:
    if not isinstance(commitment, str):
        return EmploymentType.UNKNOWN
    return _COMMITMENT_TO_EMPLOYMENT.get(
        " ".join(commitment.lower().split()), EmploymentType.UNKNOWN
    )


def _parse_epoch_millis(value: Any) -> datetime | None:
    if not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""
