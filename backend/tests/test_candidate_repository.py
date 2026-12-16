import pytest

from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.domain.candidate import CandidateProfile, Skill, VerificationStatus


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def _profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Basanta Example",
        email="basanta@example.com",
        skills=[Skill(canonical_name="Python")],
    )


def test_latest_is_none_when_empty(factory) -> None:
    with session_scope(factory) as session:
        assert CandidateProfileRepository(session).latest() is None


def test_save_and_latest_roundtrip(factory) -> None:
    with session_scope(factory) as session:
        record = CandidateProfileRepository(session).save(_profile())

    assert record.profile_version == 1

    with session_scope(factory) as session:
        loaded = CandidateProfileRepository(session).latest()

    assert loaded == _profile()
    assert loaded.profile_version == 1
    assert (
        loaded.skills[0].verification_status == VerificationStatus.EXTRACTED_UNREVIEWED
    )
