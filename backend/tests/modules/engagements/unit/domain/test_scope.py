"""Scope normalization and matching (G02)."""

from corvex.modules.engagements.domain.scope import (
    DiscoveryMethod,
    ResourceRequest,
    ScopeDecision,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
    evaluate_scope,
)


def allow(*rules: ScopeRule) -> ScopePolicy:
    return ScopePolicy(allow_rules=tuple(rules))


def test_exact_host_matches_only_that_host() -> None:
    policy = allow(ScopeRule(ScopeTargetType.HOST, "api.example.com"))
    assert (
        evaluate_scope(policy, ResourceRequest(host="api.example.com")).decision
        is ScopeDecision.ALLOW
    )
    assert (
        evaluate_scope(policy, ResourceRequest(host="other.example.com")).decision
        is ScopeDecision.AMBIGUOUS
    )


def test_wildcard_matches_nested_subdomains_but_exclusion_wins() -> None:
    policy = ScopePolicy(
        allow_rules=(ScopeRule(ScopeTargetType.WILDCARD_HOST, "*.example.com"),),
        deny_rules=(ScopeRule(ScopeTargetType.HOST, "admin.example.com"),),
    )
    assert (
        evaluate_scope(policy, ResourceRequest(host="a.b.example.com")).decision
        is ScopeDecision.ALLOW
    )
    denied = evaluate_scope(policy, ResourceRequest(host="admin.example.com"))
    assert denied.decision is ScopeDecision.DENY
    assert denied.matched_deny is not None


def test_ambiguous_input_is_not_silently_allowed() -> None:
    policy = allow(ScopeRule(ScopeTargetType.WILDCARD_HOST, "*.example.com"))
    for raw in ["", "example..com", "http:///bad", "foo bar.com"]:
        result = evaluate_scope(policy, ResourceRequest(host=raw))
        assert result.decision is ScopeDecision.AMBIGUOUS


def test_url_rule_respects_path_and_scheme_port() -> None:
    policy = allow(ScopeRule(ScopeTargetType.URL, "https://example.com/api"))
    assert (
        evaluate_scope(
            policy, ResourceRequest(host="example.com", scheme="https", path="/api/v1")
        ).decision
        is ScopeDecision.ALLOW
    )
    assert (
        evaluate_scope(
            policy, ResourceRequest(host="example.com", scheme="https", path="/admin")
        ).decision
        is ScopeDecision.AMBIGUOUS
    )


def test_method_and_port_constraints() -> None:
    policy = allow(
        ScopeRule(
            ScopeTargetType.HOST,
            "example.com",
            ports=(443,),
            methods=(DiscoveryMethod.HTTP_REQUEST,),
        )
    )
    assert (
        evaluate_scope(
            policy,
            ResourceRequest(host="example.com", port=443, method=DiscoveryMethod.HTTP_REQUEST),
        ).decision
        is ScopeDecision.ALLOW
    )
    assert (
        evaluate_scope(
            policy,
            ResourceRequest(host="example.com", port=80, method=DiscoveryMethod.HTTP_REQUEST),
        ).decision
        is ScopeDecision.AMBIGUOUS
    )
    assert (
        evaluate_scope(
            policy, ResourceRequest(host="example.com", port=443, method=DiscoveryMethod.PORT_SCAN)
        ).decision
        is ScopeDecision.AMBIGUOUS
    )
