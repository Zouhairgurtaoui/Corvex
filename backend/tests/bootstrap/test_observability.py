"""Logging stays structured, allowlisted, and correlated across an operation."""

import json
import logging

from corvex.bootstrap.observability import RedactingJsonFormatter, configure_logging
from corvex.shared.correlation import correlation_scope
from corvex.shared.errors import ErrorCode, ErrorResponse


def format_record(message: str, **extra: object) -> tuple[dict[str, object], str]:
    record = logging.LogRecord(
        name="corvex",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    rendered = RedactingJsonFormatter().format(record)
    return json.loads(rendered), rendered


def test_known_events_are_structured() -> None:
    payload, _ = format_record("command.completed", command="db migrate", exit_code=0)

    assert payload["event"] == "command.completed"
    assert payload["command"] == "db migrate"
    assert payload["exit_code"] == 0
    assert payload["level"] == "INFO"
    assert "timestamp" in payload


def test_unknown_events_and_fields_are_dropped() -> None:
    payload, rendered = format_record(
        "user.supplied message with password=hunter2",
        command="memory get",
        secret="hunter2",
        body="token=abc123",
    )

    assert payload["event"] == "redacted"
    assert "secret" not in payload
    assert "body" not in payload
    assert "hunter2" not in rendered
    assert "abc123" not in rendered


def test_unknown_commands_are_dropped() -> None:
    payload, _ = format_record("command.started", command="rm -rf /")

    assert "command" not in payload


def test_tracebacks_and_arguments_are_not_serialised() -> None:
    try:
        raise RuntimeError("password=hunter2")
    except RuntimeError:
        record = logging.LogRecord(
            name="corvex",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="command.failed",
            args=(),
            exc_info=True,
        )
    rendered = RedactingJsonFormatter().format(record)

    assert "Traceback" not in rendered
    assert "hunter2" not in rendered


def test_public_errors_keep_code_and_message_only() -> None:
    error = ErrorResponse(
        code=ErrorCode.NOT_FOUND,
        message="The requested resource was not found in the selected engagement.",
        correlation_id="cid-9",
    )
    payload, rendered = format_record("command.failed", public_error=error)

    assert payload["correlation_id"] == "cid-9"
    assert payload["error"] == {
        "code": "not_found",
        "message": error.message,
    }
    assert "Traceback" not in rendered


def test_correlation_id_is_attached_within_the_operation_scope() -> None:
    with correlation_scope() as correlation_id:
        payload, _ = format_record("command.started", command="config show")

    assert payload["correlation_id"] == correlation_id
    assert correlation_id != ""


def test_logging_configuration_is_idempotent() -> None:
    logger = configure_logging()
    configure_logging()

    handlers = [handler for handler in logger.handlers if handler.name == "corvex-json-stderr"]
    assert len(handlers) == 1
    assert logger.propagate is False
