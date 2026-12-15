from datetime import date
from pathlib import Path

import pymupdf
import pytest
from docx import Document

from app.domain.candidate import VerificationStatus
from app.ingestion.pipeline import ingest_resume
from app.ingestion.text_extraction import UnsupportedResumeFormatError


def _make_resume_docx(path: Path) -> Path:
    document = Document()
    document.add_heading("Basanta Example", level=1)
    document.add_paragraph("basanta@example.com")
    document.add_heading("Summary", level=1)
    document.add_paragraph("ML engineer.")
    document.add_heading("Skills", level=1)
    document.add_paragraph("Python, PyTorch")
    document.add_heading("Projects", level=1)
    document.add_paragraph("Image classifier - Built with PyTorch")
    document.add_heading("Education", level=1)
    document.add_paragraph("B.Tech, Example University (2021-2025)")
    document.save(path)
    return path


def _make_resume_pdf(path: Path) -> Path:
    lines = [
        "Basanta Example",
        "basanta@example.com",
        "Summary",
        "ML engineer.",
        "Skills",
        "Python, PyTorch",
    ]
    document = pymupdf.open()
    page = document.new_page()
    for index, line in enumerate(lines):
        page.insert_text((72, 72 + index * 20), line)
    document.save(path)
    document.close()
    return path


def test_ingest_docx_resume_end_to_end(tmp_path) -> None:
    profile = ingest_resume(_make_resume_docx(tmp_path / "resume.docx"))

    assert profile.full_name == "Basanta Example"
    assert profile.email == "basanta@example.com"
    assert profile.summary == "ML engineer."
    assert [skill.canonical_name for skill in profile.skills] == ["Python", "PyTorch"]
    assert profile.projects[0].name == "Image classifier"
    assert profile.projects[0].description == "Built with PyTorch"
    assert profile.education[0].degree == "B.Tech"
    assert profile.education[0].institution == "Example University"
    assert profile.education[0].start_date == date(2021, 1, 1)
    assert profile.education[0].end_date == date(2025, 12, 31)
    assert (
        profile.projects[0].verification_status
        == VerificationStatus.EXTRACTED_UNREVIEWED
    )


def test_ingest_pdf_resume_end_to_end(tmp_path) -> None:
    profile = ingest_resume(_make_resume_pdf(tmp_path / "resume.pdf"))

    assert profile.full_name == "Basanta Example"
    assert profile.email == "basanta@example.com"
    assert profile.summary == "ML engineer."
    assert [skill.canonical_name for skill in profile.skills] == ["Python", "PyTorch"]


def test_ingest_missing_file_propagates(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        ingest_resume(tmp_path / "missing.pdf")


def test_ingest_unsupported_format_propagates(tmp_path) -> None:
    path = tmp_path / "resume.txt"
    path.write_text("Basanta Example", encoding="utf-8")

    with pytest.raises(UnsupportedResumeFormatError):
        ingest_resume(path)
