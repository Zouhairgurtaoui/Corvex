"""Engagement repository and transaction contracts, independent of SQLite."""

from types import TracebackType
from typing import Protocol, Self

from corvex.modules.engagements.application.ports.policy import PolicyRepository
from corvex.modules.engagements.domain.models import Engagement
from corvex.shared.identifiers import EngagementId


class EngagementConflictError(ValueError):
    """The engagement changed since the caller read its revision."""


class EngagementRepository(Protocol):
    def get(self, engagement_id: EngagementId) -> Engagement | None: ...

    def list(
        self, *, include_archived: bool, limit: int, offset: int
    ) -> tuple[Engagement, ...]: ...

    def add(self, engagement: Engagement) -> None: ...

    def save(self, engagement: Engagement, *, expected_revision: int) -> None:
        """Use optimistic concurrency; clear selection when archiving in the same transaction."""
        ...

    def select(self, engagement_id: EngagementId) -> None: ...

    def current(self) -> Engagement | None: ...


class EngagementUnitOfWork(Protocol):
    @property
    def repository(self) -> EngagementRepository: ...

    @property
    def policies(self) -> PolicyRepository: ...

    def __enter__(self) -> Self: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...


class EngagementUnitOfWorkFactory(Protocol):
    def __call__(self, *, read_only: bool = False) -> EngagementUnitOfWork: ...
