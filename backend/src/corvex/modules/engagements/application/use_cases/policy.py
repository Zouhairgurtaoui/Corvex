"""Versioned policy management. New saves create a new revision; old ones remain readable."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from corvex.modules.engagements.application.ports.store import EngagementUnitOfWorkFactory
from corvex.modules.engagements.domain.policy import EngagementPolicy, ExecutionMode
from corvex.modules.engagements.domain.scope import ScopePolicy
from corvex.shared.errors import EngagementNotFoundError
from corvex.shared.identifiers import EngagementId


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class PolicyService:
    unit_of_work_factory: EngagementUnitOfWorkFactory
    clock: Callable[[], datetime] = _utc_now

    def get_current(self, engagement_id: EngagementId) -> EngagementPolicy | None:
        with self.unit_of_work_factory(read_only=True) as tx:
            if tx.repository.get(engagement_id) is None:
                raise EngagementNotFoundError("Engagement not found")
            return tx.policies.get_current(engagement_id)

    def get_revision(self, engagement_id: EngagementId, revision: int) -> EngagementPolicy | None:
        with self.unit_of_work_factory(read_only=True) as tx:
            if tx.repository.get(engagement_id) is None:
                raise EngagementNotFoundError("Engagement not found")
            return tx.policies.get_revision(engagement_id, revision)

    def set_policy(
        self,
        engagement_id: EngagementId,
        *,
        scope: ScopePolicy,
        execution_mode: ExecutionMode = ExecutionMode.ASK,
        note: str = "",
    ) -> EngagementPolicy:
        with self.unit_of_work_factory() as tx:
            engagement = tx.repository.get(engagement_id)
            if engagement is None:
                raise EngagementNotFoundError("Engagement not found")
            engagement.require_active()
            current = tx.policies.get_current(engagement_id)
            revision = 1 if current is None else current.revision + 1
            policy = EngagementPolicy(
                engagement_id=engagement_id,
                revision=revision,
                created_at=self.clock(),
                scope=scope,
                execution_mode=execution_mode,
                note=note,
            )
            tx.policies.save(policy)
            tx.commit()
            return policy
