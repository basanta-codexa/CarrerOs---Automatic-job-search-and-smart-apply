from enum import StrEnum

from app.domain.job_normalization import (
    canonicalize_url,
    normalize_company,
    normalize_title,
)
from app.domain.jobs import JobListing


class DuplicateVerdict(StrEnum):
    DUPLICATE = "duplicate"
    POSSIBLE_DUPLICATE = "possible_duplicate"
    DISTINCT = "distinct"


def _norm_location(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def compare_jobs(first: JobListing, second: JobListing) -> DuplicateVerdict:
    if (
        first.source == second.source
        and first.external_id
        and first.external_id == second.external_id
    ):
        return DuplicateVerdict.DUPLICATE

    if canonicalize_url(str(first.canonical_url)) == canonicalize_url(
        str(second.canonical_url)
    ):
        return DuplicateVerdict.DUPLICATE

    same_company = normalize_company(first.company) == normalize_company(second.company)
    same_title = normalize_title(first.title) == normalize_title(second.title)
    if not (same_company and same_title):
        return DuplicateVerdict.DISTINCT

    same_city = _norm_location(first.location.city) == _norm_location(
        second.location.city
    )
    same_country = _norm_location(first.location.country) == _norm_location(
        second.location.country
    )
    if same_city and same_country:
        return DuplicateVerdict.DUPLICATE
    return DuplicateVerdict.POSSIBLE_DUPLICATE


def find_duplicate(
    candidate: JobListing, existing: list[JobListing]
) -> JobListing | None:
    for job in existing:
        if compare_jobs(candidate, job) == DuplicateVerdict.DUPLICATE:
            return job
    return None


def dedupe_listings(
    listings: list[JobListing],
) -> tuple[list[JobListing], list[JobListing]]:
    """Split listings into (unique, duplicates); the first occurrence wins."""
    unique: list[JobListing] = []
    duplicates: list[JobListing] = []
    for listing in listings:
        if find_duplicate(listing, unique) is not None:
            duplicates.append(listing)
        else:
            unique.append(listing)
    return unique, duplicates
