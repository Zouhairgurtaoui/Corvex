"""Engagement identity and lifecycle; scope matching is implemented separately in G02."""

from dataclasses import dataclass, replace
from datetime import datetime

from corvex.shared.identifiers import EngagementId


class EngagementArchivedError(ValueError):
    """An archived engagement cannot be selected or modified."""


@dataclass(frozen=True, slots=True)
class Engagement:
    engagement_id: EngagementId
    name: str
    target: str
    description: str
    created_at: datetime
    updated_at: datetime
    revision: int = 1
    archived_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.engagement_id.strip() or not self.name.strip() or not self.target.strip():
            raise ValueError("Engagement identity, name, and target must not be empty")
        timestamps: tuple[datetime, ...] = (self.created_at, self.updated_at)
        if self.archived_at is not None:
            timestamps += (self.archived_at,)
        if any(value.utcoffset() is None for value in timestamps):
            raise ValueError("Engagement timestamps must include a timezone")
        if self.revision < 1 or self.updated_at < self.created_at:
            raise ValueError("Invalid engagement revision or timestamps")
        if self.archived_at is not None and self.archived_at < self.created_at:
            raise ValueError("Archive time cannot precede creation")

    def require_active(self) -> None:
        if self.archived_at is not None:
            raise EngagementArchivedError("Engagement is archived")

    def update(
        self, *, at: datetime, name: str | None = None, description: str | None = None
    ) -> "Engagement":
        self.require_active()
        if name is None and description is None:
            raise ValueError("Provide a name or description to update")
        if at < self.updated_at:
            raise ValueError("Update time cannot precede the previous update")
        return replace(
            self,
            name=self.name if name is None else name.strip(),
            description=self.description if description is None else description,
            updated_at=at,
            revision=self.revision + 1,
        )

    def archive(self, *, at: datetime) -> "Engagement":
        if self.archived_at is not None:
            return self
        if at < self.updated_at:
            raise ValueError("Archive time cannot precede the previous update")
        return replace(self, archived_at=at, updated_at=at, revision=self.revision + 1)
