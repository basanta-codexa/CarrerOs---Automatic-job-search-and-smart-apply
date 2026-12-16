from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.services.file_storage import LocalFileStorage


def get_session(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_storage(request: Request) -> LocalFileStorage:
    return request.app.state.storage
