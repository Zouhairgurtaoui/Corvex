"""Engagement persistence and workspace selection, separate from execution authority."""

import sqlite3
from datetime import UTC, datetime

from corvex.infrastructure.sqlite.database import Migration
from corvex.infrastructure.sqlite.transaction import SQLiteTransaction
from corvex.modules.engagements.adapters.outbound.policy_sqlite import SQLitePolicyRepository
from corvex.modules.engagements.application.ports.policy import PolicyRepository
from corvex.modules.engagements.application.ports.store import (
    EngagementConflictError,
    EngagementRepository,
)
from corvex.modules.engagements.domain.models import Engagement
from corvex.shared.identifiers import EngagementId

ENGAGEMENT_MIGRATION = Migration(
    version=2,
    name="create_engagements",
    statements=(
        "CREATE TABLE engagements ("
        "engagement_id TEXT PRIMARY KEY NOT NULL CHECK (length(engagement_id) > 0), "
        "name TEXT NOT NULL CHECK (length(trim(name)) > 0), "
        "target TEXT NOT NULL CHECK (length(trim(target)) > 0), description TEXT NOT NULL, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL, "
        "revision INTEGER NOT NULL CHECK (revision > 0), archived_at TEXT)",
        "CREATE TABLE workspace_selection (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), "
        "engagement_id TEXT NOT NULL REFERENCES engagements(engagement_id) ON DELETE CASCADE)",
    ),
)


def _decode(row: sqlite3.Row) -> Engagement:
    return Engagement(
        engagement_id=EngagementId(row["engagement_id"]),
        name=row["name"],
        target=row["target"],
        description=row["description"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        revision=row["revision"],
        archived_at=(
            None if row["archived_at"] is None else datetime.fromisoformat(row["archived_at"])
        ),
    )


class SQLiteEngagementRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def get(self, engagement_id: EngagementId) -> Engagement | None:
        row = self._connection.execute(
            "SELECT * FROM engagements WHERE engagement_id = ?", (engagement_id,)
        ).fetchone()
        return None if row is None else _decode(row)

    def list(self, *, include_archived: bool, limit: int, offset: int) -> tuple[Engagement, ...]:
        rows = self._connection.execute(
            "SELECT * FROM engagements WHERE (? OR archived_at IS NULL) "
            "ORDER BY created_at DESC, engagement_id ASC LIMIT ? OFFSET ?",
            (include_archived, limit, offset),
        )
        return tuple(_decode(row) for row in rows)

    def add(self, engagement: Engagement) -> None:
        self._connection.execute(
            "INSERT INTO engagements (engagement_id, name, target, description, created_at, "
            "updated_at, revision, archived_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                engagement.engagement_id,
                engagement.name,
                engagement.target,
                engagement.description,
                engagement.created_at.astimezone(UTC).isoformat(),
                engagement.updated_at.astimezone(UTC).isoformat(),
                engagement.revision,
                None if engagement.archived_at is None else engagement.archived_at.isoformat(),
            ),
        )

    def save(self, engagement: Engagement, *, expected_revision: int) -> None:
        archived_at = (
            None
            if engagement.archived_at is None
            else engagement.archived_at.astimezone(UTC).isoformat()
        )
        cursor = self._connection.execute(
            "UPDATE engagements SET name = ?, description = ?, updated_at = ?, revision = ?, "
            "archived_at = ? WHERE engagement_id = ? AND revision = ? AND archived_at IS NULL",
            (
                engagement.name,
                engagement.description,
                engagement.updated_at.astimezone(UTC).isoformat(),
                engagement.revision,
                archived_at,
                engagement.engagement_id,
                expected_revision,
            ),
        )
        if cursor.rowcount != 1:
            raise EngagementConflictError("Engagement changed before it could be saved")
        if engagement.archived_at is not None:
            self._connection.execute(
                "DELETE FROM workspace_selection WHERE engagement_id = ?",
                (engagement.engagement_id,),
            )

    def select(self, engagement_id: EngagementId) -> None:
        self._connection.execute(
            "INSERT INTO workspace_selection (singleton, engagement_id) VALUES (1, ?) "
            "ON CONFLICT(singleton) DO UPDATE SET engagement_id = excluded.engagement_id",
            (engagement_id,),
        )

    def current(self) -> Engagement | None:
        row = self._connection.execute(
            "SELECT e.* FROM engagements e JOIN workspace_selection s "
            "ON s.engagement_id = e.engagement_id WHERE s.singleton = 1 AND e.archived_at IS NULL"
        ).fetchone()
        return None if row is None else _decode(row)


class SQLiteEngagementUnitOfWork(SQLiteTransaction):
    @property
    def repository(self) -> EngagementRepository:
        return SQLiteEngagementRepository(self.connection)

    @property
    def policies(self) -> PolicyRepository:
        return SQLitePolicyRepository(self.connection)
