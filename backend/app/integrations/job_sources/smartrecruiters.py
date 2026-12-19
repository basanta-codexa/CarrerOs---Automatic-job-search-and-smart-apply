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

_API_BASE = "https://api.smartrecruiters.com/v1/companies"
_PAGE_SIZE = 100
_MAX_POSTINGS = 2000
_DESCRIPTION_SECTIONS = (
    "jobDescription",
    "qualifications",
    "additionalInformation",
)
_EMPLOYMENT_TYPE_MAP = {
    "fulltime": EmploymentType.FULL_TIME,
    "parttime": EmploymentType.PART_TIME,
    "contract": EmploymentType.CONTRACT,
    "contractor": EmploymentType.CONTRACT,
    "internship": EmploymentType.INTERNSHIP,
    "intern": EmploymentType.INTERNSHIP,
    "temporary": EmploymentType.TEMPORARY,
    "permanent": EmploymentType.FULL_TIME,
}


class SmartRecruitersJobSource(JobSource):
    """Reads a company's public SmartRecruiters job postings.

    The postings list omits descriptions, so details are fetched only for
    postings whose title matches the query. This keeps traffic bounded.
    """

    def __init__(
        self,
        company: str,
        *,
        company_name: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        company_id = company.strip()
        if not company_id:
            raise ValueError("company is required")
        self._company_id = company_id
        self._company = (company_name or "").strip() or company_id
        self._client = client or httpx.Client(timeout=timeout)
        self.info = SourceInfo(
            name=f"smartrecruiters:{company_id}",
            rate_limit_per_minute=60,
            supports_pagination=True,
            terms_note="SmartRecruiters public postings API",
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        matches: list[JobListing] = []
        offset = 0
        while offset < _MAX_POSTINGS and len(matches) < query.limit:
            payload = self._fetch_json(
                f"{_API_BASE}/{self._company_id}/postings",
                params={"limit": _PAGE_SIZE, "offset": offset},
            )
            if not isinstance(payload, dict) or not isinstance(
                payload.get("content"), list
            ):
                raise JobSourceParseError(
                    "smartrecruiters payload is missing a 'content' list"
                )
            content = payload["content"]
            if not content:
                break
            for summary in content:
                if not isinstance(summary, dict):
                    continue
                title = summary.get("name")
                posting_id = summary.get("id")
                if not isinstance(title, str) or not title.strip():
                    continue
                if posting_id is None:
                    continue
                if not any(wanted.lower() in title.lower() for wanted in query.titles):
                    continue
                detail = self._fetch_detail(posting_id)
                if detail is None:
                    continue
                listing = parse_smartrecruiters_posting(
                    detail,
                    self._company_id,
                    company_name=self._company,
                )
                if listing is None:
                    continue
                if filter_listings([listing], query):
                    matches.append(listing)
                    if len(matches) >= query.limit:
                        break
            total = payload.get("totalFound")
            offset += len(content)
            if len(content) < _PAGE_SIZE:
                break
            if isinstance(total, int) and offset >= total:
                break
        return matches

    def _fetch_detail(self, posting_id: object) -> dict[str, Any] | None:
        url = f"{_API_BASE}/{self._company_id}/postings/{posting_id}"
        try:
            response = self._client.get(url)
        except httpx.HTTPError:
            return None
        if response.status_code >= 400:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    def _fetch_json(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        try:
            response = self._client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise JobSourceFetchError(f"smartrecruiters request failed: {exc}") from exc
        if response.status_code >= 400:
            raise JobSourceFetchError(
                f"smartrecruiters returned HTTP {response.status_code}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise JobSourceParseError("smartrecruiters response was not JSON") from exc


def parse_smartrecruiters_posting(
    payload: Any, company: str, *, company_name: str | None = None
) -> JobListing | None:
    """Convert one SmartRecruiters posting detail into a JobListing."""
    if not isinstance(payload, dict):
        raise JobSourceParseError("smartrecruiters posting must be an object")
    title = _clean_text(payload.get("name"))
    url = _first_string(payload, ("postingUrl", "applyUrl", "ref"))
    if not title or not url:
        return None
    location = _location_from_payload(payload.get("location"))
    return JobListing(
        source=f"smartrecruiters:{company}",
        external_id=_string_or_none(payload.get("id")),
        company=company_name or company,
        title=title,
        description=_description(payload),
        canonical_url=url,
        location=location,
        employment_type=_employment_type(payload.get("typeOfEmployment")),
        published_at=_parse_datetime(payload.get("releasedDate")),
    )


def _description(payload: dict[str, Any]) -> str:
    job_ad = payload.get("jobAd")
    sections = job_ad.get("sections") if isinstance(job_ad, dict) else None
    if not isinstance(sections, dict):
        return ""
    parts: list[str] = []
    for key in _DESCRIPTION_SECTIONS:
        section = sections.get(key)
        if isinstance(section, dict):
            text = _html_to_text(section.get("text"))
        elif isinstance(section, str):
            text = _html_to_text(section)
        else:
            text = ""
        if text:
            parts.append(text)
    return "\n\n".join(parts)


def _location_from_payload(value: Any) -> JobLocation:
    if not isinstance(value, dict):
        return JobLocation()
    city = _clean_text(value.get("city")) or None
    country = _clean_text(value.get("country")) or None
    if value.get("remote") is True:
        work_mode = WorkMode.REMOTE
    elif value.get("hybrid") is True:
        work_mode = WorkMode.HYBRID
    elif city or country:
        work_mode = WorkMode.ONSITE
    else:
        work_mode = WorkMode.UNKNOWN
    return JobLocation(city=city, country=country, work_mode=work_mode)


def _employment_type(value: Any) -> EmploymentType:
    label = ""
    if isinstance(value, dict):
        label = _clean_text(value.get("label")) or _clean_text(value.get("id"))
    elif isinstance(value, str):
        label = _clean_text(value)
    key = "".join(ch for ch in label.lower() if ch.isalnum())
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


def _string_or_none(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _html_to_text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    soup = BeautifulSoup(unescape(value), "html.parser")
    return " ".join(soup.get_text(" ").split())
