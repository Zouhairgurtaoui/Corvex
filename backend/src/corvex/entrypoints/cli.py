"""Command-line argument parsing and presentation for implemented application capabilities."""

import argparse
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from corvex.bootstrap.error_handling import describe_error
from corvex.bootstrap.observability import configure_logging
from corvex.bootstrap.persistence import initialize_persistence, open_persistence
from corvex.bootstrap.settings import AppSettings, load_settings
from corvex.modules.engagements.api import (
    DiscoveryMethod,
    ExecutionMode,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
)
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


def _parse_scope_rule(spec: str) -> ScopeRule:
    # Format: type:value;port=443,80;method=http_request,crawl
    head, *options = spec.strip().split(";")
    if ":" not in head:
        raise ValueError("Scope rule must be type:value")
    kind, value = head.split(":", 1)
    rule_type = ScopeTargetType(kind.strip().lower())
    ports: tuple[int, ...] = ()
    methods: tuple[DiscoveryMethod, ...] = ()
    seen: set[str] = set()
    for option in options:
        if "=" not in option:
            raise ValueError("Scope option must be key=value")
        key, raw_value = option.split("=", 1)
        key = key.strip().lower()
        if key not in {"port", "method"} or key in seen:
            raise ValueError("Scope option is unknown or repeated")
        seen.add(key)
        values = tuple(item.strip() for item in raw_value.split(","))
        if any(not item for item in values):
            raise ValueError("Scope option values must not be empty")
        if key == "port":
            ports = tuple(int(item) for item in values)
        else:
            methods = tuple(DiscoveryMethod(item) for item in values)
    return ScopeRule(rule_type=rule_type, value=value, ports=ports, methods=methods)


def _manage_engagements(arguments: argparse.Namespace, settings: AppSettings) -> int:
    persistence = open_persistence(settings)
    service = persistence.engagements
    command = arguments.engagement_command
    if command == "list":
        entries = service.list(
            include_archived=arguments.include_archived,
            limit=arguments.limit,
            offset=arguments.offset,
        )
        _print_json([asdict(entry) for entry in entries])
        return 0
    if command == "current":
        selected = service.current()
        _print_json(None if selected is None else asdict(selected))
        return 0
    if command == "policy-show":
        policy = persistence.policies.get_current(EngagementId(arguments.id))
        _print_json(None if policy is None else asdict(policy))
        return 0
    if command == "policy-set":
        allow = tuple(_parse_scope_rule(s) for s in arguments.allow)
        deny = tuple(_parse_scope_rule(s) for s in arguments.deny)
        scope = ScopePolicy(allow_rules=allow, deny_rules=deny)
        policy = persistence.policies.set_policy(
            EngagementId(arguments.id),
            scope=scope,
            execution_mode=ExecutionMode(arguments.mode),
            note=arguments.note,
        )
        _print_json(asdict(policy))
        return 0
    if command == "create":
        result = service.create(
            name=arguments.name, target=arguments.target, description=arguments.description
        )
    elif command == "show":
        result = service.get(EngagementId(arguments.id))
    elif command == "select":
        result = service.select(EngagementId(arguments.id))
    elif command == "update":
        result = service.update(
            EngagementId(arguments.id),
            expected_revision=arguments.revision,
            name=arguments.name,
            description=arguments.description,
        )
    elif command == "archive":
        result = service.archive(EngagementId(arguments.id), expected_revision=arguments.revision)
    else:
        raise ValueError("Unsupported engagement command")
    _print_json(asdict(result))
    return 0


def _get_memory(arguments: argparse.Namespace, settings: AppSettings) -> int:
    persistence = open_persistence(settings)
    persistence.engagements.get(EngagementId(arguments.engagement))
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
    persistence.engagements.get(EngagementId(arguments.engagement))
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
    config_commands.add_parser(
        "show", help="Display settings without creating storage"
    ).set_defaults(handler=_show_config)

    database = commands.add_parser("db", help="Manage local database initialization and migrations")
    database_commands = database.add_subparsers(dest="database_command", required=True)
    database_commands.add_parser(
        "migrate", help="Create the database or apply pending migrations"
    ).set_defaults(handler=_migrate_database)

    engagements = commands.add_parser("engagement", help="Manage target investigation workspaces")
    engagement_commands = engagements.add_subparsers(dest="engagement_command", required=True)
    create = engagement_commands.add_parser("create", help="Create a separate target engagement")
    create.add_argument("--name", required=True, type=_nonempty)
    create.add_argument("--target", required=True, type=_nonempty)
    create.add_argument("--description", default="")
    create.set_defaults(handler=_manage_engagements)

    listing = engagement_commands.add_parser("list", help="List active or all engagements")
    listing.add_argument("--include-archived", action="store_true")
    listing.add_argument("--limit", type=_positive_integer, default=50)
    listing.add_argument("--offset", type=int, default=0)
    listing.set_defaults(handler=_manage_engagements)

    show = engagement_commands.add_parser(
        "show", help="Show an engagement, including archived ones"
    )
    show.add_argument("id", type=_nonempty)
    show.set_defaults(handler=_manage_engagements)

    select = engagement_commands.add_parser("select", help="Select an active workspace preference")
    select.add_argument("id", type=_nonempty)
    select.set_defaults(handler=_manage_engagements)

    current = engagement_commands.add_parser("current", help="Show the selected engagement or null")
    current.set_defaults(handler=_manage_engagements)

    update = engagement_commands.add_parser("update", help="Update a name or description")
    update.add_argument("id", type=_nonempty)
    update.add_argument("--revision", required=True, type=_positive_integer)
    update.add_argument("--name", type=_nonempty)
    update.add_argument("--description")
    update.set_defaults(handler=_manage_engagements)

    archive = engagement_commands.add_parser("archive", help="Archive without deleting history")
    archive.add_argument("id", type=_nonempty)
    archive.add_argument("--revision", required=True, type=_positive_integer)
    archive.set_defaults(handler=_manage_engagements)

    policy_show = engagement_commands.add_parser(
        "policy-show", help="Show the current authoritative scope/policy for an engagement"
    )
    policy_show.add_argument("id", type=_nonempty)
    policy_show.set_defaults(handler=_manage_engagements)

    policy_set = engagement_commands.add_parser(
        "policy-set", help="Set a new versioned scope/policy for an engagement"
    )
    policy_set.add_argument("id", type=_nonempty)
    policy_set.add_argument(
        "--allow",
        action="append",
        required=True,
        help="Rule: type:value;port=443;method=http_request",
    )
    policy_set.add_argument("--deny", action="append", default=[], help="Exclusion rule")
    policy_set.add_argument(
        "--mode", choices=[m.value for m in ExecutionMode], default=ExecutionMode.ASK.value
    )
    policy_set.add_argument("--note", default="")
    policy_set.set_defaults(handler=_manage_engagements)

    memory = commands.add_parser(
        "memory", help="Read local engagement memory; no writes or tool runs"
    )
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
    for name in ("config_command", "database_command", "engagement_command", "memory_command"):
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
            logger.debug("command.completed", extra={"command": command, "exit_code": exit_code})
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
