from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import JobSourceRecord


def _now() -> datetime:
    return datetime.now(UTC)


class JobSourceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        name: str,
        source_type: str,
        configuration: Mapping[str, Any] | None = None,
        terms_note: str | None = None,
        enabled: bool = True,
    ) -> JobSourceRecord:
        record = JobSourceRecord(
            name=name,
            source_type=source_type,
            configuration=dict(configuration or {}),
            terms_note=terms_note,
            enabled=enabled,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def list(self, *, enabled_only: bool = False) -> list[JobSourceRecord]:
        statement = select(JobSourceRecord).order_by(JobSourceRecord.id.asc())
        if enabled_only:
            statement = statement.where(JobSourceRecord.enabled.is_(True))
        return list(self._session.scalars(statement))

    def get(self, source_id: int) -> JobSourceRecord | None:
        return self._session.get(JobSourceRecord, source_id)

    def get_by_name(self, name: str) -> JobSourceRecord | None:
        return self._session.scalars(
            select(JobSourceRecord).where(JobSourceRecord.name == name)
        ).first()

    def set_enabled(self, source_id: int, enabled: bool) -> bool:
        record = self.get(source_id)
        if record is None:
            return False
        record.enabled = enabled
        self._session.flush()
        return True

    def record_success(
        self, name: str, *, fetched_count: int, at: datetime | None = None
    ) -> JobSourceRecord | None:
        record = self.get_by_name(name)
        if record is None:
            return None
        record.last_successful_sync_at = at or _now()
        record.last_error = None
        record.last_discovered_count = fetched_count
        self._session.flush()
        return record

    def record_error(
        self, name: str, error: str, *, at: datetime | None = None
    ) -> JobSourceRecord | None:
        record = self.get_by_name(name)
        if record is None:
            return None
        record.last_error = error[:2000]
        record.updated_at = at or _now()
        self._session.flush()
        return record
