"""Curated, live-verified catalog of job board sources.

Every board listed here was probed against its public ATS API. Seeding
re-verifies each entry by fetching it once, so a token that stops working
is reported as unverified instead of being registered silently.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SEGMENT_STARTUP = "startup"

_BOARD_KEYS = {
    "greenhouse": "board_token",
    "lever": "site",
    "ashby": "board_name",
}

_TERMS = {
    "greenhouse": "Greenhouse public job board API",
    "lever": "Lever public postings API",
    "ashby": "Ashby public posting API",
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

CATALOGS: Mapping[str, tuple[CatalogSource, ...]] = {
    SEGMENT_STARTUP: STARTUP_CATALOG,
}


def catalog_for(segment: str) -> tuple[CatalogSource, ...]:
    if segment not in CATALOGS:
        raise ValueError(f"unknown catalog segment {segment!r}")
    return CATALOGS[segment]
