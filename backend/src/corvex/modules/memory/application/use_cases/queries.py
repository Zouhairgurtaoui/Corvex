"""Explicitly scoped memory reads; no ambient or globally selected engagement."""

from dataclasses import dataclass

from corvex.modules.memory.application.ports.store import MemoryReader
from corvex.modules.memory.domain.models import MemoryId, MemoryQuery, MemoryRecord
from corvex.shared.identifiers import EngagementId


@dataclass(frozen=True, slots=True)
class GetMemory:
    reader: MemoryReader

    def execute(self, *, engagement_id: EngagementId, memory_id: MemoryId) -> MemoryRecord | None:
        return self.reader.get(engagement_id=engagement_id, memory_id=memory_id)


@dataclass(frozen=True, slots=True)
class SearchMemory:
    reader: MemoryReader

    def execute(self, query: MemoryQuery) -> tuple[MemoryRecord, ...]:
        return self.reader.search(query)
