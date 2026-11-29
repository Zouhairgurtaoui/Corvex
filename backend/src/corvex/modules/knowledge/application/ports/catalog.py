"""Outbound ports implemented by future skill storage adapters."""

from typing import Protocol

from corvex.modules.knowledge.domain.models import (
    SkillDefinition,
    SkillId,
    SkillSummary,
    SkillVersion,
)


class SkillCatalog(Protocol):
    def list_skills(self) -> tuple[SkillSummary, ...]:
        """List available versioned summaries without loading full instructions."""
        ...


class SkillLoader(Protocol):
    def load(self, *, skill_id: SkillId, version: SkillVersion) -> SkillDefinition | None:
        """Return the exact requested version, or None; never substitute another version."""
        ...
