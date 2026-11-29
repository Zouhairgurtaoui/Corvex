"""Engagement-scoped knowledge with attributable sources, separate from raw evidence."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import NewType

from corvex.shared.identifiers import EngagementId, EvidenceId, TaskId

MemoryId = NewType("MemoryId", str)


class MemoryKind(StrEnum):
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    QUESTION = "question"
    DECISION = "decision"
    TASK_SUMMARY = "task_summary"


@dataclass(frozen=True, slots=True)
class MemorySource:
    """Attribution and supporting references; a summary is not original evidence."""

    author: str
    evidence_ids: tuple[EvidenceId, ...] = ()
    task_id: TaskId | None = None


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    """An attributable record, never authoritative scope or a credential container."""

    memory_id: MemoryId
    engagement_id: EngagementId
    kind: MemoryKind
    content: str
    source: MemorySource
    recorded_at: datetime
    revision: int = 1

    def __post_init__(self) -> None:
        if self.recorded_at.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone")
        if self.revision < 1:
            raise ValueError("revision must be positive")


@dataclass(frozen=True, slots=True)
class MemoryQuery:
    """An explicit engagement is mandatory; no global-search default is provided."""

    engagement_id: EngagementId
    text: str = ""
    kinds: tuple[MemoryKind, ...] = ()
    limit: int = 20

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise ValueError("limit must be positive")
