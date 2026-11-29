"""Persistence acceptance: fresh storage initializes, commits survive restart."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from corvex.bootstrap.persistence import Persistence, initialize_persistence, open_persistence
from corvex.bootstrap.settings import AppSettings
from corvex.infrastructure.sqlite.database import MigrationError
from corvex.modules.engagements.domain.models import Engagement
from corvex.modules.memory.adapters.outbound.sqlite import SQLiteMemoryRepository
from corvex.modules.memory.api import (
    MemoryConflictError,
    MemoryId,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    MemorySource,
)
from corvex.shared.identifiers import EngagementId, EvidenceId, TaskId


def settings_for(tmp_path: Path) -> AppSettings:
    return AppSettings(
        data_directory=tmp_path / "data",
        skills_directory=tmp_path / "skills",
    )


def make_record(
    *,
    engagement: str = "eng-1",
    memory_id: str = "mem-1",
    revision: int = 1,
    content: str = "Login form posts to /session",
    kind: MemoryKind = MemoryKind.OBSERVATION,
) -> MemoryRecord:
    return MemoryRecord(
        memory_id=MemoryId(memory_id),
        engagement_id=EngagementId(engagement),
        kind=kind,
        content=content,
        source=MemorySource(
            author="agent:1",
            evidence_ids=(EvidenceId("ev-1"),),
            task_id=TaskId("task-1"),
        ),
        recorded_at=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        revision=revision,
    )


def ensure_engagement(persistence: Persistence, engagement_id: str = "eng-1") -> None:
    with persistence.engagement_unit_of_work() as unit_of_work:
        if unit_of_work.repository.get(EngagementId(engagement_id)) is None:
            now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
            unit_of_work.repository.add(
                Engagement(
                    engagement_id=EngagementId(engagement_id),
                    name="Lab",
                    target="https://lab.test",
                    description="",
                    created_at=now,
                    updated_at=now,
                )
            )
            unit_of_work.commit()


def write(persistence: Persistence, *records: MemoryRecord) -> None:
    for record in records:
        ensure_engagement(persistence, record.engagement_id)
    with persistence.memory_unit_of_work() as unit_of_work:
        for record in records:
            unit_of_work.repository.record(record)
        unit_of_work.commit()


def test_fresh_database_is_created_and_migrations_are_idempotent(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)

    persistence = initialize_persistence(settings)
    assert persistence.database.path == settings.database_path
    assert settings.database_path.is_file()

    initialize_persistence(settings)


def test_committed_records_survive_a_restart(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    record = make_record()
    write(initialize_persistence(settings), record)

    restarted = open_persistence(settings)
    stored = restarted.memory_reader.get(
        engagement_id=record.engagement_id,
        memory_id=record.memory_id,
    )

    assert stored == record
    assert stored is not None
    assert stored.source.evidence_ids == (EvidenceId("ev-1"),)
    assert stored.source.task_id == TaskId("task-1")


def test_uncommitted_writes_roll_back(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    persistence = initialize_persistence(settings)
    ensure_engagement(persistence, "eng-1")

    with persistence.memory_unit_of_work() as unit_of_work:
        unit_of_work.repository.record(make_record())

    assert (
        persistence.memory_reader.get(
            engagement_id=EngagementId("eng-1"), memory_id=MemoryId("mem-1")
        )
        is None
    )


def test_writes_require_an_active_unit_of_work(tmp_path: Path) -> None:
    persistence = initialize_persistence(settings_for(tmp_path))
    connection = persistence.database.connect()
    try:
        repository = SQLiteMemoryRepository(connection)
        with pytest.raises(RuntimeError):
            repository.record(make_record())
    finally:
        connection.close()


def test_revisions_must_follow_the_stored_history(tmp_path: Path) -> None:
    persistence = initialize_persistence(settings_for(tmp_path))
    write(persistence, make_record(revision=1))

    with pytest.raises(MemoryConflictError):
        write(persistence, make_record(revision=1))
    with pytest.raises(MemoryConflictError):
        write(persistence, make_record(revision=3))

    write(persistence, make_record(revision=2, content="Updated observation"))
    stored = persistence.memory_reader.get(
        engagement_id=EngagementId("eng-1"), memory_id=MemoryId("mem-1")
    )
    assert stored is not None
    assert stored.revision == 2
    assert stored.content == "Updated observation"


def test_engagements_cannot_read_each_other(tmp_path: Path) -> None:
    persistence = initialize_persistence(settings_for(tmp_path))
    write(
        persistence,
        make_record(engagement="eng-1", memory_id="shared-id", content="alpha"),
        make_record(engagement="eng-2", memory_id="shared-id", content="beta"),
    )

    assert persistence.memory_reader.get(
        engagement_id=EngagementId("eng-1"), memory_id=MemoryId("shared-id")
    ) == make_record(engagement="eng-1", memory_id="shared-id", content="alpha")
    assert (
        persistence.memory_reader.get(
            engagement_id=EngagementId("eng-3"), memory_id=MemoryId("shared-id")
        )
        is None
    )

    first = persistence.memory_reader.search(MemoryQuery(engagement_id=EngagementId("eng-1")))
    second = persistence.memory_reader.search(MemoryQuery(engagement_id=EngagementId("eng-2")))

    assert [record.content for record in first] == ["alpha"]
    assert [record.content for record in second] == ["beta"]


def test_search_filters_by_kind_and_text(tmp_path: Path) -> None:
    persistence = initialize_persistence(settings_for(tmp_path))
    write(
        persistence,
        make_record(memory_id="a", content="Login form posts to /session"),
        make_record(memory_id="b", content="Maybe IDOR on /api/users", kind=MemoryKind.HYPOTHESIS),
    )

    by_text = persistence.memory_reader.search(
        MemoryQuery(engagement_id=EngagementId("eng-1"), text="LOGIN")
    )
    by_kind = persistence.memory_reader.search(
        MemoryQuery(engagement_id=EngagementId("eng-1"), kinds=(MemoryKind.HYPOTHESIS,))
    )
    limited = persistence.memory_reader.search(
        MemoryQuery(engagement_id=EngagementId("eng-1"), limit=1)
    )

    assert [record.memory_id for record in by_text] == [MemoryId("a")]
    assert [record.memory_id for record in by_kind] == [MemoryId("b")]
    assert len(limited) == 1


def test_newer_schema_is_rejected_instead_of_downgraded(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    persistence = initialize_persistence(settings)
    connection = persistence.database.connect()
    try:
        connection.execute(
            "INSERT INTO schema_migrations (version, name, checksum) VALUES (99, 'future', 'x')"
        )
    finally:
        connection.close()

    with pytest.raises(MigrationError):
        initialize_persistence(settings)
