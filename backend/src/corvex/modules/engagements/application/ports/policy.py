"""Authoritative, versioned policy retrieval and persistence."""

from typing import Protocol

from corvex.modules.engagements.domain.policy import EngagementPolicy
from corvex.shared.identifiers import EngagementId


class PolicyRepository(Protocol):
    def get_current(self, engagement_id: EngagementId) -> EngagementPolicy | None: ...

    def get_revision(
        self, engagement_id: EngagementId, revision: int
    ) -> EngagementPolicy | None: ...

    def save(self, policy: EngagementPolicy) -> None: ...
