"""Typed startup configuration, separate from domain policies and target scope."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ConfigurationError(ValueError):
    """A startup setting is missing or invalid."""


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Resolved application locations. Constructing settings creates no directories."""

    data_directory: Path
    skills_directory: Path
    log_level: LogLevel = LogLevel.INFO

    def __post_init__(self) -> None:
        if not self.data_directory.is_absolute():
            raise ConfigurationError("data_directory must be an absolute path")
        if not self.skills_directory.is_absolute():
            raise ConfigurationError("skills_directory must be an absolute path")

    @property
    def database_path(self) -> Path:
        return self.data_directory / "corvex.sqlite3"


def _read_setting(environment: Mapping[str, str], key: str, default: str) -> str:
    value = environment.get(key, default).strip()
    if not value:
        raise ConfigurationError(f"{key} must not be empty")
    return value


def _resolve_path(value: str, base_directory: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base_directory / path
    return path.resolve()


def load_settings(
    *,
    environment: Mapping[str, str] | None = None,
    base_directory: Path | None = None,
) -> AppSettings:
    """Load explicit values or the process environment without starting services.

    Relative locations resolve against base_directory, defaulting to the caller's
    current directory. Deployment entry points should provide a stable base.
    This loader does not read .env files or configure logging implicitly.
    """
    values = os.environ if environment is None else environment
    base = (Path.cwd() if base_directory is None else base_directory).resolve()
    data_directory = _resolve_path(_read_setting(values, "CORVEX_DATA_DIR", ".corvex"), base)
    skills_directory = _resolve_path(_read_setting(values, "CORVEX_SKILLS_DIR", "skills"), base)
    raw_level = _read_setting(values, "CORVEX_LOG_LEVEL", "INFO").upper()
    try:
        log_level = LogLevel(raw_level)
    except ValueError as error:
        raise ConfigurationError(
            "CORVEX_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL"
        ) from error

    return AppSettings(
        data_directory=data_directory,
        skills_directory=skills_directory,
        log_level=log_level,
    )
