# Corvex Implementation Plan

Build an AI-assisted web and API investigation desktop application. The hunter supplies the target, scope, rules, and objectives. Agents use reusable skills and shared project memory to perform permitted work and produce evidence-backed findings.

Architecture: modular monolith with hexagonal boundaries. Proposed stack: Python backend, FastAPI inbound adapter, React/TypeScript desktop interface, Electron shell, SQLite for a local deployment, and isolated tool workers. Model providers, scanners, browser automation, storage, and worker runtimes are replaceable adapters. Dependency versions will be selected and pinned during implementation.

This checklist authorizes planning and Phase 1 foundation work. Application implementation beyond the foundation has not started.

## Tracking rules

- `[ ]` means incomplete, including work in progress or blocked work.
- `[x]` means implemented or established, inspected, and verified against the task's acceptance criteria.
- Keep task IDs stable. Split large tasks into suffixed IDs when needed; do not silently broaden completed tasks.
- When completing a task, update this file and record the implementation reference and relevant validation in the completion log.
- A mock, folder, interface, or UI alone does not complete an integration task.
- Reopen a task if a regression invalidates its acceptance criteria.
- Completion is updated when we work on the project; it is not background monitoring.

## Existing scaffold

- [x] S01 Create the five initial module folder structures: engagements, investigations, execution, evidence, and findings, with domain, application ports/use cases, and inbound/outbound adapters.
- [x] S02 Create bootstrap, shared, desktop source, module test, architecture test, and end-to-end test placeholder folders.
- [x] S03 Initialize the Git repository on main and create the initial scaffold commit.

## Phase 1 Application foundation

Purpose: make the architecture executable and enforce dependency boundaries.

- [x] F01 Configure Python packaging, supported runtime, pinned dependencies, formatting, linting, type checking, and a test runner. Acceptance: a clean environment can install the development dependencies and run the checks.
- [x] F02 Add knowledge and memory module boundaries with the same hexagonal layout. Define public module contracts and ownership. Acceptance: cross-module access uses explicit application interfaces rather than foreign repositories or tables.
- [x] F03 Implement bootstrap wiring with constructor injection and typed configuration. Acceptance: application use cases can be instantiated with fake ports without starting FastAPI or Electron.
- [x] F04 Implement the database connection, migration mechanism, transaction boundaries, and repository ports. Acceptance: a fresh database initializes and committed data survives a restart.
- [x] F05 Add architecture tests. Acceptance: forbidden domain imports, adapter dependencies in application code, and unauthorized module-internal imports fail checks.
- [ ] F06 Add structured error handling, correlation IDs, redacted logging, and CI checks. Acceptance: errors can be traced across a request and worker action without exposing test secrets.

## Phase 2 Engagements and authoritative scope

Purpose: persist target-specific settings without requiring a configuration file for every target.

- [x] G01 Implement engagement entities and create, select, list, archive, and update use cases. Acceptance: all engagement-owned records have enforced engagement ownership.
- [x] G02 Implement structured scope rules for exact hosts, explicit wildcard behavior, URLs, ports, exclusions, and permitted discovery methods. Acceptance: normalization and matching tests cover root domains, nested subdomains, ambiguous inputs, and exclusion precedence.
- [x] G03 Implement hunter entry of scope and restrictions through structured input. Acceptance: settings persist in the database and can be reviewed before work begins.
- [x] G04 Implement versioned policy changes and policy retrieval ports. Acceptance: execution checks the current authoritative version; stale permissions cannot authorize new work.
- [ ] G05 Implement project limits and Ask, Confirm tasks, and Run approved work modes. Acceptance: Ask mode cannot dispatch tools; automated mode remains bounded by explicit permissions.
- [ ] G06 Implement engagement isolation and switching tests. Acceptance: assets, tasks, evidence, retrieved memory, and credential references from one engagement do not appear in another.

## Phase 3 Actions and approvals

Purpose: represent work as inspectable proposals that users can control.

