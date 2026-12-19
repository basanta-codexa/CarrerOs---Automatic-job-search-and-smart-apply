from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.domain.applications import (
    Application,
    ApplicationStatus,
    ApplicationTransitionError,
)
from app.services.applications import (
    ApplicationNotFoundError,
    ApplicationService,
    JobNotFoundError,
    ProfileNotFoundError,
)

router = APIRouter(prefix="/applications", tags=["applications"])

SessionDep = Annotated[Session, Depends(get_session)]


class PrepareApplicationRequest(BaseModel):
    job_id: int


class ApprovalRequest(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class RejectionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


@router.post("", response_model=Application)
def prepare_application(
    request: PrepareApplicationRequest, session: SessionDep
) -> Application:
    try:
        return ApplicationService(session).prepare(request.job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail="job not found") from exc
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="no candidate profile yet") from exc


@router.get("", response_model=list[Application])
def list_applications(
    session: SessionDep,
    job_id: int | None = None,
    status: ApplicationStatus | None = None,
) -> list[Application]:
    return ApplicationService(session).list(job_id=job_id, status=status)


@router.get("/{application_id}", response_model=Application)
def get_application(application_id: int, session: SessionDep) -> Application:
    try:
        return ApplicationService(session).get(application_id)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="application not found") from exc


@router.post("/{application_id}/approve", response_model=Application)
def approve_application(
    application_id: int,
    session: SessionDep,
    request: ApprovalRequest | None = None,
) -> Application:
    service = ApplicationService(session)
    try:
        return service.approve(
            application_id, note=request.note if request is not None else None
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="application not found") from exc
    except ApplicationTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{application_id}/reject", response_model=Application)
def reject_application(
    application_id: int,
    session: SessionDep,
    request: RejectionRequest | None = None,
) -> Application:
    service = ApplicationService(session)
    try:
        return service.reject(
            application_id, reason=request.reason if request is not None else None
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="application not found") from exc
    except ApplicationTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
