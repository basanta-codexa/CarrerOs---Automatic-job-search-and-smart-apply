from app.domain.jobs import JobListing, SearchQuery, WorkMode


def filter_listings(listings: list[JobListing], query: SearchQuery) -> list[JobListing]:
    matches: list[JobListing] = []
    for listing in listings:
        if not any(title.lower() in listing.title.lower() for title in query.titles):
            continue
        if query.remote_only and listing.location.work_mode != WorkMode.REMOTE:
            continue
        if query.locations and not _location_matches(listing, query.locations):
            continue
        matches.append(listing)
        if len(matches) >= query.limit:
            break
    return matches


def _location_matches(listing: JobListing, locations: list[str]) -> bool:
    haystack = " ".join(
        part for part in (listing.location.city, listing.location.country) if part
    ).lower()
    return any(location.lower() in haystack for location in locations)
