from app.domain.job_normalization import (
    canonicalize_url,
    job_fingerprint,
    normalize_company,
    normalize_title,
)


def test_canonicalize_url_strips_tracking_sorts_query_and_drops_fragment() -> None:
    url = "https://WWW.Example.com/jobs/1/?utm_source=linkedin&b=2&a=1#apply"

    assert canonicalize_url(url) == "https://example.com/jobs/1?a=1&b=2"


def test_canonicalize_url_normalizes_root_and_trailing_slash() -> None:
    assert canonicalize_url("https://Example.com") == "https://example.com/"
    assert canonicalize_url("https://example.com/jobs/") == ("https://example.com/jobs")


def test_canonicalize_url_keeps_meaningful_query_params() -> None:
    assert canonicalize_url("https://example.com/job?id=42&ref=news") == (
        "https://example.com/job?id=42"
    )


def test_normalize_title() -> None:
    assert normalize_title("  Junior  ML Engineer — ") == "junior ml engineer"


def test_normalize_company_strips_legal_suffixes() -> None:
    assert normalize_company("Example Pvt Ltd.") == "example"
    assert normalize_company("Data Co.") == "data"
    assert normalize_company("  ACME   Inc ") == "acme"


def test_job_fingerprint_stable_across_cosmetic_variations() -> None:
    first = job_fingerprint(
        company="Example Pvt Ltd.",
        title="ML Engineer",
        city="Bengaluru",
        country="India",
    )
    second = job_fingerprint(
        company="example",
        title=" ml engineer ",
        city="bengaluru",
        country="INDIA",
    )

    assert first == second
    assert len(first) == 64


def test_job_fingerprint_distinguishes_locations() -> None:
    base = job_fingerprint(company="Example", title="ML Engineer", city="Bengaluru")
    other = job_fingerprint(company="Example", title="ML Engineer", city="Pune")

    assert base != other
