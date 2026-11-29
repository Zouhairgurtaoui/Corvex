"""Engagement lifecycle service: injected clock, revision checks, isolation."""

from datetime import UTC, datetime

import pytest

from corvex.modules.engagements.application.ports.store import EngagementConflictError
from corvex.modules.engagements.application.use_cases.lifecycle import EngagementService
from corvex.modules.engagements.domain.models import Engagement, EngagementArchivedError
from corvex.shared.errors import EngagementNotFoundError
from corvex.shared.identifiers import EngagementId


class FakeRepo:
    def __init__(self) -> None:
        self.records: dict[EngagementId, Engagement] = {}
        self.selected: EngagementId | None = None

    def get(self, engagement_id: EngagementId) -> Engagement | None:
        return self.records.get(engagement_id)

    def list(self, *, include_archived: bool, limit: int, offset: int) -> tuple[Engagement, ...]:
        rows = [e for e in self.records.values() if include_archived or e.archived_at is None]
        return tuple(rows[offset : offset + limit])

    def add(self, engagement: Engagement) -> None:
        self.records[engagement.engagement_id] = engagement

    def save(self, engagement: Engagement, *, expected_revision: int) -> None:
        current = self.records[engagement.engagement_id]
        if current.revision != expected_revision:
            raise EngagementConflictError("stale")
        self.records[engagement.engagement_id] = engagement
        if engagement.archived_at is not None and self.selected == engagement.engagement_id:
            self.selected = None

    def select(self, engagement_id: EngagementId) -> None:
        self.selected = engagement_id

    def current(self) -> Engagement | None:
        return None if self.selected is None else self.records.get(self.selected)


class FakeUow:
    def __init__(self, repo: FakeRepo) -> None:
        self.repo = repo
        self.committed = False

    def __enter__(self) -> "FakeUow":
        return self

    @property
    def repository(self) -> FakeRepo:
        return self.repo

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        return None

    def __exit__(self, *_: object) -> None:
        return None


def make_service() -> tuple[EngagementService, FakeRepo]:
    repo = FakeRepo()
    ticks = iter(
        [
            datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
            datetime(2026, 11, 29, 12, 1, tzinfo=UTC),
            datetime(2026, 11, 29, 12, 2, tzinfo=UTC),
        ]
    )
    ids = iter([EngagementId("eng-1"), EngagementId("eng-2")])
    service = EngagementService(
        unit_of_work_factory=lambda read_only=False: FakeUow(repo),
        clock=lambda: next(ticks),
        id_factory=lambda: next(ids),
    )
    return service, repo


def test_create_list_select_and_current() -> None:
    service, _ = make_service()
    created = service.create(name="Lab", target="https://lab.test", description="d")

    assert created.engagement_id == EngagementId("eng-1")
    assert service.list() == (created,)
    assert service.select(created.engagement_id) == created
    assert service.current() == created


def test_get_missing_raises_not_found() -> None:
    service, _ = make_service()
    with pytest.raises(EngagementNotFoundError):
        service.get(EngagementId("missing"))


def test_update_requires_expected_revision() -> None:
    service, _ = make_service()
    created = service.create(name="Lab", target="https://lab.test")
    with pytest.raises(EngagementConflictError):
        service.update(created.engagement_id, expected_revision=99, name="x")
    updated = service.update(created.engagement_id, expected_revision=1, name="Renamed")
    assert updated.revision == 2
    assert updated.name == "Renamed"


def test_archive_hides_from_default_list_and_clears_current() -> None:
    service, _ = make_service()
    created = service.create(name="Lab", target="https://lab.test")
    service.select(created.engagement_id)

    archived = service.archive(created.engagement_id, expected_revision=1)

    assert archived.archived_at is not None
    assert service.list() == ()
    assert service.list(include_archived=True) == (archived,)
    assert service.current() is None
    with pytest.raises(EngagementArchivedError):
        service.select(created.engagement_id)