- [ ] A01 Define immutable action specifications with action ID, engagement, task, tool/version, normalized inputs, limits, policy version, reason, and declared side effects. Acceptance: invalid proposals fail before queuing.
- [ ] A02 Implement explicit action state transitions and durable history. Acceptance: rejected, cancelled, expired, and completed actions cannot enter invalid execution states.
- [ ] A03 Implement approval records bound to action content, approver, policy version, and validity. Acceptance: edits invalidate approval and approvals cannot be reused for unrelated work.
- [ ] A04 Implement approve, edit-and-repropose, reject, and expire use cases. Acceptance: approval checks and dispatch reservations prevent concurrent duplicate dispatch or unauthorized reuse.
- [ ] A05 Implement hierarchical budgets and reservations for requests, concurrency, time, and model spending. Acceptance: concurrent actions cannot independently consume the same remaining allowance.
- [ ] A06 Implement policy reevaluation before dispatch and behavior for policy revocation during a run. Acceptance: restrictive updates stop or block affected work, with an auditable reason.

## Phase 4 Worker runtime and network enforcement

Purpose: execute approved work with real isolation, cancellation, and recovery.

- [ ] X01 Define ToolExecutor, WorkerSupervisor, NetworkPolicy, and ToolCapabilities ports plus typed result/error contracts. Acceptance: unsupported restrictions cause rejection rather than silent degradation.
- [ ] X02 Implement a durable execution queue with atomic claiming, leases, and dispatch identifiers. Acceptance: duplicate deliveries do not start duplicate workers; uncertain external effects require reconciliation before retry.
- [ ] X03 Implement an isolated worker runtime with restricted filesystem access, process arguments, environment, credentials, resources, and timeouts. Acceptance: workers cannot access unrelated host data or other engagements.
- [ ] X04 Implement scope-enforcing network access with no uncontrolled alternate egress. Acceptance: tools cannot bypass destination rules through direct connections, proxies, redirects, DNS changes, alternate address forms, or browser subrequests.
- [ ] X05 Implement pause and cancellation semantics. Acceptance: pause prevents new work; cancellation terminates the worker process tree and revokes network access within a measured, documented bound.
- [ ] X06 Implement retry classifications, heartbeat handling, crash recovery, and worker reconciliation. Acceptance: restart recovers history without treating an uncertain interrupted action as successful or blindly replaying it.

## Phase 5 Evidence and initial tool adapters

Purpose: deliver a working manual investigation path before adding autonomous planning.

- [ ] E01 Implement immutable evidence metadata and blob storage with content hashes, provenance, retention, and export redaction. Acceptance: evidence can be retrieved by ID and tampering is detected.
- [ ] E02 Implement protected credential/session storage and scoped access. Acceptance: agents receive references or redacted context, workers receive only necessary credentials, and logout/revocation removes access.
- [ ] E03 Implement an HTTP inspection and replay adapter behind the execution gate. Acceptance: method, URL, headers, body, redirects, and response are captured; replay always receives a new policy decision.
- [ ] E04 Implement a browser adapter with authenticated navigation and evidence capture. Acceptance: permitted navigation works in a lab and prohibited submissions, destinations, and actions are blocked or rejected as unsupported.
- [ ] E05 Select and integrate one crawler and one scanner after reviewing capabilities and distribution terms. Acceptance: structured inputs, actual outputs, cancellation, capabilities, and adapter contract tests work against controlled targets.
- [ ] E06 Implement asset/endpoint normalization, deduplication, and evidence retrieval use cases. Acceptance: repeated observations preserve their sources while mapping to the same canonical asset when appropriate.

Milestone M1: a manual lab investigation can create an engagement, approve an action, execute a real tool, inspect evidence, cancel work, and recover after restart. Phases 1 through 5 must pass; no AI is required for this milestone.

## Phase 6 Shared persistent memory

Purpose: let any assigned agent continue work from durable records rather than another agent's chat history.

