"""Enforce hexagonal dependency rules across the backend source tree.

These checks are deliberately static: they parse every module with ``ast`` so a
violation is reported even when the offending import is never executed.
"""

import ast
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = BACKEND_ROOT / "src"
PACKAGE_ROOT = SOURCE_ROOT / "corvex"
MODULES_ROOT = PACKAGE_ROOT / "modules"

MODULE_NAMES = tuple(
    path.name
    for path in sorted(MODULES_ROOT.iterdir())
    if path.is_dir() and (path / "__init__.py").is_file()
)

FRAMEWORK_ROOTS = frozenset(
    {
        "aiohttp",
        "click",
        "electron",
        "fastapi",
        "httpx",
        "playwright",
        "pydantic",
        "requests",
        "selenium",
        "sqlalchemy",
        "sqlite3",
        "starlette",
        "typer",
    }
)

INFRASTRUCTURE_PREFIXES = (
    "corvex.bootstrap",
    "corvex.entrypoints",
    "corvex.infrastructure",
)


def source_files() -> Iterator[Path]:
    yield from sorted(PACKAGE_ROOT.rglob("*.py"))


def module_name(path: Path) -> str:
    parts = list(path.relative_to(SOURCE_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imported_names(path: Path) -> list[str]:
    """Return absolute module names touched by every import in the file."""
    current = module_name(path).split(".")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = current[: len(current) - node.level] if node.level else []
            if node.module:
                base = [*base, *node.module.split(".")]
            names.append(".".join(base))
            names.extend(".".join([*base, alias.name]) for alias in node.names)
    return names


def module_layer(path: Path) -> str | None:
    try:
        parts = path.relative_to(MODULES_ROOT).parts
    except ValueError:
        return None
    for layer in ("domain", "application", "adapters"):
        if layer in parts[1:]:
            return layer
    return None


def module_owner(path: Path) -> str | None:
    try:
        return path.relative_to(MODULES_ROOT).parts[0]
    except ValueError:
        return None


def is_forbidden(name: str, forbidden_prefixes: tuple[str, ...]) -> bool:
    return any(name == prefix or name.startswith(f"{prefix}.") for prefix in forbidden_prefixes)


def framework_violation(name: str) -> bool:
    return name.split(".")[0] in FRAMEWORK_ROOTS


def cross_module_violation(name: str, owner: str | None) -> str | None:
    """Allow another module's ``api`` contract (or its root package) only."""
    parts = name.split(".")
    if len(parts) < 4 or parts[0] != "corvex" or parts[1] != "modules":
        return None
    target = parts[2]
    if target == owner or target not in MODULE_NAMES:
        return None
    if parts[3] == "api":
        return None
    return f"imports {name}; cross-module access must use corvex.modules.{target}.api"


def violations_for(path: Path) -> list[str]:
    layer = module_layer(path)
    owner = module_owner(path)
    found: list[str] = []
    for name in imported_names(path):
        if layer in {"domain", "application"} and (
            is_forbidden(name, INFRASTRUCTURE_PREFIXES)
            or "adapters" in name.split(".")
            or framework_violation(name)
        ):
            found.append(f"{layer} imports {name}")
        if (
            layer is None
            and path.relative_to(PACKAGE_ROOT).parts[0] == "shared"
            and (name.startswith("corvex.modules.") or is_forbidden(name, INFRASTRUCTURE_PREFIXES))
        ):
            found.append(f"shared imports {name}")
        problem = cross_module_violation(name, owner) if owner is not None else None
        if problem is not None:
            found.append(problem)
    return found


def test_dependency_rules_hold_for_every_source_file() -> None:
    offenders = {
        str(path.relative_to(BACKEND_ROOT)): violations
        for path in source_files()
        if (violations := violations_for(path))
    }
    assert not offenders, f"Dependency boundary violations: {offenders}"


def test_every_module_exposes_a_public_contract_module() -> None:
    missing = [name for name in MODULE_NAMES if not (MODULES_ROOT / name / "api.py").is_file()]
    assert not missing, f"Modules without api.py: {missing}"


@pytest.mark.parametrize("name", MODULE_NAMES)
def test_module_contract_imports_without_infrastructure(name: str) -> None:
    """A module root or contract must not drag bootstrap, storage, or adapters in."""
    script = (
        "import importlib, sys\n"
        "for suffix in ('', '.api'):\n"
        "    importlib.import_module('corvex.modules.' + sys.argv[1] + suffix)\n"
        "leaked = sorted(\n"
        "    module\n"
        "    for module in sys.modules\n"
        "    if module.startswith(\n"
        "        ('corvex.bootstrap', 'corvex.infrastructure', 'corvex.entrypoints')\n"
        "    )\n"
        ")\n"
        "raise SystemExit(f'eager infrastructure import: {leaked}' if leaked else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, name],
        cwd=BACKEND_ROOT,
        env={**os.environ, "PYTHONPATH": str(SOURCE_ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_rule_helpers_reject_known_violations() -> None:
    """Guard against a checker that silently passes everything."""
    assert is_forbidden("corvex.infrastructure.sqlite.database", INFRASTRUCTURE_PREFIXES)
    assert is_forbidden("corvex.bootstrap.settings", INFRASTRUCTURE_PREFIXES)
    assert not is_forbidden("corvex.shared.identifiers", INFRASTRUCTURE_PREFIXES)
    assert framework_violation("fastapi")
    assert framework_violation("sqlite3.dbapi2")
    assert not framework_violation("corvex.shared.errors")
    assert cross_module_violation("corvex.modules.memory.domain.models", "engagements") is not None
    assert cross_module_violation("corvex.modules.memory.api", "engagements") is None
    assert cross_module_violation("corvex.modules.memory.api.GetMemory", "engagements") is None
    assert cross_module_violation("corvex.modules.memory", "engagements") is None
    assert cross_module_violation("corvex.modules.memory.domain.models", "memory") is None
