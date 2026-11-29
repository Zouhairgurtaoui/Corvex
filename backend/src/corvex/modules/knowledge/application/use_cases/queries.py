"""Skill read operations with constructor-injected application ports."""

from dataclasses import dataclass

from corvex.modules.knowledge.application.ports.catalog import SkillCatalog, SkillLoader
from corvex.modules.knowledge.domain.models import (
    SkillDefinition,
    SkillId,
    SkillSummary,
    SkillVersion,
)


@dataclass(frozen=True, slots=True)
class ListSkills:
    catalog: SkillCatalog

    def execute(self) -> tuple[SkillSummary, ...]:
        return self.catalog.list_skills()


@dataclass(frozen=True, slots=True)
class LoadSkill:
    loader: SkillLoader

    def execute(self, *, skill_id: SkillId, version: SkillVersion) -> SkillDefinition | None:
        return self.loader.load(skill_id=skill_id, version=version)
