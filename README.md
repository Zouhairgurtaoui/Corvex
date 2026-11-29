# Corvex

AI-assisted web and API investigation workspace. The hunter supplies the target,
scope, rules, and objectives; agents perform only permitted work and produce
evidence-backed findings.

The implementation checklist lives in
[`corvex-implementation-plan.md`](corvex-implementation-plan.md).

## Current state

Planning plus the Phase 1 application foundation. There is no agent runtime, no
tool execution, and no desktop interface yet. What exists is a runnable backend
core: typed configuration, explicit composition, SQLite persistence with
checksummed migrations, engagement-scoped memory reads, redacted structured
logging, and dependency-boundary checks.

## Layout

```
backend/            Python backend (installed as corvex-backend)
  src/corvex/
    bootstrap/      composition root, settings, persistence wiring, logging
    entrypoints/    inbound adapters (CLI today, FastAPI later)
    infrastructure/ replaceable technical adapters (SQLite)
    modules/        business modules, each with domain/application/adapters
    shared/         framework-free identifiers, errors, correlation
  tests/            unit, integration, contract, and architecture checks
desktop/            React/TypeScript + Electron interface (placeholder)
tests/              repository-level placeholders for e2e work
```

Every module exposes its public contract through `corvex/modules/<name>/api.py`.
Cross-module imports of anything other than that file fail the architecture
tests.

## Requirements

- [uv](https://docs.astral.sh/uv/) 0.13.x
- Python 3.12 (pinned in `backend/.python-version`; uv installs it on demand)

## Setup

```bash
cd backend
uv sync --group dev
```

## Checks

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

`uv run pytest` also runs the architecture checks that enforce the hexagonal
dependency rules.

## Running the backend

```bash
cd backend
uv run corvex config show          # resolved settings, creates nothing
uv run corvex db migrate           # create or migrate local storage
uv run corvex memory search --engagement <id> --query <text>
```

Configuration is read from the environment:

| Variable | Default | Meaning |
| --- | --- | --- |
| `CORVEX_DATA_DIR` | `.corvex` | Database and evidence directory |
| `CORVEX_SKILLS_DIR` | `skills` | Skill package directory |
| `CORVEX_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

Relative paths resolve against the process working directory.

## Safety

This repository targets authorized security work only. Scope enforcement,
approval gates, and worker isolation are not implemented yet, so the current
code performs no network activity and runs no external tools.
