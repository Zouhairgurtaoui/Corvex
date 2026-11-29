"""Policy authorization requires current authoritative revision (G04)."""

from datetime import UTC, datetime

import pytest

from corvex.modules.engagements.application.use_cases.policy import PolicyService
from corvex.modules.engagements.domain.models import Engagement, EngagementArchivedError
from corvex.modules.engagements.domain.policy import ExecutionMode, PolicyStaleError
from corvex.modules.engagements.domain.scope import (
    ResourceRequest,
    ScopeDecision,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
)
from corvex.shared.identifiers import EngagementId


class FakeRepo:
    def __init__(self, engagement: Engagement):
        self.engagement = engagement

    def get(self, engagement_id: EngagementId):
        return self.engagement if engagement_id == self.engagement.engagement_id else None


class FakePolicyRepo:
    def __init__(self):
        self.current = None

    def get_current(self, engagement_id):
        return self.current

    def get_revision(self, engagement_id, revision):
        return self.current if self.current and self.current.revision == revision else None

    def save(self, policy):
        self.current = policy


class FakeTx:
    def __init__(self, repo, policies):
        self.repository = repo
        self.policies = policies

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def commit(self):
        return None

    def rollback(self):
        return None


def make_service():
    now = datetime(2026, 11, 29, tzinfo=UTC)
    eng = Engagement(EngagementId("e1"), "n", "t", "", now, now)
    policies = FakePolicyRepo()
    svc = PolicyService(
        unit_of_work_factory=lambda read_only=False: FakeTx(FakeRepo(eng), policies),
        clock=lambda: now,
    )
    return svc, policies


def test_stale_revision_cannot_authorize():
    svc, _ = make_service()
    scope = ScopePolicy(allow_rules=(ScopeRule(ScopeTargetType.HOST, "example.com"),))
    svc.set_policy(EngagementId("e1"), scope=scope)
    svc.set_policy(EngagementId("e1"), scope=ScopePolicy(allow_rules=()))

    with pytest.raises(PolicyStaleError):
        svc.authorize_request(
            EngagementId("e1"),
            policy_revision=1,
            request=ResourceRequest(host="example.com"),
        )


def test_current_revision_authorizes_by_scope():
    svc, _ = make_service()
    scope = ScopePolicy(allow_rules=(ScopeRule(ScopeTargetType.HOST, "example.com"),))
    policy = svc.set_policy(EngagementId("e1"), scope=scope, execution_mode=ExecutionMode.ASK)
    result = svc.authorize_request(
        EngagementId("e1"),
        policy_revision=policy.revision,
        request=ResourceRequest(host="example.com"),
    )
    assert result.decision is ScopeDecision.ALLOW


def test_archived_engagement_cannot_authorize():
    now = datetime(2026, 11, 29, tzinfo=UTC)
    eng = Engagement(EngagementId("e1"), "n", "t", "", now, now).archive(at=now)
    policies = FakePolicyRepo()
    svc = PolicyService(
        unit_of_work_factory=lambda read_only=False: FakeTx(FakeRepo(eng), policies),
        clock=lambda: now,
    )
    with pytest.raises(EngagementArchivedError):
        svc.authorize_request(
            EngagementId("e1"),
            policy_revision=1,
            request=ResourceRequest(host="example.com"),
        )
