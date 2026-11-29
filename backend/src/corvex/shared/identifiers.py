"""Identifiers shared by module contracts; these carry no infrastructure behavior."""

from typing import NewType

EngagementId = NewType("EngagementId", str)
EvidenceId = NewType("EvidenceId", str)
TaskId = NewType("TaskId", str)
