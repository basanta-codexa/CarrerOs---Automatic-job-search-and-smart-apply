from pathlib import Path

import pymupdf
from docx import Document


class UnsupportedResumeFormatError(ValueError):
    """Raised when the resume file suffix is not .pdf or .docx."""


class NoExtractableTextError(ValueError):
    """Raised when a resume file contains no extractable text."""


def extract_text(source: Path | str) -> str:
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"resume file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf_text(path)
    if suffix == ".docx":
        return extract_docx_text(path)
    raise UnsupportedResumeFormatError(
        f"unsupported resume format: {suffix or '(none)'}"
    )


def extract_pdf_text(path: Path) -> str:
    # Read bytes first so no file handle is left open on Windows if the PDF
    # is corrupt and ``pymupdf.open`` raises.
    with pymupdf.open(stream=path.read_bytes(), filetype="pdf") as document:
        pages = [page.get_text().strip() for page in document]
    text = "\n".join(page for page in pages if page)
    if not text:
        raise NoExtractableTextError(f"no extractable text in PDF: {path}")
    return text


def extract_docx_text(path: Path) -> str:
    document = Document(str(path))
    lines = [paragraph.text.strip() for paragraph in document.paragraphs]
    lines = [line for line in lines if line]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    text = "\n".join(lines)
    if not text:
        raise NoExtractableTextError(f"no extractable text in DOCX: {path}")
    return text
