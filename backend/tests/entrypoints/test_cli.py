"""CLI acceptance: configuration, migration, and error reporting stay machine-readable."""

import json
from pathlib import Path

import pytest

from corvex.entrypoints.cli import main


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    data_directory = tmp_path / "data"
    monkeypatch.setenv("CORVEX_DATA_DIR", str(data_directory))
    monkeypatch.setenv("CORVEX_SKILLS_DIR", str(tmp_path / "skills"))
    return data_directory


def last_log(captured: str) -> dict[str, object]:
    lines = [line for line in captured.splitlines() if line.strip()]
    assert lines, "expected structured log output"
    return json.loads(lines[-1])


def _create_engagement(capsys: pytest.CaptureFixture[str]) -> str:
    assert (
        main(
            [
                "engagement",
                "create",
                "--name",
                "Lab",
                "--target",
                "https://lab.test",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    return payload["engagement_id"]


def test_config_show_reports_resolved_settings_without_creating_storage(
    environment: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["config", "show"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["data_directory"] == str(environment.resolve())
    assert payload["database_path"].endswith("corvex.sqlite3")
    assert not environment.exists()


def test_db_migrate_creates_storage(environment: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["db", "migrate"]) == 0

    assert (environment / "corvex.sqlite3").is_file()
    assert "Database ready" in capsys.readouterr().out


def test_missing_memory_record_exits_with_not_found(
    environment: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["db", "migrate"]) == 0
    capsys.readouterr()
    engagement_id = _create_engagement(capsys)

    assert main(["memory", "get", "--engagement", engagement_id, "--id", "missing"]) == 1

    captured = capsys.readouterr()
    payload = last_log(captured.err)
    assert payload["error"] == {
        "code": "not_found",
        "message": "The requested resource was not found in the selected engagement.",
    }
    assert payload["correlation_id"]
    assert "Traceback" not in captured.err


def test_missing_storage_is_reported_as_a_database_error(
    environment: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["memory", "search", "--engagement", "eng-1"]) == 2

    payload = last_log(capsys.readouterr().err)
    assert payload["error"]["code"] == "database_error"  # type: ignore[index]


def test_invalid_configuration_is_reported_without_leaking_values(
    environment: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CORVEX_LOG_LEVEL", "TRACE-SECRET-VALUE")

    assert main(["config", "show"]) == 2

    captured = capsys.readouterr()
    payload = last_log(captured.err)
    assert payload["error"]["code"] == "configuration_error"  # type: ignore[index]
    assert "TRACE-SECRET-VALUE" not in captured.err
    assert "Traceback" not in captured.err


def test_search_returns_structured_results(
    environment: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["db", "migrate"]) == 0
    capsys.readouterr()
    engagement_id = _create_engagement(capsys)

    assert main(["memory", "search", "--engagement", engagement_id, "--limit", "5"]) == 0

    assert json.loads(capsys.readouterr().out) == []
