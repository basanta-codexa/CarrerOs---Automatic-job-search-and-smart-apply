import pytest

from app.database.repositories.job_sources import JobSourceRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.domain.jobs import JobListing
from app.integrations.job_sources.base import JobSourceFetchError
from app.integrations.job_sources.catalog import (
    ALL_SEGMENTS,
    CATALOGS,
    SEGMENT_ALL,
    SEGMENT_MNC,
    SEGMENT_SERVICE_BASED,
    SEGMENT_STARTUP,
    STARTUP_CATALOG,
    CatalogSource,
    catalog_for,
)
from app.integrations.job_sources.fixture import FixtureJobSource
from app.services.source_seeding import SeedStatus, seed_catalog


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def _entry(token: str, source_type: str = "ashby") -> CatalogSource:
    return CatalogSource(
        name=f"{source_type}:{token}",
        source_type=source_type,
        board_key=token,
        company_name=token.title(),
        segment=SEGMENT_STARTUP,
        terms_note="test",
    )


class RecordingBuilder:
    def __init__(self, failing: set[str] | None = None) -> None:
        self.calls: list[tuple[str, dict, str | None]] = []
        self._failing = failing or set()

    def __call__(self, *, source_type, configuration, name=None):
        self.calls.append((source_type, dict(configuration), name))
        token = str(configuration.get("board_name", ""))
        if token in self._failing:
            raise JobSourceFetchError("HTTP 404")
        return FixtureJobSource(
            [
                JobListing(
                    source=f"{source_type}:{token}",
                    company=str(configuration.get("company_name", token)),
                    title="AI Engineer",
                    canonical_url="https://example.com/jobs/1",
                )
            ]
        )


def test_startup_catalog_is_valid_and_has_ats_mix() -> None:
    names = [entry.name for entry in STARTUP_CATALOG]
    assert len(names) == len(set(names))
    assert {entry.source_type for entry in STARTUP_CATALOG} == {"ashby", "greenhouse"}
    for entry in STARTUP_CATALOG:
        config = entry.configuration()
        assert config["segment"] == "startup"
        assert config["company_name"]
        assert entry.terms_note


def test_catalog_lookup_and_unknown_segment() -> None:
    assert catalog_for("startup") == STARTUP_CATALOG
    assert catalog_for(SEGMENT_MNC) == CATALOGS[SEGMENT_MNC]
    assert catalog_for(SEGMENT_SERVICE_BASED) == CATALOGS[SEGMENT_SERVICE_BASED]
    with pytest.raises(ValueError):
        catalog_for("unicorn")


def test_all_segments_catalog_is_unique_and_covers_three_segments() -> None:
    entries = catalog_for(SEGMENT_ALL)
    names = [entry.name for entry in entries]

    assert len(names) == len(set(names))
    assert {entry.segment for entry in entries} == set(ALL_SEGMENTS)
    assert {entry.source_type for entry in entries} == {
        "ashby",
        "greenhouse",
        "lever",
        "smartrecruiters",
    }
    for segment in ALL_SEGMENTS:
        assert catalog_for(segment) == CATALOGS[segment]
    for entry in entries:
        config = entry.configuration()
        assert config["segment"] == entry.segment
        assert config["company_name"] == entry.company_name


def test_seeding_verifies_and_registers_sources(factory) -> None:
    builder = RecordingBuilder()
    entries = [_entry("acme"), _entry("beta", source_type="greenhouse")]

    with session_scope(factory) as session:
        outcomes = seed_catalog(session, entries, builder=builder)

    assert [outcome.status for outcome in outcomes] == [
        SeedStatus.REGISTERED,
        SeedStatus.REGISTERED,
    ]
    assert outcomes[0].sample_title == "AI Engineer"
    assert len(builder.calls) == 2
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        record = repo.get_by_name("ashby:acme")
        assert record is not None
        assert record.configuration["segment"] == "startup"
        assert record.configuration["company_name"] == "Acme"
        assert record.enabled is True


def test_existing_source_is_skipped_without_probing(factory) -> None:
    builder = RecordingBuilder()
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        repo.add(
            name="ashby:acme",
            source_type="ashby",
            configuration={"board_name": "acme"},
        )
        outcomes = seed_catalog(session, [_entry("acme")], builder=builder)

    assert outcomes[0].status == SeedStatus.EXISTS
    assert builder.calls == []
    with session_scope(factory) as session:
        record = JobSourceRepository(session).get_by_name("ashby:acme")
        assert record is not None
        assert record.configuration == {
            "board_name": "acme",
            "company_name": "Acme",
            "segment": "startup",
        }
        assert record.terms_note == "test"


def test_metadata_backfill_keeps_existing_custom_values(factory) -> None:
    builder = RecordingBuilder()
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        repo.add(
            name="ashby:acme",
            source_type="ashby",
            configuration={
                "board_name": "acme",
                "company_name": "Custom Acme",
                "segment": "custom",
            },
        )
        seed_catalog(session, [_entry("acme")], builder=builder)

    with session_scope(factory) as session:
        record = JobSourceRepository(session).get_by_name("ashby:acme")
        assert record is not None
        assert record.configuration["company_name"] == "Custom Acme"
        assert record.configuration["segment"] == "custom"
        assert builder.calls == []


def test_failing_board_is_reported_unverified_and_not_registered(factory) -> None:
    builder = RecordingBuilder(failing={"broken"})

    with session_scope(factory) as session:
        outcomes = seed_catalog(
            session, [_entry("broken"), _entry("works")], builder=builder
        )

    assert outcomes[0].status == SeedStatus.UNVERIFIED
    assert outcomes[0].error == "HTTP 404"
    assert outcomes[1].status == SeedStatus.REGISTERED
    with session_scope(factory) as session:
        repo = JobSourceRepository(session)
        assert repo.get_by_name("ashby:broken") is None
        assert repo.get_by_name("ashby:works") is not None


def test_verification_can_be_skipped_explicitly(factory) -> None:
    builder = RecordingBuilder()

    with session_scope(factory) as session:
        outcomes = seed_catalog(
            session, [_entry("acme")], verify=False, builder=builder
        )

    assert outcomes[0].status == SeedStatus.REGISTERED
    assert outcomes[0].sample_title is None
    assert builder.calls == []