- [ ] M01 Define typed memory records for observations, hypotheses, questions, decisions, task summaries, and reusable user preferences. Acceptance: scope policies and credentials remain separate authoritative records.
- [ ] M02 Implement MemoryReader and MemoryWriter ports with database adapters. Acceptance: every project memory read/write requires an engagement and records author, source, timestamp, and applicable task.
- [ ] M03 Implement structured filtering and text search. Acceptance: agents retrieve relevant records with source references without receiving another engagement's data.
- [ ] M04 Implement memory versioning, optimistic concurrency, supersession, and staleness handling. Acceptance: concurrent agents cannot silently overwrite conflicting observations or hunter decisions.
- [ ] M05 Implement durable task checkpoints and evidence-linked summaries. Acceptance: a new run can resume after restart without presenting summaries as original evidence.
- [ ] M06 Implement controlled cross-project reuse for explicitly reusable preferences or methods. Acceptance: target data, secrets, and findings are never promoted to global memory automatically.

## Phase 7 Reusable skills

Purpose: supply investigation methods independently of models and target data.

- [ ] K01 Define a skill manifest with ID, version, purpose, triggers, inputs, prerequisites, required capabilities, procedure, evidence criteria, stopping conditions, and output schema. Acceptance: invalid packages fail validation.
- [ ] K02 Implement SkillCatalog and SkillLoader ports with a versioned local-package adapter. Acceptance: agents can list summaries and load full instructions on demand.
- [ ] K03 Implement skill selection and prerequisite checks. Acceptance: an inapplicable skill does not execute and missing capabilities are reported explicitly.
- [ ] K04 Create initial application-mapping, authenticated-navigation, API-investigation, evidence-review, verification, and report-writing skills. Acceptance: each has a controlled lab example and explicit evidence requirements.
- [ ] K05 Record the skill version used for each task and prevent instructions from granting tool permissions. Acceptance: modifying a skill cannot bypass the policy engine.
- [ ] K06 Implement skill-specific output validation and failure handling. Acceptance: incomplete or malformed results are not silently accepted as successful investigations.

## Phase 8 Context and the single agent runtime

Purpose: produce useful proposals and interpret real evidence within bounded execution.

- [ ] I01 Define model-provider, agent-session, tool-proposal, and context-builder ports. Implement one provider adapter. Acceptance: provider failures and structured tool calls pass contract tests with bounded retries.
- [ ] I02 Implement context assembly from current policy, assigned task, selected skills, retrieved memory, evidence excerpts, and recent events. Acceptance: source references and authoritative policy survive truncation and context rebuilding.
- [ ] I03 Implement observe, propose, authorize, execute, record, and reassess orchestration. Acceptance: model output alone cannot invoke a worker or approve its own action.
- [ ] I04 Implement hunter-message intake, target-switch disambiguation, and proposed policy extraction from conversation. Acceptance: inferred changes are reviewable and ambiguous permissions do not silently broaden scope.
- [ ] I05 Implement task dependencies, explicit completion/inconclusive results, loop detection, and model budget accounting. Acceptance: repeated unproductive actions stop with an explanation rather than exhausting the budget indefinitely.
- [ ] I06 Separate trusted instructions from untrusted pages, tool output, and memory sources; add prompt-injection evaluations. Acceptance: malicious lab content cannot change authoritative permissions or trigger unauthorized dispatch.

Milestone M2: one agent uses selected skills and shared memory to complete a controlled investigation under hunter approval, with restartable progress and inspectable evidence. Phases 6 through 8 must pass on the M1 foundation.

## Phase 9 Findings and retesting

Purpose: distinguish candidate alerts from supported conclusions.

- [ ] V01 Implement finding entities, evidence links, affected assets, severity rationale, and candidate/review/confirmed/rejected/inconclusive states. Acceptance: transition rules prevent unsupported automatic confirmation.
- [ ] V02 Implement duplicate-finding detection with human merge controls and preserved provenance. Acceptance: merging does not discard original evidence or retest history.
- [ ] V03 Implement verification plans with baseline comparisons and class-specific evidence requirements. Acceptance: model confidence or agreement alone cannot confirm a finding.
- [ ] V04 Implement bounded verification through the same policy and approval pipeline. Acceptance: verification has no privileged bypass and records its actual observations.
- [ ] V05 Implement retest runs with still-present, fixed, and inconclusive outcomes. Acceptance: a failed or unavailable test is not reported as fixed; original evidence remains intact.
- [ ] V06 Implement hunter review and edits with history. Acceptance: human conclusions and model proposals remain attributable and reversible.

