"""Typed startup configuration resolves paths without creating anything."""

from pathlib import Path

import pytest

from corvex.bootstrap.settings import (
    AppSettings,
    ConfigurationError,
    LogLevel,
    load_settings,
)


def test_relative_locations_resolve_against_base_directory(tmp_path: Path) -> None:
    settings = load_settings(
        environment={"CORVEX_DATA_DIR": "state", "CORVEX_SKILLS_DIR": "methods"},
        base_directory=tmp_path,
    )

    assert settings.data_directory == (tmp_path / "state").resolve()
    assert settings.skills_directory == (tmp_path / "methods").resolve()
    assert settings.database_path == (tmp_path / "state" / "corvex.sqlite3").resolve()
    assert settings.log_level is LogLevel.INFO


def test_defaults_are_relative_to_the_base_directory(tmp_path: Path) -> None:
    settings = load_settings(environment={}, base_directory=tmp_path)

    assert settings.data_directory == (tmp_path / ".corvex").resolve()
    assert settings.skills_directory == (tmp_path / "skills").resolve()


def test_log_level_is_normalised_and_validated(tmp_path: Path) -> None:
    settings = load_settings(
        environment={"CORVEX_LOG_LEVEL": "debug"},
        base_directory=tmp_path,
    )
    assert settings.log_level is LogLevel.DEBUG

    with pytest.raises(ConfigurationError):
        load_settings(environment={"CORVEX_LOG_LEVEL": "TRACE"}, base_directory=tmp_path)


@pytest.mark.parametrize("key", ["CORVEX_DATA_DIR", "CORVEX_SKILLS_DIR", "CORVEX_LOG_LEVEL"])
def test_empty_settings_are_rejected(key: str, tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        load_settings(environment={key: "   "}, base_directory=tmp_path)


def test_settings_reject_relative_paths(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        AppSettings(data_directory=Path("relative"), skills_directory=tmp_path)
    with pytest.raises(ConfigurationError):
        AppSettings(data_directory=tmp_path, skills_directory=Path("relative"))
