"""Composition root: dependencies enter explicitly, without a global service locator."""

from dataclasses import dataclass

from corvex.bootstrap.settings import AppSettings
from corvex.modules.engagements.api import EngagementService, EngagementUnitOfWorkFactory
from corvex.modules.knowledge.api import ListSkills, LoadSkill, SkillCatalog, SkillLoader
from corvex.modules.memory.api import GetMemory, MemoryReader, SearchMemory


@dataclass(frozen=True, slots=True)
class Application:
    """Composed use cases. Infrastructure lifetimes belong to the calling entry point."""

    settings: AppSettings
    engagements: EngagementService
    list_skills: ListSkills
    load_skill: LoadSkill
    get_memory: GetMemory
    search_memory: SearchMemory


def build_application(
    *,
    settings: AppSettings,
    skill_catalog: SkillCatalog,
    skill_loader: SkillLoader,
    memory_reader: MemoryReader,
    engagement_unit_of_work_factory: EngagementUnitOfWorkFactory,
) -> Application:
    """Wire supplied adapters or fakes; perform no I/O and create no default adapters.

    Read and write capabilities remain separate. Memory writes will be composed
    when their authorization workflow exists, rather than bypassing it here.
    """
    return Application(
        settings=settings,
        engagements=EngagementService(unit_of_work_factory=engagement_unit_of_work_factory),
        list_skills=ListSkills(catalog=skill_catalog),
        load_skill=LoadSkill(loader=skill_loader),
        get_memory=GetMemory(reader=memory_reader),
        search_memory=SearchMemory(reader=memory_reader),
    )
