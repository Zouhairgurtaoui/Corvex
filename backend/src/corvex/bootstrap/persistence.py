"""Create persistent resources explicitly at application startup, never during import."""

from dataclasses import dataclass

from corvex.bootstrap.settings import AppSettings
from corvex.infrastructure.sqlite.database import SQLiteDatabase
from corvex.modules.memory.adapters.outbound.sqlite import (
    MEMORY_MIGRATION,
    SQLiteMemoryReader,
    SQLiteMemoryUnitOfWork,
)
from corvex.modules.memory.api import MemoryReader, MemoryUnitOfWork


@dataclass(frozen=True, slots=True)
class Persistence:
    database: SQLiteDatabase
    memory_reader: MemoryReader

    def memory_unit_of_work(self) -> MemoryUnitOfWork:
        """Create a transaction boundary, not an authorization bypass for agent writes."""
        return SQLiteMemoryUnitOfWork(self.database)


def open_persistence(settings: AppSettings) -> Persistence:
    """Wire access to existing storage without creating files or applying migrations."""
    database = SQLiteDatabase(path=settings.database_path)
    return Persistence(database=database, memory_reader=SQLiteMemoryReader(database))


def initialize_persistence(settings: AppSettings) -> Persistence:
    """Initialize/migrate storage and supply a reader for build_application injection."""
    persistence = open_persistence(settings)
    persistence.database.initialize((MEMORY_MIGRATION,))
    return persistence
