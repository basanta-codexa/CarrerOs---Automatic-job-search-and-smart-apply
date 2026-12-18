from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def test_add_and_get_by_name(factory) -> None:
    with session_scope(factory) as session:
        record = JobSourceRepository(session).add(
            name="greenhouse:acme",
            source_type="greenhouse",
            configuration={"board_token": "acme"},
            terms_note="public board API",
        )
        source_id = record.id

    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        loaded = repo.get(source_id)
        by_name = repo.get_by_name("greenhouse:acme")
        missing = repo.get_by_name("lever:nope")

    assert loaded.configuration == {"board_token": "acme"}
    assert loaded.enabled is True
    assert loaded.last_successful_sync_at is None
    assert by_name.id == source_id
    assert missing is None


def test_duplicate_name_rejected(factory) -> None:
    with session_scope(factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")

    with pytest.raises(IntegrityError):
        with session_scope(factory) as session:
            JobSourceRepository(session).add(name="fixture", source_type="fixture")


def test_list_enabled_only_and_set_enabled(factory) -> None:
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        repo.add(name="fixture", source_type="fixture")
        off = repo.add(name="greenhouse:x", source_type="greenhouse", enabled=False)

    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        enabled_names = [r.name for r in repo.list(enabled_only=True)]
        assert enabled_names == ["fixture"]
        assert repo.set_enabled(off.id, True) is True
        assert repo.set_enabled(9999, True) is False
        assert [r.name for r in repo.list(enabled_only=True)] == [
            "fixture",
            "greenhouse:x",
        ]


def test_record_success_and_error(factory) -> None:
    when = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        repo.add(name="lever:acme", source_type="lever")

    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        repo.record_error("lever:acme", "HTTP 500", at=when)
        record = repo.record_success("lever:acme", fetched_count=7, at=when)

    assert record.last_successful_sync_at == when
    assert record.last_discovered_count == 7
    assert record.last_error is None

    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        record = repo.record_error("lever:acme", "timeout", at=when)
        unknown = repo.record_success("nope", fetched_count=0, at=when)

    assert record.last_error == "timeout"
    assert record.last_discovered_count == 7
    assert unknown is None
