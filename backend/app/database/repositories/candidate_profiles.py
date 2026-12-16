from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import CandidateProfileRecord
from app.domain.candidate import CandidateProfile


class CandidateProfileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def save(self, profile: CandidateProfile) -> CandidateProfileRecord:
        latest_version = (
            self._session.scalar(
                select(func.max(CandidateProfileRecord.profile_version))
            )
            or 0
        )
        next_version = latest_version + 1
        stored = profile.model_copy(update={"profile_version": next_version})
        record = CandidateProfileRecord(
            profile_version=next_version,
            profile_json=stored.model_dump(mode="json"),
        )
        self._session.add(record)
        self._session.flush()
        return record

    def latest(self) -> CandidateProfile | None:
        record = self._session.scalars(
            select(CandidateProfileRecord)
            .order_by(CandidateProfileRecord.profile_version.desc())
            .limit(1)
        ).first()
        if record is None:
            return None
        return CandidateProfile.model_validate(record.profile_json)

    def get_version(self, version: int) -> CandidateProfile | None:
        record = self._session.scalars(
            select(CandidateProfileRecord).where(
                CandidateProfileRecord.profile_version == version
            )
        ).first()
        if record is None:
            return None
        return CandidateProfile.model_validate(record.profile_json)

    def versions(self) -> list[int]:
        return list(
            self._session.scalars(
                select(CandidateProfileRecord.profile_version).order_by(
                    CandidateProfileRecord.profile_version
                )
            )
        )
