"""SQLite engagement persistence, selection, and ownership integration."""

from datetime import UTC, datetime

import pytest

from corvex.bootstrap.persistence import initialize_persistence
from corvex.bootstrap.settings import AppSettings
from corvex.modules.engagements.api import (
    EngagementArchivedError,
    EngagementConflictError,
)
from corvex.modules.memory.api import MemoryId, MemoryKind, MemoryRecord, MemorySource
from corvex.shared.errors import EngagementNotFoundError
from corvex.shared.identifiers import EngagementId


def settings_for(tmp_path) -> AppSettings:  # type: ignore[no-untyped-def]
    return AppSettings(data_directory=tmp_path / "data", skills_directory=tmp_path / "skills")


def test_create_select_update_archive_and_restart(tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings = settings_for(tmp_path)
    persistence = initialize_persistence(settings)
    svc = persistence.engagements

    created = svc.create(name="Acme", target="https://acme.test", description="lab")
    assert created.revision == 1
    assert svc.get(created.engagement_id) == created

    selected = svc.select(created.engagement_id)
    assert selected.engagement_id == created.engagement_id
    assert svc.current() is not None

    updated = svc.update(created.engagement_id, expected_revision=1, name="Acme v2")
    assert updated.revision == 2
    assert svc.get(created.engagement_id).name == "Acme v2"

    archived = svc.archive(created.engagement_id, expected_revision=2)
    assert archived.archived_at is not None
    assert svc.list() == ()
    assert len(svc.list(include_archived=True)) == 1
    assert svc.current() is None

    # restart
    reopened = initialize_persistence(settings).engagements
    assert reopened.get(created.engagement_id).archived_at is not None


def test_stale_revision_and_archived_rules(tmp_path) -> None:  # type: ignore[no-untyped-def]
    svc = initialize_persistence(settings_for(tmp_path)).engagements
    created = svc.create(name="A", target="t")
    with pytest.raises(EngagementConflictError):
        svc.update(created.engagement_id, expected_revision=99, name="x")
    svc.archive(created.engagement_id, expected_revision=1)
    with pytest.raises(EngagementArchivedError):
        svc.select(created.engagement_id)
    with pytest.raises(EngagementNotFoundError):
        svc.get(EngagementId("missing"))


def test_memory_records_are_engagement_scoped(tmp_path) -> None:  # type: ignore[no-untyped-def]
    persistence = initialize_persistence(settings_for(tmp_path))
    e1 = persistence.engagements.create(name="E1", target="t1")
    e2 = persistence.engagements.create(name="E2", target="t2")
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)

    def rec(eid: EngagementId, mid: str, content: str) -> MemoryRecord:
        return MemoryRecord(
            memory_id=MemoryId(mid),
            engagement_id=eid,
            kind=MemoryKind.OBSERVATION,
            content=content,
            source=MemorySource(author="tester"),
            recorded_at=now,
        )

    with persistence.memory_unit_of_work() as uow:
        uow.repository.record(rec(e1.engagement_id, "m1", "alpha"))
        uow.repository.record(rec(e2.engagement_id, "m2", "beta"))
        uow.commit()

    assert (
        persistence.memory_reader.get(engagement_id=e1.engagement_id, memory_id=MemoryId("m2"))
        is None
    )
    assert (
        persistence.memory_reader.get(engagement_id=e2.engagement_id, memory_id=MemoryId("m1"))
        is None
    )
    assert (
        persistence.memory_reader.get(engagement_id=e1.engagement_id, memory_id=MemoryId("m1"))
        is not None
    )
