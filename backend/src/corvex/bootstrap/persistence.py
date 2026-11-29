"""Create persistent resources explicitly at application startup, never during import."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from corvex.bootstrap.settings import AppSettings

if TYPE_CHECKING:
    from corvex.modules.engagements.application.use_cases.policy import PolicyService
from corvex.infrastructure.sqlite.database import SQLiteDatabase
from corvex.modules.engagements.adapters.outbound.policy_sqlite import POLICY_MIGRATION
from corvex.modules.engagements.adapters.outbound.sqlite import (
    ENGAGEMENT_MIGRATION,
    SQLiteEngagementUnitOfWork,
)
from corvex.modules.engagements.api import EngagementService, EngagementUnitOfWork
from corvex.modules.memory.adapters.outbound.ownership_migration import MEMORY_OWNERSHIP_MIGRATION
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

    def engagement_unit_of_work(self, *, read_only: bool = False) -> EngagementUnitOfWork:
        return SQLiteEngagementUnitOfWork(self.database, read_only=read_only)

    @property
    def engagements(self) -> EngagementService:
        return EngagementService(unit_of_work_factory=self.engagement_unit_of_work)

    @property
    def policies(self) -> "PolicyService":
        from corvex.modules.engagements.application.use_cases.policy import PolicyService

        return PolicyService(unit_of_work_factory=self.engagement_unit_of_work)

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
    persistence.database.initialize(
        (MEMORY_MIGRATION, ENGAGEMENT_MIGRATION, MEMORY_OWNERSHIP_MIGRATION, POLICY_MIGRATION)
    )
    return persistence
