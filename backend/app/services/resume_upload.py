import zipfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from docx.opc.exceptions import PackageNotFoundError
from sqlalchemy.orm import Session

from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.resumes import ResumeRepository
from app.domain.candidate import CandidateProfile
from app.ingestion.pipeline import ingest_resume
from app.ingestion.profile_parser import ProfileParseError
from app.ingestion.text_extraction import NoExtractableTextError
from app.services.file_storage import LocalFileStorage

MAX_RESUME_BYTES = 5 * 1024 * 1024
SUPPORTED_RESUME_TYPES = {".pdf", ".docx"}


class ResumeUploadError(ValueError):
    """Base error for rejected resume uploads."""


class UnsupportedResumeFileError(ResumeUploadError):
    pass


class ResumeTooLargeError(ResumeUploadError):
    pass


@dataclass(frozen=True)
class ResumeUploadResult:
    resume_id: int
    profile_version: int
    profile: CandidateProfile


def upload_resume(
    *,
    session: Session,
    storage: LocalFileStorage,
    filename: str,
    data: bytes,
    max_bytes: int = MAX_RESUME_BYTES,
) -> ResumeUploadResult:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_RESUME_TYPES:
        raise UnsupportedResumeFileError(
            f"unsupported resume format: {suffix or '(none)'}"
        )
    if not data:
        raise ResumeUploadError("resume file is empty")
    if len(data) > max_bytes:
        raise ResumeTooLargeError(
            f"resume file exceeds the {max_bytes}-byte size limit"
        )

    stored = storage.save_bytes(data, extension=suffix)
    try:
        profile = ingest_resume(storage.path(stored.key))
    except (
        NoExtractableTextError,
        ProfileParseError,
        PackageNotFoundError,
        pymupdf.FileDataError,
        zipfile.BadZipFile,
    ) as exc:
        storage.delete(stored.key)
        raise ResumeUploadError(f"could not process resume: {exc}") from exc

    profile_record = CandidateProfileRepository(session).save(profile)
    resume_record = ResumeRepository(session).add(
        file_key=stored.key,
        file_hash=stored.sha256,
        file_type=suffix.lstrip("."),
    )
    saved_profile = profile.model_copy(
        update={"profile_version": profile_record.profile_version}
    )
    return ResumeUploadResult(
        resume_id=resume_record.id,
        profile_version=profile_record.profile_version,
        profile=saved_profile,
    )
