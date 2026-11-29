"""Scoped memory ports; implementations must enforce ownership, not just accept IDs."""

from types import TracebackType
from typing import Protocol, Self

from corvex.modules.memory.domain.models import MemoryId, MemoryQuery, MemoryRecord
from corvex.shared.identifiers import EngagementId


class MemoryReader(Protocol):
    def get(self, *, engagement_id: EngagementId, memory_id: MemoryId) -> MemoryRecord | None:
        """Return only a record belonging to this engagement, or None."""
        ...

    def search(self, query: MemoryQuery) -> tuple[MemoryRecord, ...]:
        """Search within query.engagement_id, respecting its filters and limit."""
        ...


class MemoryWriter(Protocol):
    def record(self, entry: MemoryRecord) -> None:
        """Append a record revision; conflicting IDs/revisions must not overwrite history.

        This port does not grant permission to write to an engagement. Application
        services must authorize the caller before invoking an adapter.
        """
        ...

class MemoryConflictError(ValueError):
    """A proposed record revision conflicts with persisted memory history."""


class MemoryRepository(MemoryReader, MemoryWriter, Protocol):
    """Read/write capabilities within an application-owned transaction."""


class MemoryUnitOfWork(Protocol):
    """Explicit commit; leaving the context without commit rolls changes back."""

    @property
    def repository(self) -> MemoryRepository:
        ...

    def __enter__(self) -> Self:
        ...

    def commit(self) -> None:
        ...

    def rollback(self) -> None:
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        ...
