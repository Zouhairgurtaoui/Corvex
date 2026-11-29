"""Command-line argument parsing and presentation for implemented application capabilities."""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from corvex.bootstrap.error_handling import describe_error
from corvex.bootstrap.observability import configure_logging
from corvex.bootstrap.persistence import initialize_persistence, open_persistence
from corvex.bootstrap.settings import AppSettings, load_settings
from corvex.modules.memory.api import GetMemory, MemoryId, MemoryKind, MemoryQuery, SearchMemory
from corvex.shared.correlation import correlation_scope
from corvex.shared.errors import ErrorCode, ErrorResponse, ResourceNotFoundError
from corvex.shared.identifiers import EngagementId


def _nonempty(value: str) -> str:
    value = value.strip()
    if not value:
        raise argparse.ArgumentTypeError("value must not be empty")
    return value


def _positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("value must be a positive integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return number


def _json_default(value: object) -> str:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _print_json(value: object) -> None:
    print(json.dumps(value, default=_json_default, ensure_ascii=False, indent=2))


def _show_config(_arguments: argparse.Namespace, settings: AppSettings) -> int:
    payload = asdict(settings)
    payload["database_path"] = settings.database_path
    _print_json(payload)
    return 0


def _migrate_database(_arguments: argparse.Namespace, settings: AppSettings) -> int:
    persistence = initialize_persistence(settings)
    print(f"Database ready: {persistence.database.path}")
    return 0


def _get_memory(arguments: argparse.Namespace, settings: AppSettings) -> int:
    persistence = open_persistence(settings)
    result = GetMemory(reader=persistence.memory_reader).execute(
        engagement_id=EngagementId(arguments.engagement),
        memory_id=MemoryId(arguments.id),
    )
    if result is None:
        raise ResourceNotFoundError
    _print_json(asdict(result))
    return 0


def _search_memory(arguments: argparse.Namespace, settings: AppSettings) -> int:
    persistence = open_persistence(settings)
    query = MemoryQuery(
        engagement_id=EngagementId(arguments.engagement),
        text=arguments.query,
        kinds=tuple(MemoryKind(kind) for kind in arguments.kind),
        limit=arguments.limit,
    )
    results = SearchMemory(reader=persistence.memory_reader).execute(query)
    _print_json([asdict(record) for record in results])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="corvex", description="Corvex investigation workspace")
    try:
        application_version = version("corvex-backend")
    except PackageNotFoundError:
        application_version = "development"
    parser.add_argument("--version", action="version", version=f"Corvex {application_version}")
    commands = parser.add_subparsers(dest="command", required=True)

    config = commands.add_parser("config", help="Inspect resolved application configuration")
    config_commands = config.add_subparsers(dest="config_command", required=True)
    config_commands.add_parser("show", help="Display settings without creating storage").set_defaults(
        handler=_show_config
    )

    database = commands.add_parser("db", help="Manage local database initialization and migrations")
    database_commands = database.add_subparsers(dest="database_command", required=True)
    database_commands.add_parser(
        "migrate", help="Create the database or apply pending migrations"
    ).set_defaults(handler=_migrate_database)

    memory = commands.add_parser("memory", help="Read local engagement memory; no writes or tool runs")
    memory_commands = memory.add_subparsers(dest="memory_command", required=True)
    get = memory_commands.add_parser("get", help="Get the latest revision of a memory record")
    get.add_argument("--engagement", required=True, type=_nonempty)
    get.add_argument("--id", required=True, type=_nonempty, help="Memory record identifier")
    get.set_defaults(handler=_get_memory)

    search = memory_commands.add_parser("search", help="Search latest memory revisions")
    search.add_argument("--engagement", required=True, type=_nonempty)
    search.add_argument("--query", default="", help="Literal substring filter")
    search.add_argument(
        "--kind", action="append", default=[], choices=[kind.value for kind in MemoryKind]
    )
    search.add_argument("--limit", type=_positive_integer, default=20)
    search.set_defaults(handler=_search_memory)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    command_parts = [arguments.command]
    for name in ("config_command", "database_command", "memory_command"):
        value = getattr(arguments, name, None)
        if value is not None:
            command_parts.append(value)
    command = " ".join(command_parts)
    with correlation_scope() as correlation_id:
        logger = configure_logging()
        try:
            settings = load_settings()
            logger.setLevel(settings.log_level.value)
            logger.debug("command.started", extra={"command": command})
            handler: Callable[[argparse.Namespace, AppSettings], int] = arguments.handler
            exit_code = handler(arguments, settings)
            logger.debug(
                "command.completed", extra={"command": command, "exit_code": exit_code}
            )
            return exit_code
        except KeyboardInterrupt:
            response = ErrorResponse(
                code=ErrorCode.CANCELLED,
                message="Operation cancelled.",
                correlation_id=correlation_id,
            )
            logger.error("command.cancelled", extra={"command": command, "public_error": response})
            return 130
        except Exception as error:
            response = describe_error(error, correlation_id=correlation_id)
            logger.error("command.failed", extra={"command": command, "public_error": response})
            return 1 if response.code == ErrorCode.NOT_FOUND else 2


if __name__ == "__main__":
    raise SystemExit(main())