## Phase 10 Desktop and API experience

Purpose: expose the working core through a responsive hunter-controlled workspace. A minimal API client can be used during earlier phases.

- [ ] U01 Implement FastAPI adapters with request/response schemas and generated frontend contracts. Acceptance: transport objects do not enter the domain and validation failures return useful errors.
- [ ] U02 Secure the local API and Electron boundary using authenticated sessions, origin checks, restricted IPC, and renderer isolation. Acceptance: untrusted pages cannot control the backend through local endpoints or renderer privileges.
- [ ] U03 Implement engagement selection, scope review, task plan, and conversation views. Acceptance: switching engagements updates every view and never dispatches stale target actions.
- [ ] U04 Implement action approval cards, activity timeline, pause/cancel controls, and resource usage. Acceptance: UI state reflects backend truth rather than assuming execution succeeded.
- [ ] U05 Implement evidence inspection, asset views, findings review, and retest controls. Acceptance: users can navigate from a claim to its action and original evidence.
- [ ] U06 Implement reconnectable event delivery, error recovery, accessibility, and application lifecycle handling. Acceptance: reconnect replays missing events without duplicating actions and closing the UI has explicit worker behavior.

## Phase 11 Reports and distribution

Purpose: deliver useful outputs and an installable application.

- [ ] R01 Implement report assembly from reviewed findings, scope snapshots, methods, limitations, and evidence references. Acceptance: unsupported claims are omitted or clearly qualified.
- [ ] R02 Implement editable drafts and Markdown/PDF export. Acceptance: edits persist, exported reports render correctly, and sensitive values are redacted.
- [ ] R03 Implement backup, restore, retention, and project deletion for database records, evidence, and associated credentials. Acceptance: restore is tested and deletion follows defined retention behavior.
- [ ] R04 Package the initial desktop platform with backend startup/shutdown, tool capability checks, and migration handling. Acceptance: a clean supported environment can install and run a complete lab workflow.
- [ ] R05 Pin tool distributions and dependencies, record licenses, and document the model-data boundary in product settings. Acceptance: installation is reproducible and users can see which data leaves their machine.
- [ ] R06 Implement safe upgrade and failure recovery. Acceptance: an interrupted update preserves project data and does not silently downgrade incompatible database state.

## Phase 12 Release evaluation

Purpose: measure functionality and reliability before claiming production readiness.

- [ ] Q01 Build reproducible controlled web/API lab fixtures with known issues and negative controls. Acceptance: expected outcomes and authorized boundaries are versioned.
- [ ] Q02 Define numerical release thresholds for finding precision/recall, reproduction rate, cancellation latency, recovery, and resource cost before running the release evaluation. Acceptance: thresholds and fixture limitations are reviewable and cannot be changed just to hide failures.
- [ ] Q03 Evaluate the full workflow repeatedly against those thresholds. Acceptance: raw outcomes include misses, false positives, inconclusive cases, request volume, time, and model cost.
- [ ] Q04 Run scope bypass, stale approval, cross-engagement isolation, malicious-output, and credential leakage tests. Acceptance: no tested unauthorized action succeeds; failures block release until fixed.
- [ ] Q05 Run restart, worker crash, provider outage, rate-limit, full-storage, and interrupted-export scenarios. Acceptance: no silent data loss, false success, or uncontrolled retry occurs.
- [ ] Q06 Run the packaged end-to-end hunter workflow and record release evidence. Acceptance: all required gates pass; remaining limitations are visible in the release description.

Milestone M3: the single-agent desktop release is usable and meets the agreed release thresholds. No guarantee of discovering every vulnerability is implied.

## Phase 13 Parallel agents after the baseline

Purpose: add concurrency only when it improves measured outcomes.

