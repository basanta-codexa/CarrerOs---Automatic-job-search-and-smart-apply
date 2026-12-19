"""Curated, live-verified catalog of job board sources.

Every board listed here was probed against its public ATS API. Seeding
re-verifies each entry by fetching it once, so a token that stops working
is reported as unverified instead of being registered silently.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SEGMENT_STARTUP = "startup"
SEGMENT_MNC = "mnc"
SEGMENT_SERVICE_BASED = "service_based"
SEGMENT_ALL = "all"
ALL_SEGMENTS: tuple[str, ...] = (
    SEGMENT_STARTUP,
    SEGMENT_MNC,
    SEGMENT_SERVICE_BASED,
)

_BOARD_KEYS = {
    "greenhouse": "board_token",
    "lever": "site",
    "ashby": "board_name",
    "smartrecruiters": "company",
}

_TERMS = {
    "greenhouse": "Greenhouse public job board API",
    "lever": "Lever public postings API",
    "ashby": "Ashby public posting API",
    "smartrecruiters": "SmartRecruiters public postings API",
}


@dataclass(frozen=True)
class CatalogSource:
    name: str
    source_type: str
    board_key: str
    company_name: str
    segment: str
    terms_note: str

    def configuration(self) -> dict[str, Any]:
        return {
            _BOARD_KEYS[self.source_type]: self.board_key,
            "company_name": self.company_name,
            "segment": self.segment,
        }


def _entry(
    source_type: str,
    board_key: str,
    company_name: str,
    segment: str = SEGMENT_STARTUP,
) -> CatalogSource:
    return CatalogSource(
        name=f"{source_type}:{board_key}",
        source_type=source_type,
        board_key=board_key,
        company_name=company_name,
        segment=segment,
        terms_note=_TERMS[source_type],
    )


STARTUP_CATALOG: tuple[CatalogSource, ...] = (
    # Ashby boards
    _entry("ashby", "supabase", "Supabase"),
    _entry("ashby", "modal", "Modal"),
    _entry("ashby", "perplexity", "Perplexity"),
    _entry("ashby", "elevenlabs", "ElevenLabs"),
    _entry("ashby", "sierra", "Sierra"),
    _entry("ashby", "harvey", "Harvey"),
    _entry("ashby", "deepgram", "Deepgram"),
    _entry("ashby", "langchain", "LangChain"),
    _entry("ashby", "decagon", "Decagon"),
    _entry("ashby", "abridge", "Abridge"),
    _entry("ashby", "dust", "Dust"),
    _entry("ashby", "hex", "Hex"),
    _entry("ashby", "cognition", "Cognition"),
    _entry("ashby", "baseten", "Baseten"),
    _entry("ashby", "fireworks", "Fireworks AI"),
    _entry("ashby", "anyscale", "Anyscale"),
    _entry("ashby", "synthesia", "Synthesia"),
    _entry("ashby", "pinecone", "Pinecone"),
    _entry("ashby", "resend", "Resend"),
    _entry("ashby", "lovable", "Lovable"),
    _entry("ashby", "posthog", "PostHog"),
    _entry("ashby", "linear", "Linear"),
    _entry("ashby", "runway", "Runway"),
    # Greenhouse boards
    _entry("greenhouse", "assemblyai", "AssemblyAI"),
    _entry("greenhouse", "vercel", "Vercel"),
    _entry("greenhouse", "watershed", "Watershed"),
    _entry("greenhouse", "airtable", "Airtable"),
    _entry("greenhouse", "netlify", "Netlify"),
)

MNC_CATALOG: tuple[CatalogSource, ...] = (
    # Greenhouse boards
    _entry("greenhouse", "stripe", "Stripe", SEGMENT_MNC),
    _entry("greenhouse", "airbnb", "Airbnb", SEGMENT_MNC),
    _entry("greenhouse", "databricks", "Databricks", SEGMENT_MNC),
    _entry("greenhouse", "anthropic", "Anthropic", SEGMENT_MNC),
    _entry("greenhouse", "scaleai", "Scale AI", SEGMENT_MNC),
    _entry("greenhouse", "dropbox", "Dropbox", SEGMENT_MNC),
    _entry("greenhouse", "twilio", "Twilio", SEGMENT_MNC),
    _entry("greenhouse", "reddit", "Reddit", SEGMENT_MNC),
    _entry("greenhouse", "pinterest", "Pinterest", SEGMENT_MNC),
    _entry("greenhouse", "lyft", "Lyft", SEGMENT_MNC),
    _entry("greenhouse", "instacart", "Instacart", SEGMENT_MNC),
    _entry("greenhouse", "okta", "Okta", SEGMENT_MNC),
    _entry("greenhouse", "squarespace", "Squarespace", SEGMENT_MNC),
    _entry("greenhouse", "tripadvisor", "Tripadvisor", SEGMENT_MNC),
    _entry("greenhouse", "samsara", "Samsara", SEGMENT_MNC),
    _entry("greenhouse", "fivetran", "Fivetran", SEGMENT_MNC),
    _entry("greenhouse", "mongodb", "MongoDB", SEGMENT_MNC),
    _entry("greenhouse", "elastic", "Elastic", SEGMENT_MNC),
    _entry("greenhouse", "datadog", "Datadog", SEGMENT_MNC),
    _entry("greenhouse", "cloudflare", "Cloudflare", SEGMENT_MNC),
    _entry("greenhouse", "gitlab", "GitLab", SEGMENT_MNC),
    _entry("greenhouse", "robinhood", "Robinhood", SEGMENT_MNC),
    _entry("greenhouse", "coinbase", "Coinbase", SEGMENT_MNC),
    _entry("greenhouse", "figma", "Figma", SEGMENT_MNC),
    _entry("greenhouse", "duolingo", "Duolingo", SEGMENT_MNC),
    _entry("greenhouse", "agoda", "Agoda", SEGMENT_MNC),
    # Ashby boards
    _entry("ashby", "openai", "OpenAI", SEGMENT_MNC),
    _entry("ashby", "cohere", "Cohere", SEGMENT_MNC),
    _entry("ashby", "notion", "Notion", SEGMENT_MNC),
    # Lever boards
    _entry("lever", "palantir", "Palantir", SEGMENT_MNC),
)

# IT services, consulting, digital agencies, and business-process services.
SERVICE_BASED_CATALOG: tuple[CatalogSource, ...] = (
    # Greenhouse boards
    _entry("greenhouse", "tcs", "TCS", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "valtech", "Valtech", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "capco", "Capco", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "akqa", "AKQA", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "rga", "RGA", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "ogilvy", "Ogilvy", SEGMENT_SERVICE_BASED),
    _entry("greenhouse", "criticalmass", "Critical Mass", SEGMENT_SERVICE_BASED),
    # Ashby boards
    _entry("ashby", "thoughtworks", "Thoughtworks", SEGMENT_SERVICE_BASED),
    # SmartRecruiters boards
    _entry("smartrecruiters", "endava", "Endava", SEGMENT_SERVICE_BASED),
    _entry("smartrecruiters", "sutherland", "Sutherland", SEGMENT_SERVICE_BASED),
    _entry("smartrecruiters", "caci", "CACI", SEGMENT_SERVICE_BASED),
    _entry("smartrecruiters", "alorica", "Alorica", SEGMENT_SERVICE_BASED),
    _entry("smartrecruiters", "ttec", "TTEC", SEGMENT_SERVICE_BASED),
)

CATALOGS: Mapping[str, tuple[CatalogSource, ...]] = {
    SEGMENT_STARTUP: STARTUP_CATALOG,
    SEGMENT_MNC: MNC_CATALOG,
    SEGMENT_SERVICE_BASED: SERVICE_BASED_CATALOG,
}


def catalog_for(segment: str) -> tuple[CatalogSource, ...]:
    if segment == SEGMENT_ALL:
        return tuple(entry for name in ALL_SEGMENTS for entry in CATALOGS[name])
    if segment not in CATALOGS:
        raise ValueError(f"unknown catalog segment {segment!r}")
    return CATALOGS[segment]
