from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_session, get_storage
from app.domain.candidate import CandidateProfile
from app.services.file_storage import LocalFileStorage
from app.services.resume_upload import (
    MAX_RESUME_BYTES,
    ResumeTooLargeError,
    ResumeUploadError,
    UnsupportedResumeFileError,
    upload_resume,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])

SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[LocalFileStorage, Depends(get_storage)]


class ResumeUploadResponse(BaseModel):
    resume_id: int
    profile_version: int
    profile: CandidateProfile


@router.post(
    "/upload",
    status_code=201,
    response_model=ResumeUploadResponse,
)
async def upload_resume_file(
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    storage: StorageDep,
) -> ResumeUploadResponse:
    data = await file.read(MAX_RESUME_BYTES + 1)
    try:
        result = upload_resume(
            session=session,
            storage=storage,
            filename=file.filename or "",
            data=data,
            max_bytes=MAX_RESUME_BYTES,
        )
    except UnsupportedResumeFileError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except ResumeTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ResumeUploadError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ResumeUploadResponse(
        resume_id=result.resume_id,
        profile_version=result.profile_version,
        profile=result.profile,
    )
