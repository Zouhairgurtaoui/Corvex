"""Composition-root behaviour: injected ports, no I/O, no framework startup."""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from corvex.bootstrap.application import Application, build_application
from corvex.bootstrap.settings import AppSettings
from corvex.modules.engagements.api import Engagement, EngagementConflictError
from corvex.modules.knowledge.api import (
    SkillDefinition,
    SkillId,
    SkillSummary,
    SkillVersion,
)
from corvex.modules.memory.api import (
    MemoryId,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    MemorySource,
)
from corvex.shared.identifiers import EngagementId

SUMMARY = SkillSummary(
    skill_id=SkillId("application-mapping"),
    version=SkillVersion("1.0.0"),
    name="Application mapping",
    description="Map reachable application surface.",
)
DEFINITION = SkillDefinition(summary=SUMMARY, instructions="Enumerate entry points.")
RECORD = MemoryRecord(
    memory_id=MemoryId("mem-1"),
    engagement_id=EngagementId("eng-1"),
    kind=MemoryKind.OBSERVATION,
    content="Login form posts to /session",
    source=MemorySource(author="agent:1"),
    recorded_at=datetime(2026, 11, 29, 9, 0, tzinfo=UTC),
)


class FakeCatalog:
    def list_skills(self) -> tuple[SkillSummary, ...]:
        return (SUMMARY,)


class FakeLoader:
    def load(self, *, skill_id: SkillId, version: SkillVersion) -> SkillDefinition | None:
        if (skill_id, version) == (SUMMARY.skill_id, SUMMARY.version):
            return DEFINITION
        return None


class FakeMemoryReader:
    def __init__(self) -> None:
        self.queries: list[MemoryQuery] = []

    def get(self, *, engagement_id: EngagementId, memory_id: MemoryId) -> MemoryRecord | None:
        if engagement_id == RECORD.engagement_id and memory_id == RECORD.memory_id:
            return RECORD
        return None

    def search(self, query: MemoryQuery) -> tuple[MemoryRecord, ...]:
        self.queries.append(query)
        return (RECORD,)


class FakeEngagementStore:
    def __init__(self) -> None:
        self.records: dict[EngagementId, Engagement] = {}
        self.selected: EngagementId | None = None


class FakeEngagementRepository:
    def __init__(self, store: FakeEngagementStore) -> None:
        self._store = store

    def get(self, engagement_id: EngagementId) -> Engagement | None:
        return self._store.records.get(engagement_id)

    def list(self, *, include_archived: bool, limit: int, offset: int) -> tuple[Engagement, ...]:
        entries = [
            engagement
            for engagement in self._store.records.values()
            if include_archived or engagement.archived_at is None
        ]
        return tuple(entries[offset : offset + limit])

    def add(self, engagement: Engagement) -> None:
        self._store.records[engagement.engagement_id] = engagement

    def save(self, engagement: Engagement, *, expected_revision: int) -> None:
        current = self._store.records.get(engagement.engagement_id)
        if current is None or current.revision != expected_revision:
            raise EngagementConflictError("Stale engagement revision")
        self._store.records[engagement.engagement_id] = engagement
        if engagement.archived_at is not None:
            self._store.selected = None

    def select(self, engagement_id: EngagementId) -> None:
        self._store.selected = engagement_id

    def current(self) -> Engagement | None:
        if self._store.selected is None:
            return None
        return self._store.records.get(self._store.selected)


class FakeEngagementUnitOfWork:
    def __init__(self, store: FakeEngagementStore) -> None:
        self._store = store

    def __enter__(self) -> "FakeEngagementUnitOfWork":
        return self

    @property
    def repository(self) -> FakeEngagementRepository:
        return FakeEngagementRepository(self._store)

    @property
    def policies(self):  # type: ignore[no-untyped-def]
        raise NotImplementedError("Policies not needed in this wiring test")

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def __exit__(self, *_ignored: object) -> None:
        return None


class FakeEngagementUnitOfWorkFactory:
    def __init__(self) -> None:
        self.store = FakeEngagementStore()

    def __call__(self, *, read_only: bool = False) -> FakeEngagementUnitOfWork:
        return FakeEngagementUnitOfWork(self.store)


def test_use_cases_are_usable_with_fake_ports_only(tmp_path: Path) -> None:
    settings = AppSettings(
        data_directory=tmp_path / "data",
        skills_directory=tmp_path / "skills",
    )
    reader = FakeMemoryReader()
    factory = FakeEngagementUnitOfWorkFactory()

    application = build_application(
        settings=settings,
        skill_catalog=FakeCatalog(),
        skill_loader=FakeLoader(),
        memory_reader=reader,
        engagement_unit_of_work_factory=factory,
    )

    assert isinstance(application, Application)
    assert application.settings is settings
    engagement = application.engagements.create(name="Lab", target="https://lab.test")
    assert application.engagements.get(engagement.engagement_id) == engagement
    assert application.engagements.list() == (engagement,)
    application.engagements.select(engagement.engagement_id)
    assert application.engagements.current() == engagement
    assert factory.store.records == {engagement.engagement_id: engagement}
    assert application.list_skills.execute() == (SUMMARY,)
    assert (
        application.load_skill.execute(skill_id=SUMMARY.skill_id, version=SUMMARY.version)
        == DEFINITION
    )
    assert (
        application.load_skill.execute(skill_id=SkillId("missing"), version=SkillVersion("0.0.1"))
        is None
    )
    assert (
        application.get_memory.execute(
            engagement_id=EngagementId("eng-1"), memory_id=MemoryId("mem-1")
        )
        is RECORD
    )
    assert (
        application.get_memory.execute(
            engagement_id=EngagementId("eng-2"), memory_id=MemoryId("mem-1")
        )
        is None
    )
    query = MemoryQuery(engagement_id=EngagementId("eng-1"), text="login")
    assert application.search_memory.execute(query) == (RECORD,)
    assert reader.queries == [query]


def test_wiring_requires_no_web_or_desktop_runtime() -> None:
    """Importing the composition root must not pull storage or a web framework."""
    script = (
        "import sys\n"
        "import corvex.bootstrap.application\n"
        "leaked = sorted(\n"
        "    module\n"
        "    for module in sys.modules\n"
        "    if module.startswith(('corvex.infrastructure', 'fastapi', 'electron'))\n"
        ")\n"
        "raise SystemExit(f'unexpected eager import: {leaked}' if leaked else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "fastapi" not in sys.modules


def test_wiring_creates_no_directories(tmp_path: Path) -> None:
    build_application(
        settings=AppSettings(
            data_directory=tmp_path / "data",
            skills_directory=tmp_path / "skills",
        ),
        skill_catalog=FakeCatalog(),
        skill_loader=FakeLoader(),
        memory_reader=FakeMemoryReader(),
        engagement_unit_of_work_factory=FakeEngagementUnitOfWorkFactory(),
    )

    assert list(tmp_path.iterdir()) == []