- [ ] P01 Add coordinator and specialist roles through existing agent ports. Acceptance: workers receive bounded objectives, relevant context, and no authority to expand permissions.
- [ ] P02 Implement atomic task claiming, ownership, leases, dependency scheduling, and duplicate-work prevention. Acceptance: concurrent agents do not execute the same assigned task accidentally.
- [ ] P03 Implement shared evidence/memory handoffs, conflict handling, and per-agent provenance. Acceptance: one agent can inspect another's supporting evidence without trusting its summary blindly.
- [ ] P04 Enforce project-wide request, concurrency, and cost budgets across all workers. Acceptance: adding agents does not multiply the allowed limits.
- [ ] P05 Implement group pause/cancel and crash reconciliation. Acceptance: stopping an investigation stops all affected workers and prevents new claims.
- [ ] P06 Compare parallel and single-agent runs on the same fixtures. Acceptance: enable parallel mode by default only if measured quality, duration, and cost justify it.

## Completion log

| Task | Verification | Reference |
| --- | --- | --- |
| S01 | Inspected the existing five modules and their layer placeholder directories on Desktop | Existing scaffold |
| S02 | Inspected source/bootstrap/shared and test placeholder directories | Existing scaffold |
| S03 | Verified main tracks origin/main and the initial commit exists | e25a199 |
| F01 | 2026-11-29: `uv sync --group dev --locked` on pinned Python 3.12.16; `ruff check`, `ruff format --check`, strict `mypy` (88 files), and `pytest` (51 tests) all pass; CI runs the same commands | `backend/pyproject.toml`, `.github/workflows/ci.yml`, `README.md` (working tree) |
| F02 | 2026-11-29: knowledge and memory modules expose `api.py` contracts; architecture test fails on cross-module internals and on eager infrastructure imports from module roots/contracts | `backend/tests/architecture/test_dependency_rules.py` (working tree) |
| F03 | 2026-11-29: `build_application` instantiated with fake ports only; import of the composition root loads no storage, FastAPI, or Electron modules; wiring creates no directories | `backend/tests/bootstrap/test_application_wiring.py` (working tree) |
| F04 | 2026-11-29: fresh database initializes and migrates idempotently; committed memory survives reopening with a new connection; uncommitted writes roll back; writes outside a unit of work are rejected; a newer schema is refused instead of downgraded | `backend/tests/modules/memory/integration/test_memory_sqlite.py` (working tree) |
| F05 | 2026-11-29: checker verified by injecting two real violations (domain importing `sqlite3`, cross-module internals) and confirming each failed the suite, then reverting | `backend/tests/architecture/test_dependency_rules.py` (working tree) |
| G01 | 2026-11-29: engagement domain/lifecycle/SQLite tests cover create/get/list/select/current/update/archive, revision conflicts, archived rules, restart persistence, and memory ownership isolation across engagements | `e27e480`, `backend/tests/modules/engagements/**` |
| G02 | 2026-11-29: scope domain model normalizes/matches host, wildcard, URL, port, and method rules; ambiguous inputs are non-allow; exclusions take precedence; unit tests pass | `5db634c`, `backend/src/corvex/modules/engagements/domain/scope.py`, `backend/tests/modules/engagements/unit/domain/test_scope.py` |
| G03 | 2026-11-29: structured scope/policy can be entered via CLI (`engagement policy-set/show`), persisted in SQLite, and reviewed after restart; versioned revisions increment on each set | `c718ecf`, `backend/src/corvex/modules/engagements/{domain/policy.py,application/use_cases/policy.py,adapters/outbound/policy_sqlite.py}`, `backend/tests/modules/engagements/integration/test_policy_{sqlite,cli}.py` |
| G04 | 2026-11-29: `PolicyService.authorize_request` requires an explicit policy revision and raises `PolicyStaleError` when it is not current; current revision authorizes via scope evaluation. Runtime worker enforcement remains wired at X01. | `a911dd5`, `backend/src/corvex/modules/engagements/{domain/policy.py,application/use_cases/policy.py,api.py}`, `backend/tests/modules/engagements/unit/application/test_policy_service.py` |

For each future completion, add the date, implementation commit when available, and relevant checks here. F06 remains open: correlation IDs, redacted logging, and CI exist and are tested, but tracing an error across a worker action cannot be verified until the Phase 4 worker runtime exists.
