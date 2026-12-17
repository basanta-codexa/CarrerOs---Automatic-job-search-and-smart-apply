import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "ref",
    "refid",
    "source",
    "trackingid",
    "trk",
    "lever-source",
    "gh_src",
}
_COMPANY_SUFFIXES = (
    " private limited",
    " pvt ltd",
    " pvt. ltd.",
    " pvt ltd.",
    " incorporated",
    " inc.",
    " inc",
    " llc",
    " ltd.",
    " ltd",
    " limited",
    " gmbh",
    " corp.",
    " corp",
    " co.",
    " co",
)


def _is_tracking_param(name: str) -> bool:
    lowered = name.lower()
    return lowered in _TRACKING_PARAMS or lowered.startswith(_TRACKING_PARAM_PREFIXES)


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/") or "/"
    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking_param(key)
    ]
    query = urlencode(sorted(query_pairs))
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


def normalize_title(title: str) -> str:
    collapsed = " ".join(title.lower().split())
    return collapsed.strip(" -–—,;:|")


def normalize_company(company: str) -> str:
    collapsed = " ".join(company.lower().split()).strip(" .,")
    for suffix in _COMPANY_SUFFIXES:
        if collapsed.endswith(suffix) and len(collapsed) > len(suffix):
            return collapsed[: -len(suffix)].rstrip(" ,.")
    return collapsed


def job_fingerprint(
    *,
    company: str,
    title: str,
    city: str | None = None,
    country: str | None = None,
) -> str:
    key = "|".join(
        (
            normalize_company(company),
            normalize_title(title),
            (city or "").strip().lower(),
            (country or "").strip().lower(),
        )
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
