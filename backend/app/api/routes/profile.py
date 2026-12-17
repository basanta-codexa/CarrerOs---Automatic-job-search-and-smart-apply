from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.domain.candidate import CandidateProfile
from app.services.profile_review import confirm_profile

router = APIRouter(prefix="/profile", tags=["profile"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("", response_model=CandidateProfile)
def get_profile(session: SessionDep) -> CandidateProfile:
    profile = CandidateProfileRepository(session).latest()
    if profile is None:
        raise HTTPException(status_code=404, detail="no candidate profile yet")
    return profile


@router.post("/confirm", response_model=CandidateProfile)
def confirm_latest_profile(session: SessionDep) -> CandidateProfile:
    repo = CandidateProfileRepository(session)
    profile = repo.latest()
    if profile is None:
        raise HTTPException(status_code=404, detail="no candidate profile yet")

    confirmed = confirm_profile(profile)
    record = repo.save(confirmed)
    return confirmed.model_copy(update={"profile_version": record.profile_version})
