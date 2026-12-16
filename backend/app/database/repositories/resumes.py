from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ResumeRecord


class ResumeRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        file_key: str,
        file_hash: str,
        file_type: str,
        is_original: bool = True,
    ) -> ResumeRecord:
        record = ResumeRecord(
            file_key=file_key,
            file_hash=file_hash,
            file_type=file_type,
            is_original=is_original,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def list(self) -> list[ResumeRecord]:
        return list(
            self._session.scalars(select(ResumeRecord).order_by(ResumeRecord.id.asc()))
        )

    def get(self, resume_id: int) -> ResumeRecord | None:
        return self._session.get(ResumeRecord, resume_id)
