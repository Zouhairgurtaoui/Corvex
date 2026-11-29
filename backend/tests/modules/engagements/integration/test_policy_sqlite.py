"""Versioned policy persistence and retrieval (G03/G04)."""

from corvex.bootstrap.persistence import initialize_persistence
from corvex.bootstrap.settings import AppSettings
from corvex.modules.engagements.application.use_cases.policy import PolicyService
from corvex.modules.engagements.domain.policy import ExecutionMode
from corvex.modules.engagements.domain.scope import (
    ResourceRequest,
    ScopeDecision,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
    evaluate_scope,
)


def test_policy_versions_persist_and_current_is_authoritative(tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings = AppSettings(data_directory=tmp_path / "data", skills_directory=tmp_path / "skills")
    persistence = initialize_persistence(settings)
    eng = persistence.engagements.create(name="E", target="https://example.com")
    svc = PolicyService(unit_of_work_factory=persistence.engagement_unit_of_work)

    p1 = svc.set_policy(
        eng.engagement_id,
        scope=ScopePolicy(allow_rules=(ScopeRule(ScopeTargetType.HOST, "example.com"),)),
        execution_mode=ExecutionMode.ASK,
    )
    p2 = svc.set_policy(
        eng.engagement_id,
        scope=ScopePolicy(allow_rules=(ScopeRule(ScopeTargetType.HOST, "api.example.com"),)),
        execution_mode=ExecutionMode.CONFIRM_TASKS,
        note="tightened",
    )

    assert p1.revision == 1
    assert p2.revision == 2
    current = svc.get_current(engagement_id=eng.engagement_id)
    assert current is not None
    assert current.revision == 2
    assert current.execution_mode is ExecutionMode.CONFIRM_TASKS

    # old decision would allow example.com, new authoritative policy does not
    old_decision = evaluate_scope(p1.scope, ResourceRequest(host="example.com"))
    new_decision = evaluate_scope(current.scope, ResourceRequest(host="example.com"))
    assert old_decision.decision is ScopeDecision.ALLOW
    assert new_decision.decision is not ScopeDecision.ALLOW

    reopened = PolicyService(
        unit_of_work_factory=initialize_persistence(settings).engagement_unit_of_work
    )
    assert reopened.get_current(engagement_id=eng.engagement_id) == current
