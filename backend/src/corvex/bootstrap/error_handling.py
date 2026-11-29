"""Translate implementation errors to stable public codes and safe messages."""

import sqlite3

from corvex.bootstrap.settings import ConfigurationError
from corvex.infrastructure.sqlite.database import MigrationError
from corvex.modules.engagements.api import EngagementArchivedError, EngagementConflictError
from corvex.modules.memory.api import MemoryConflictError
from corvex.shared.errors import (
    EngagementNotFoundError,
    ErrorCode,
    ErrorResponse,
    ResourceNotFoundError,
)


def describe_error(error: Exception, *, correlation_id: str) -> ErrorResponse:
    """Do not stringify exceptions: their messages may contain credentials or payloads."""
    if isinstance(error, ConfigurationError):
        code = ErrorCode.CONFIGURATION
        message = "Invalid application configuration. Review the CORVEX_* environment settings."
    elif isinstance(error, MigrationError):
        code = ErrorCode.MIGRATION
        message = "Database migration failed. Review schema compatibility and migration history."
    elif isinstance(error, MemoryConflictError):
        code = ErrorCode.MEMORY_CONFLICT
        message = "Memory revision conflicts with stored history. Reload before updating."
    elif isinstance(error, EngagementConflictError):
        code = ErrorCode.ENGAGEMENT_CONFLICT
        message = "Engagement changed. Reload it and use its latest revision."
    elif isinstance(error, EngagementArchivedError):
        code = ErrorCode.ENGAGEMENT_ARCHIVED
        message = "Archived engagements cannot be selected or updated."
    elif isinstance(error, EngagementNotFoundError):
        code = ErrorCode.NOT_FOUND
        message = "The requested engagement was not found."
    elif isinstance(error, ResourceNotFoundError):
        code = ErrorCode.NOT_FOUND
        message = "The requested resource was not found in the selected engagement."
    elif isinstance(error, sqlite3.Error):
        code = ErrorCode.DATABASE
        message = (
            "Database operation failed. Review storage permissions and run db migrate if needed."
        )
    elif isinstance(error, OSError):
        code = ErrorCode.IO
        message = "A local resource could not be accessed. Review paths and permissions."
    elif isinstance(error, ValueError):
        code = ErrorCode.INVALID_DATA
        message = "Input or stored data is invalid. Review the requested operation."
    else:
        code = ErrorCode.INTERNAL
        message = "An unexpected application error occurred. Reference the correlation ID."
    return ErrorResponse(code=code, message=message, correlation_id=correlation_id)
