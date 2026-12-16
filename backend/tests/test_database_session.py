import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, select

from app.database.session import (
    create_db_engine,
    create_session_factory,
    session_scope,
)

metadata = MetaData()
items = Table(
    "items",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String, nullable=False),
)


def _setup():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    metadata.create_all(engine)
    return engine, create_session_factory(engine)


def test_engine_connects() -> None:
    engine, _ = _setup()

    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar() == 1


def test_file_sqlite_creates_parent_directory(tmp_path) -> None:
    db_path = tmp_path / "nested" / "careeros.db"
    engine = create_db_engine(f"sqlite+pysqlite:///{db_path.as_posix()}")

    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")

    assert db_path.exists()


def test_session_scope_commits_on_success() -> None:
    engine, factory = _setup()

    with session_scope(factory) as session:
        session.execute(items.insert().values(name="a"))

    with engine.connect() as connection:
        assert connection.execute(select(items.c.name)).scalars().all() == ["a"]


def test_session_scope_rolls_back_on_error() -> None:
    engine, factory = _setup()

    with pytest.raises(RuntimeError):
        with session_scope(factory) as session:
            session.execute(items.insert().values(name="b"))
            raise RuntimeError("boom")

    with engine.connect() as connection:
        assert connection.execute(select(items.c.name)).scalars().all() == []
