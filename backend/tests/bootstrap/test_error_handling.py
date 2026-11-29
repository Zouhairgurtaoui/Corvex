"""Public error codes are stable, and exception payloads never reach the user."""

import sqlite3

import pytest

from corvex.bootstrap.error_handling import describe_error
from corvex.bootstrap.settings import ConfigurationError
from corvex.infrastructure.sqlite.database import MigrationError
from corvex.modules.memory.api import MemoryConflictError
from corvex.shared.errors import EngagementNotFoundError, ErrorCode, ResourceNotFoundError


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConfigurationError("bad"), ErrorCode.CONFIGURATION),
        (MigrationError("bad"), ErrorCode.MIGRATION),
        (MemoryConflictError("bad"), ErrorCode.MEMORY_CONFLICT),
        (EngagementNotFoundError("bad"), ErrorCode.NOT_FOUND),
        (ResourceNotFoundError("bad"), ErrorCode.NOT_FOUND),
        (sqlite3.OperationalError("bad"), ErrorCode.DATABASE),
        (OSError("bad"), ErrorCode.IO),
        (ValueError("bad"), ErrorCode.INVALID_DATA),
        (RuntimeError("bad"), ErrorCode.INTERNAL),
    ],
)
def test_errors_map_to_stable_public_codes(error: Exception, expected: ErrorCode) -> None:
    response = describe_error(error, correlation_id="cid-1")

    assert response.code is expected
    assert response.correlation_id == "cid-1"
    assert response.message


def test_exception_payloads_are_never_echoed() -> None:
    secret = "password=hunter2 token=abc123"

    for error in (
        ValueError(secret),
        RuntimeError(secret),
        sqlite3.OperationalError(secret),
        OSError(secret),
    ):
        response = describe_error(error, correlation_id="cid-2")
        assert secret not in response.message
        assert "hunter2" not in response.message


def test_migration_and_configuration_errors_stay_actionable() -> None:
    migration = describe_error(MigrationError("x"), correlation_id="cid-3")
    configuration = describe_error(ConfigurationError("x"), correlation_id="cid-3")

    assert "migration" in migration.message.lower()
    assert "CORVEX_" in configuration.message
