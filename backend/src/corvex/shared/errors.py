"""Transport-independent public error descriptions; never include exception payloads."""

from dataclasses import dataclass
from enum import StrEnum


class ErrorCode(StrEnum):
    CONFIGURATION = "configuration_error"
    MIGRATION = "migration_error"
    DATABASE = "database_error"
    MEMORY_CONFLICT = "memory_conflict"
    ENGAGEMENT_CONFLICT = "engagement_conflict"
    ENGAGEMENT_ARCHIVED = "engagement_archived"
    NOT_FOUND = "not_found"
    INVALID_DATA = "invalid_data"
    IO = "io_error"
    CANCELLED = "cancelled"
    INTERNAL = "internal_error"


class EngagementNotFoundError(LookupError):
    """The requested engagement does not exist."""


class ResourceNotFoundError(LookupError):
    """An explicitly requested resource does not exist in the selected engagement."""


@dataclass(frozen=True, slots=True)
class ErrorResponse:
    code: ErrorCode
    message: str
    correlation_id: str
