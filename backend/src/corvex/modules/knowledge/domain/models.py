"""Minimal skill descriptions and versioned content, independent of storage and models."""

from dataclasses import dataclass
from typing import NewType

SkillId = NewType("SkillId", str)
SkillVersion = NewType("SkillVersion", str)


@dataclass(frozen=True, slots=True)
class SkillSummary:
    """Small catalog entry suitable for selecting skills without loading their content."""

    skill_id: SkillId
    version: SkillVersion
    name: str
    description: str


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    """Instructions for an exact skill version; capabilities are requirements, not grants."""

    summary: SkillSummary
    instructions: str
    required_capabilities: tuple[str, ...] = ()
