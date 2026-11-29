"""SQLite memory persistence. Writes require an explicitly committed unit of work."""

import json
import sqlite3
from datetime import UTC, datetime
from types import TracebackType
from typing import Self

from corvex.infrastructure.sqlite.database import Migration, SQLiteDatabase
from corvex.modules.memory.application.ports.store import (
    MemoryConflictError,
    MemoryRepository,
)
from corvex.modules.memory.domain.models import (
    MemoryId,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    MemorySource,
)
from corvex.shared.identifiers import EngagementId, EvidenceId, TaskId

MEMORY_MIGRATION = Migration(
    version=1,
    name="create_memory_records",
    statements=(
        "CREATE TABLE memory_records ("
        "engagement_id TEXT NOT NULL CHECK (length(engagement_id) > 0), "
        "memory_id TEXT NOT NULL CHECK (length(memory_id) > 0), "
        "revision INTEGER NOT NULL CHECK (revision > 0), "
        "kind TEXT NOT NULL CHECK (kind IN "
        "('observation', 'hypothesis', 'question', 'decision', 'task_summary')), "
        "content TEXT NOT NULL, author TEXT NOT NULL, evidence_ids TEXT NOT NULL, "
        "task_id TEXT, recorded_at TEXT NOT NULL, "
        "PRIMARY KEY (engagement_id, memory_id, revision))",
        "CREATE INDEX memory_records_by_engagement "
        "ON memory_records (engagement_id, recorded_at DESC)",
    ),
)


def _decode_record(row: sqlite3.Row) -> MemoryRecord:
    references = json.loads(row["evidence_ids"])
    if not isinstance(references, list) or any(not isinstance(item, str) for item in references):
        raise ValueError("Stored evidence references are invalid")
    task_id = None if row["task_id"] is None else TaskId(row["task_id"])
    return MemoryRecord(
        memory_id=MemoryId(row["memory_id"]),
        engagement_id=EngagementId(row["engagement_id"]),
        kind=MemoryKind(row["kind"]),
        content=row["content"],
        source=MemorySource(
            author=row["author"],
            evidence_ids=tuple(EvidenceId(item) for item in references),
            task_id=task_id,
        ),
        recorded_at=datetime.fromisoformat(row["recorded_at"]),
        revision=row["revision"],
    )


class SQLiteMemoryRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def get(self, *, engagement_id: EngagementId, memory_id: MemoryId) -> MemoryRecord | None:
        row = self._connection.execute(
            "SELECT * FROM memory_records WHERE engagement_id = ? AND memory_id = ? "
            "ORDER BY revision DESC LIMIT 1",
            (engagement_id, memory_id),
        ).fetchone()
        return None if row is None else _decode_record(row)

    def search(self, query: MemoryQuery) -> tuple[MemoryRecord, ...]:
        conditions = [
            "m.engagement_id = ?",
            "NOT EXISTS (SELECT 1 FROM memory_records newer "
            "WHERE newer.engagement_id = m.engagement_id AND newer.memory_id = m.memory_id "
            "AND newer.revision > m.revision)",
        ]
        parameters: list[str | int] = [query.engagement_id]
        if query.kinds:
            placeholders = ", ".join("?" for _ in query.kinds)
            conditions.append(f"m.kind IN ({placeholders})")
            parameters.extend(kind.value for kind in query.kinds)
        if query.text:
            conditions.append("instr(lower(m.content), lower(?)) > 0")
            parameters.append(query.text)
        parameters.append(query.limit)
        sql = (
            "SELECT m.* FROM memory_records m WHERE "
            + " AND ".join(conditions)
            + " ORDER BY m.recorded_at DESC, m.memory_id ASC LIMIT ?"
        )
        return tuple(_decode_record(row) for row in self._connection.execute(sql, parameters))

    def record(self, entry: MemoryRecord) -> None:
        if not self._connection.in_transaction:
            raise RuntimeError("Memory writes require an active unit of work")
        latest = self.get(engagement_id=entry.engagement_id, memory_id=entry.memory_id)
        expected_revision = 1 if latest is None else latest.revision + 1
        if entry.revision != expected_revision:
            raise MemoryConflictError("Memory revision must follow the latest stored revision")
        self._connection.execute(
            "INSERT INTO memory_records "
            "(engagement_id, memory_id, revision, kind, content, author, evidence_ids, "
            "task_id, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                entry.engagement_id,
                entry.memory_id,
                entry.revision,
                entry.kind.value,
                entry.content,
                entry.source.author,
                json.dumps(entry.source.evidence_ids),
                entry.source.task_id,
                entry.recorded_at.astimezone(UTC).isoformat(),
            ),
        )


class SQLiteMemoryUnitOfWork:
    def __init__(self, database: SQLiteDatabase, *, read_only: bool = False) -> None:
        self._database = database
        self._read_only = read_only
        self._connection: sqlite3.Connection | None = None
        self._repository: MemoryRepository | None = None

    def __enter__(self) -> Self:
        if self._connection is not None:
            raise RuntimeError("Unit of work is already open")
        connection = self._database.connect(read_only=self._read_only)
        try:
            connection.execute("BEGIN" if self._read_only else "BEGIN IMMEDIATE")
        except BaseException:
            connection.close()
            raise
        self._connection = connection
        self._repository = SQLiteMemoryRepository(connection)
        return self

    @property
    def repository(self) -> MemoryRepository:
        if self._connection is None or not self._connection.in_transaction:
            raise RuntimeError("Repository requires an active unit of work")
        if self._repository is None:
            raise RuntimeError("Repository is not initialized")
        return self._repository

    def commit(self) -> None:
        if self._connection is None or not self._connection.in_transaction:
            raise RuntimeError("No active transaction to commit")
        self._connection.commit()

    def rollback(self) -> None:
        if self._connection is None:
            raise RuntimeError("Unit of work is not open")
        self._connection.rollback()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        connection = self._connection
        if connection is None:
            return
        try:
            connection.rollback()
        finally:
            connection.close()
            self._connection = None
            self._repository = None


class SQLiteMemoryReader:
    """Open a short read-only transaction per call rather than sharing connections."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def get(self, *, engagement_id: EngagementId, memory_id: MemoryId) -> MemoryRecord | None:
        with SQLiteMemoryUnitOfWork(self._database, read_only=True) as unit_of_work:
            return unit_of_work.repository.get(engagement_id=engagement_id, memory_id=memory_id)

    def search(self, query: MemoryQuery) -> tuple[MemoryRecord, ...]:
        with SQLiteMemoryUnitOfWork(self._database, read_only=True) as unit_of_work:
            return unit_of_work.repository.search(query)
