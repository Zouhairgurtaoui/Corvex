"""Explicit SQLite initialization and atomic, checksummed forward migrations."""

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path


class MigrationError(RuntimeError):
    """The stored schema cannot be safely migrated by this application version."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    statements: tuple[str, ...]

    @property
    def checksum(self) -> str:
        content = json.dumps((self.version, self.name, self.statements)).encode("utf-8")
        return hashlib.sha256(content).hexdigest()


@dataclass(frozen=True, slots=True)
class SQLiteDatabase:
    path: Path
    timeout_seconds: float = 5.0

    def __post_init__(self) -> None:
        if not self.path.is_absolute():
            raise ValueError("Database path must be absolute")
        if not 0 < self.timeout_seconds < float("inf"):
            raise ValueError("Database timeout must be positive and finite")

    def _open(self, *, mode: str) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path.as_uri() + f"?mode={mode}",
            uri=True,
            timeout=self.timeout_seconds,
            isolation_level=None,
        )
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA synchronous = FULL")
            return connection
        except BaseException:
            connection.close()
            raise

    def connect(self, *, read_only: bool = False) -> sqlite3.Connection:
        """Open an existing database. The caller owns closing this connection."""
        return self._open(mode="ro" if read_only else "rw")

    def initialize(self, migrations: tuple[Migration, ...]) -> None:
        """Create storage explicitly and apply the entire pending migration batch atomically."""
        versions = tuple(migration.version for migration in migrations)
        if versions != tuple(range(1, len(migrations) + 1)):
            raise MigrationError("Migrations must have contiguous versions starting at 1")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = self._open(mode="rwc")
        try:
            mode = connection.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise MigrationError("Database does not support the required WAL journal mode")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, "
                "applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')))"
            )
            applied = connection.execute(
                "SELECT version, name, checksum FROM schema_migrations ORDER BY version"
            ).fetchall()
            if len(applied) > len(migrations):
                raise MigrationError("Database schema is newer than this application")
            for row, migration in zip(applied, migrations, strict=False):
                identity = (row["version"], row["name"], row["checksum"])
                expected = (migration.version, migration.name, migration.checksum)
                if identity != expected:
                    raise MigrationError("Applied migration history has changed or is unsupported")
            for migration in migrations[len(applied) :]:
                for statement in migration.statements:
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name, checksum) VALUES (?, ?, ?)",
                    (migration.version, migration.name, migration.checksum),
                )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
