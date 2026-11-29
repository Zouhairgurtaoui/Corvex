"""Structured, testable scope rules for deciding whether work is in-bounds.

This module contains only deterministic domain logic. Network policy enforcement
is implemented later, but it must consume these decisions rather than
reimplementing matching.
"""

from dataclasses import dataclass
from enum import StrEnum
from ipaddress import ip_address
from urllib.parse import urlsplit


class ScopeDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    AMBIGUOUS = "ambiguous"


class ScopeTargetType(StrEnum):
    HOST = "host"
    WILDCARD_HOST = "wildcard_host"
    URL = "url"
    NETWORK = "network"


class DiscoveryMethod(StrEnum):
    CRAWL = "crawl"
    FUZZ = "fuzz"
    PORT_SCAN = "port_scan"
    BROWSER_NAVIGATION = "browser_navigation"
    HTTP_REQUEST = "http_request"


@dataclass(frozen=True, slots=True)
class ScopeRule:
    rule_type: ScopeTargetType
    value: str
    ports: tuple[int, ...] = ()
    methods: tuple[DiscoveryMethod, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        normalized = _normalize_rule_value(self.rule_type, self.value)
        object.__setattr__(self, "value", normalized)
        if self.ports and any(port < 1 or port > 65535 for port in self.ports):
            raise ValueError("Ports must be between 1 and 65535")


@dataclass(frozen=True, slots=True)
class ScopePolicy:
    """An engagement's effective scope. Exclusions take precedence over allows."""

    allow_rules: tuple[ScopeRule, ...]
    deny_rules: tuple[ScopeRule, ...] = ()
    ambiguous_on_unlisted: bool = True


@dataclass(frozen=True, slots=True)
class ResourceRequest:
    host: str
    scheme: str | None = None
    port: int | None = None
    path: str | None = None
    method: DiscoveryMethod | None = None


@dataclass(frozen=True, slots=True)
class ScopeEvaluation:
    decision: ScopeDecision
    reason: str
    matched_allow: ScopeRule | None = None
    matched_deny: ScopeRule | None = None


def evaluate_scope(policy: ScopePolicy, request: ResourceRequest) -> ScopeEvaluation:
    normalized = _normalize_request(request)
    if normalized.decision is not ScopeDecision.ALLOW or normalized.evaluation is not None:
        assert normalized.evaluation is not None
        return normalized.evaluation
    assert normalized.request is not None
    req = normalized.request
    deny = _first_match(policy.deny_rules, req)
    if deny is not None:
        return ScopeEvaluation(ScopeDecision.DENY, "Matched exclusion rule", matched_deny=deny)

    allow = _first_match(policy.allow_rules, req)
    if allow is not None:
        return ScopeEvaluation(ScopeDecision.ALLOW, "Matched allow rule", matched_allow=allow)

    if policy.ambiguous_on_unlisted:
        return ScopeEvaluation(ScopeDecision.AMBIGUOUS, "No explicit scope rule matched")
    return ScopeEvaluation(ScopeDecision.DENY, "No allow rule matched")


@dataclass(frozen=True, slots=True)
class _NormalizedRequestResult:
    decision: ScopeDecision
    request: ResourceRequest | None = None
    evaluation: ScopeEvaluation | None = None


def _normalize_request(request: ResourceRequest) -> _NormalizedRequestResult:
    raw = request.host.strip()
    if not raw:
        return _bad("Host is required")

    # Accept inputs like https://example.com/path or example.com:8080.
    if "://" in raw:
        parsed = urlsplit(raw)
        host = (parsed.hostname or "").lower().rstrip(".")
        scheme = (parsed.scheme or request.scheme or "").lower() or None
        port = parsed.port if parsed.port is not None else request.port
        path = parsed.path or request.path
    else:
        host_part = raw.split("/")[0]
        if host_part.count(":") == 1 and not host_part.startswith("["):
            host_text, port_text = host_part.rsplit(":", 1)
            if port_text.isdigit():
                host = host_text.lower().rstrip(".")
                port = int(port_text) if request.port is None else request.port
            else:
                host = host_part.lower().rstrip(".")
                port = request.port
        else:
            host = host_part.lower().rstrip(".").strip("[]")
            port = request.port
        scheme = request.scheme.lower() if request.scheme else None
        path = request.path

    if not host or " " in host or ".." in host:
        return _bad("Host is ambiguous or invalid")
    try:
        ip_address(host)
    except ValueError:
        if not _is_valid_hostname(host):
            return _bad("Host is ambiguous or invalid")

    if port is not None and (port < 1 or port > 65535):
        return _bad("Port is invalid")
    if path is not None and not path.startswith("/"):
        path = "/" + path

    return _NormalizedRequestResult(
        ScopeDecision.ALLOW,
        ResourceRequest(host=host, scheme=scheme, port=port, path=path, method=request.method),
    )


def _bad(reason: str) -> _NormalizedRequestResult:
    return _NormalizedRequestResult(
        ScopeDecision.AMBIGUOUS, evaluation=ScopeEvaluation(ScopeDecision.AMBIGUOUS, reason)
    )


def _normalize_rule_value(rule_type: ScopeTargetType, value: str) -> str:
    raw = value.strip().lower()
    if not raw:
        raise ValueError("Scope rule value must not be empty")
    if rule_type is ScopeTargetType.WILDCARD_HOST:
        if raw.startswith("*."):
            raw = raw[2:]
        host = raw.rstrip(".")
        if not _is_valid_hostname(host):
            raise ValueError("Wildcard host must be a valid hostname")
        return host
    if rule_type in {ScopeTargetType.HOST, ScopeTargetType.NETWORK}:
        host = raw.rstrip(".").strip("[]")
        try:
            ip_address(host)
            return host
        except ValueError:
            pass
        if not _is_valid_hostname(host):
            raise ValueError("Host rule must be a valid hostname or IP")
        return host
    if rule_type is ScopeTargetType.URL:
        parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").rstrip(".")
        if not _is_valid_hostname(host):
            raise ValueError("URL rule host is invalid")
        path = parsed.path or "/"
        if not path.startswith("/"):
            path = "/" + path
        scheme = parsed.scheme or "https"
        port = f":{parsed.port}" if parsed.port else ""
        return f"{scheme}://{host}{port}{path}"
    raise ValueError("Unsupported scope rule type")


def _is_valid_hostname(host: str) -> bool:
    if len(host) > 253 or host.startswith(".") or host.endswith("."):
        return False
    labels = host.split(".")
    if len(labels) < 2:
        return False
    for label in labels:
        if not label or len(label) > 63:
            return False
        if label.startswith("-") or label.endswith("-"):
            return False
        if not all(ch.isalnum() or ch == "-" for ch in label):
            return False
    return True


def _first_match(rules: tuple[ScopeRule, ...], request: ResourceRequest) -> ScopeRule | None:
    for rule in rules:
        if _matches(rule, request):
            return rule
    return None


def _matches(rule: ScopeRule, request: ResourceRequest) -> bool:
    if rule.ports and request.port not in rule.ports:
        return False
    if rule.methods and request.method not in rule.methods:
        return False

    if rule.rule_type is ScopeTargetType.HOST:
        return request.host == rule.value
    if rule.rule_type is ScopeTargetType.WILDCARD_HOST:
        return request.host == rule.value or request.host.endswith("." + rule.value)
    if rule.rule_type is ScopeTargetType.URL:
        parsed = urlsplit(rule.value)
        rule_host = (parsed.hostname or "").lower()
        if request.host != rule_host:
            return False
        if parsed.scheme and request.scheme and parsed.scheme != request.scheme:
            return False
        if parsed.port and request.port and parsed.port != request.port:
            return False
        req_path = request.path or "/"
        rule_path = parsed.path or "/"
        if rule_path == "/":
            return True
        normalized_rule = rule_path.rstrip("/")
        return req_path == normalized_rule or req_path.startswith(normalized_rule + "/")
    if rule.rule_type is ScopeTargetType.NETWORK:
        try:
            return ip_address(request.host) == ip_address(rule.value)
        except ValueError:
            return False
    raise ValueError(f"Unsupported rule type: {rule.rule_type}")
