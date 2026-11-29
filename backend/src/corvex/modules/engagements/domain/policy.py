"""Versioned engagement policy: scope rules, restrictions, and execution mode."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from corvex.modules.engagements.domain.scope import ScopePolicy
from corvex.shared.identifiers import EngagementId


class ExecutionMode(StrEnum):
    ASK = "ask"
    CONFIRM_TASKS = "confirm_tasks"
    RUN_APPROVED_WORK = "run_approved_work"


class PolicyStaleError(ValueError):
    """A policy revision is no longer authoritative for new work."""


@dataclass(frozen=True, slots=True)
class EngagementPolicy:
    engagement_id: EngagementId
    revision: int
    created_at: datetime
    scope: ScopePolicy
    execution_mode: ExecutionMode = ExecutionMode.ASK
    note: str = ""

    def __post_init__(self) -> None:
        if self.revision < 1:
            raise ValueError("Policy revision must be positive")
        if self.created_at.utcoffset() is None:
            raise ValueError("Policy created_at must include a timezone")
