"""Allowlisted JSON logging; arbitrary messages, arguments, and tracebacks are omitted."""

import json
import logging
import sys
from datetime import UTC, datetime

from corvex.bootstrap.settings import LogLevel
from corvex.shared.correlation import get_correlation_id
from corvex.shared.errors import ErrorResponse

_EVENTS = frozenset({"command.started", "command.completed", "command.failed", "command.cancelled"})
_COMMANDS = frozenset(
    {
        "config show",
        "db migrate",
        "memory get",
        "memory search",
        "engagement create",
        "engagement list",
        "engagement show",
        "engagement select",
        "engagement current",
        "engagement update",
        "engagement archive",
        "engagement policy-show",
        "engagement policy-set",
    }
)
_HANDLER_NAME = "corvex-json-stderr"


class RedactingJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """Only known event names and approved fields may leave the logging boundary."""
        event = record.msg if isinstance(record.msg, str) and record.msg in _EVENTS else "redacted"
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "event": event,
            "correlation_id": get_correlation_id(),
        }
        command = getattr(record, "command", None)
        if isinstance(command, str) and command in _COMMANDS:
            payload["command"] = command
        exit_code = getattr(record, "exit_code", None)
        if type(exit_code) is int:
            payload["exit_code"] = exit_code
        error = getattr(record, "public_error", None)
        if isinstance(error, ErrorResponse):
            payload["correlation_id"] = error.correlation_id
            payload["error"] = {"code": error.code.value, "message": error.message}
        # Do not use getMessage(), formatException(), args, or arbitrary extra fields.
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: LogLevel = LogLevel.INFO) -> logging.Logger:
    """Configure the application-owned logger without changing the process root logger."""
    logger = logging.getLogger("corvex")
    logger.setLevel(level.value)
    logger.propagate = False
    for previous in tuple(logger.handlers):
        if previous.name == _HANDLER_NAME:
            logger.removeHandler(previous)
            previous.close()
    handler = logging.StreamHandler(sys.stderr)
    handler.name = _HANDLER_NAME
    handler.setFormatter(RedactingJsonFormatter())
    logger.addHandler(handler)
    return logger
