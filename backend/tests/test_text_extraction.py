from pathlib import Path

import pymupdf
import pytest
from docx import Document

from app.ingestion.text_extraction import (
    NoExtractableTextError,
    UnsupportedResumeFormatError,
    extract_text,
)


def _make_pdf(path: Path, lines: list[str]) -> Path:
    document = pymupdf.open()
    page = document.new_page()
    for index, line in enumerate(lines):
        page.insert_text((72, 72 + index * 20), line)
    document.save(path)
    document.close()
    return path


def _make_docx(path: Path) -> Path:
    document = Document()
    document.add_heading("Basanta", level=1)
    document.add_paragraph("Python Developer")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Python"
    table.rows[0].cells[1].text = "PyTorch"
    document.save(path)
    return path


def test_extract_pdf_text(tmp_path) -> None:
    path = _make_pdf(tmp_path / "resume.pdf", ["Basanta", "Python Developer"])

    text = extract_text(path)

    assert "Basanta" in text
    assert "Python Developer" in text
    assert text.index("Basanta") < text.index("Python Developer")


def test_extract_pdf_text_uppercase_suffix(tmp_path) -> None:
    path = _make_pdf(tmp_path / "RESUME.PDF", ["Basanta"])

    assert extract_text(path) == "Basanta"


def test_extract_docx_text_includes_paragraphs_and_tables(tmp_path) -> None:
    path = _make_docx(tmp_path / "resume.docx")

    assert extract_text(path).splitlines() == [
        "Basanta",
        "Python Developer",
        "Python | PyTorch",
    ]


def test_unsupported_format_rejected(tmp_path) -> None:
    path = tmp_path / "resume.txt"
    path.write_text("Basanta", encoding="utf-8")

    with pytest.raises(UnsupportedResumeFormatError):
        extract_text(path)


def test_missing_file_rejected(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        extract_text(tmp_path / "missing.pdf")


def test_empty_pdf_rejected(tmp_path) -> None:
    path = tmp_path / "empty.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()

    with pytest.raises(NoExtractableTextError):
        extract_text(path)


def test_empty_docx_rejected(tmp_path) -> None:
    path = tmp_path / "empty.docx"
    Document().save(path)

    with pytest.raises(NoExtractableTextError):
        extract_text(path)
