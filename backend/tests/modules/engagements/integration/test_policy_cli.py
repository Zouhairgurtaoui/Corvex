"""CLI structured policy entry (G03/G04)."""

import json
from pathlib import Path

import pytest

from corvex.entrypoints.cli import main


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CORVEX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CORVEX_SKILLS_DIR", str(tmp_path / "skills"))


def run_json(args: list[str], capsys: pytest.CaptureFixture[str]) -> object:
    assert main(args) == 0
    return json.loads(capsys.readouterr().out)


def test_policy_set_and_show_persist_across_restart(
    env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["db", "migrate"]) == 0
    capsys.readouterr()
    eng = run_json(
        ["engagement", "create", "--name", "Lab", "--target", "https://lab.test"], capsys
    )
    eid = eng["engagement_id"]

    policy = run_json(
        [
            "engagement",
            "policy-set",
            eid,
            "--allow",
            "host:lab.test;port=443;method=http_request",
            "--deny",
            "host:admin.lab.test",
            "--mode",
            "confirm_tasks",
            "--note",
            "initial",
        ],
        capsys,
    )
    assert policy["revision"] == 1
    assert policy["execution_mode"] == "confirm_tasks"
    assert policy["scope"]["deny_rules"][0]["value"] == "admin.lab.test"

    shown = run_json(["engagement", "policy-show", eid], capsys)
    assert shown == policy

    # version bump
    p2 = run_json(
        [
            "engagement",
            "policy-set",
            eid,
            "--allow",
            "wildcard_host:lab.test",
            "--mode",
            "ask",
        ],
        capsys,
    )
    assert p2["revision"] == 2
    assert run_json(["engagement", "policy-show", eid], capsys)["revision"] == 2
