"""Engagement lifecycle operations with injected transactions, clock, and ID generation."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from corvex.modules.engagements.application.ports.store import (
    EngagementConflictError,
    EngagementUnitOfWorkFactory,
)
from corvex.modules.engagements.domain.models import Engagement
from corvex.shared.errors import EngagementNotFoundError
from corvex.shared.identifiers import EngagementId


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> EngagementId:
    return EngagementId(uuid4().hex)


def _require_revision(engagement: Engagement, expected_revision: int) -> None:
    if expected_revision != engagement.revision:
        raise EngagementConflictError("Engagement revision is stale")


@dataclass(frozen=True, slots=True)
class EngagementService:
    unit_of_work_factory: EngagementUnitOfWorkFactory
    clock: Callable[[], datetime] = _utc_now
    id_factory: Callable[[], EngagementId] = _new_id

    def create(self, *, name: str, target: str, description: str = "") -> Engagement:
        now = self.clock()
        engagement = Engagement(
            engagement_id=self.id_factory(),
            name=name.strip(),
            target=target.strip(),
            description=description,
            created_at=now,
            updated_at=now,
        )
        with self.unit_of_work_factory() as transaction:
            transaction.repository.add(engagement)
            transaction.commit()
        return engagement

    def get(self, engagement_id: EngagementId) -> Engagement:
        with self.unit_of_work_factory(read_only=True) as transaction:
            engagement = transaction.repository.get(engagement_id)
            if engagement is None:
                raise EngagementNotFoundError("Engagement not found")
            return engagement

    def list(
        self, *, include_archived: bool = False, limit: int = 50, offset: int = 0
    ) -> tuple[Engagement, ...]:
        if limit < 1 or offset < 0:
            raise ValueError("Limit must be positive and offset must not be negative")
        with self.unit_of_work_factory(read_only=True) as transaction:
            return transaction.repository.list(
                include_archived=include_archived, limit=limit, offset=offset
            )

    def select(self, engagement_id: EngagementId) -> Engagement:
        with self.unit_of_work_factory() as transaction:
            engagement = transaction.repository.get(engagement_id)
            if engagement is None:
                raise EngagementNotFoundError("Engagement not found")
            engagement.require_active()
            transaction.repository.select(engagement_id)
            transaction.commit()
            return engagement

    def current(self) -> Engagement | None:
        with self.unit_of_work_factory(read_only=True) as transaction:
            return transaction.repository.current()

    def update(
        self,
        engagement_id: EngagementId,
        *,
        expected_revision: int,
        name: str | None = None,
        description: str | None = None,
    ) -> Engagement:
        with self.unit_of_work_factory() as transaction:
            engagement = transaction.repository.get(engagement_id)
            if engagement is None:
                raise EngagementNotFoundError("Engagement not found")
            _require_revision(engagement, expected_revision)
            updated = engagement.update(at=self.clock(), name=name, description=description)
            transaction.repository.save(updated, expected_revision=expected_revision)
            transaction.commit()
            return updated

    def archive(self, engagement_id: EngagementId, *, expected_revision: int) -> Engagement:
        with self.unit_of_work_factory() as transaction:
            engagement = transaction.repository.get(engagement_id)
            if engagement is None:
                raise EngagementNotFoundError("Engagement not found")
            _require_revision(engagement, expected_revision)
            archived = engagement.archive(at=self.clock())
            if archived is not engagement:
                transaction.repository.save(archived, expected_revision=expected_revision)
            transaction.commit()
            return archived
