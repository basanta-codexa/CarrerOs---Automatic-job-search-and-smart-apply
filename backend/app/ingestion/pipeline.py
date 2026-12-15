"""End-to-end resume ingestion: file -> text -> sections -> draft profile.

The result is a draft ``CandidateProfile`` whose claims are all
``extracted_unreviewed``; persistence and candidate review come later.
"""

from pathlib import Path

from app.domain.candidate import CandidateProfile
from app.ingestion.profile_parser import parse_candidate_profile
from app.ingestion.sections import split_sections
from app.ingestion.text_extraction import extract_text


def ingest_resume(source: Path | str) -> CandidateProfile:
    return parse_candidate_profile(split_sections(extract_text(source)))
