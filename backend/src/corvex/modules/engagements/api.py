"""Public engagement lifecycle contracts; selection is not execution permission."""

from corvex.modules.engagements.application.ports.store import (
    EngagementConflictError,
    EngagementRepository,
    EngagementUnitOfWork,
    EngagementUnitOfWorkFactory,
)
from corvex.modules.engagements.application.use_cases.lifecycle import EngagementService
from corvex.modules.engagements.application.use_cases.policy import PolicyService
from corvex.modules.engagements.domain.models import Engagement, EngagementArchivedError
from corvex.modules.engagements.domain.policy import (
    EngagementPolicy,
    ExecutionMode,
    PolicyStaleError,
)
from corvex.modules.engagements.domain.scope import (
    DiscoveryMethod,
    ResourceRequest,
    ScopeDecision,
    ScopeEvaluation,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
    evaluate_scope,
)

__all__ = [
    "DiscoveryMethod",
    "Engagement",
    "EngagementArchivedError",
    "EngagementConflictError",
    "EngagementPolicy",
    "EngagementRepository",
    "EngagementService",
    "EngagementUnitOfWork",
    "EngagementUnitOfWorkFactory",
    "ExecutionMode",
    "PolicyService",
    "PolicyStaleError",
    "ResourceRequest",
    "ScopeDecision",
    "ScopeEvaluation",
    "ScopePolicy",
    "ScopeRule",
    "ScopeTargetType",
    "evaluate_scope",
]
