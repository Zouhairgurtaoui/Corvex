"""Structured, testable scope rules for deciding whether work is in-bounds.

This module contains only deterministic domain logic. Network policy enforcement
is implemented later, but it must consume these decisions rather than
reimplementing matching.
"""

from dataclasses import dataclass
from enum import StrEnum
from ipaddress import ip_address
from string import ascii_letters, digits
from urllib.parse import SplitResult, urlsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}
_UNRESERVED = frozenset(ascii_letters + digits + "-._~")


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
    for rule in policy.deny_rules:
        if _host_matches(rule, req.host) and _missing_exclusion_context(rule, req):
            return ScopeEvaluation(
                ScopeDecision.AMBIGUOUS, "Missing request details required to evaluate an exclusion"
            )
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
    if "\\" in raw or any(ord(character) < 32 or ord(character) == 127 for character in raw):
        return _bad("URL contains ambiguous separators or control characters")
    try:
        scheme = request.scheme.lower() if request.scheme else None
        if scheme is not None and scheme not in _DEFAULT_PORTS:
            return _bad("Unsupported URL scheme")
        # A bare IPv6 address must not be interpreted as a hostname and port pair.
        try:
            address = ip_address(raw.strip("[]"))
        except ValueError:
            address = None
        if address is not None:
            host = str(address)
            port = request.port
            path = request.path
        else:
            full_url = "://" in raw
            parsed = urlsplit(raw if full_url else "//" + raw)
            if parsed.username is not None or parsed.password is not None:
                return _bad("Credentials do not belong in scope destinations")
            host = (parsed.hostname or "").lower().rstrip(".")
            if full_url:
                parsed_scheme = parsed.scheme.lower()
                if parsed_scheme not in _DEFAULT_PORTS:
                    return _bad("Unsupported URL scheme")
                if scheme is not None and scheme != parsed_scheme:
                    return _bad("Conflicting URL schemes")
                scheme = parsed_scheme
            parsed_port = parsed.port
            port = parsed_port if parsed_port is not None else request.port
            if full_url:
                port = _effective_port(scheme, parsed_port)
                if request.port is not None and request.port != port:
                    return _bad("Conflicting URL ports")
            elif (
                parsed_port is not None and request.port is not None and parsed_port != request.port
            ):
                return _bad("Conflicting destination ports")
            path = parsed.path or request.path
            if (
                parsed.path
                and request.path is not None
                and _normalize_path(parsed.path) != _normalize_path(request.path)
            ):
                return _bad("Conflicting URL paths")
            if full_url and path is None:
                path = "/"
        port = _effective_port(scheme, port)
        if path is not None:
            path = _normalize_path(path)
    except ValueError:
        return _bad("Destination URL or path is ambiguous or invalid")

    if not host or " " in host or ".." in host:
        return _bad("Host is ambiguous or invalid")
    try:
        ip_address(host)
    except ValueError:
        if not _is_valid_hostname(host):
            return _bad("Host is ambiguous or invalid")

    if port is not None and (port < 1 or port > 65535):
        return _bad("Port is invalid")
    return _NormalizedRequestResult(
        ScopeDecision.ALLOW,
        ResourceRequest(host=host, scheme=scheme, port=port, path=path, method=request.method),
    )


def _bad(reason: str) -> _NormalizedRequestResult:
    return _NormalizedRequestResult(
        ScopeDecision.AMBIGUOUS, evaluation=ScopeEvaluation(ScopeDecision.AMBIGUOUS, reason)
    )


def _normalize_rule_value(rule_type: ScopeTargetType, value: str) -> str:
    raw = value.strip()
    if not raw:
        raise ValueError("Scope rule value must not be empty")
    if rule_type is ScopeTargetType.WILDCARD_HOST:
        if raw.startswith("*."):
            raw = raw[2:]
        host = raw.lower().rstrip(".")
        if not _is_valid_hostname(host):
            raise ValueError("Wildcard host must be a valid hostname")
        return host
    if rule_type in {ScopeTargetType.HOST, ScopeTargetType.NETWORK}:
        host = raw.lower().rstrip(".").strip("[]")
        try:
            return str(ip_address(host))
        except ValueError:
            pass
        if not _is_valid_hostname(host):
            raise ValueError("Host rule must be a valid hostname or IP")
        return host
    if rule_type is ScopeTargetType.URL:
        parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").lower().rstrip(".")
        if not _is_valid_hostname(host):
            raise ValueError("URL rule host is invalid")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URL scope rules must not contain credentials")
        path = _normalize_path(parsed.path or "/")
        scheme = parsed.scheme.lower() or "https"
        if scheme not in _DEFAULT_PORTS:
            raise ValueError("URL scope rules require HTTP or HTTPS")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError("URL rule port is invalid")
        port = f":{parsed.port}" if parsed.port is not None else ""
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


def _effective_port(scheme: str | None, port: int | None) -> int | None:
    return port if port is not None else _DEFAULT_PORTS.get(scheme or "")


def _normalize_path(path: str) -> str:
    """Preserve path case and reject routing ambiguities instead of guessing client behavior.

    Decode only percent-encoded unreserved ASCII characters. Encoded separators,
    nested encodings, dot segments, and controls require explicit resolution before
    execution. Repeated slashes are also ambiguous across clients and servers.
    """
    path = path if path.startswith("/") else "/" + path
    output: list[str] = []
    index = 0
    while index < len(path):
        character = path[index]
        if character == "%":
            escape = path[index + 1 : index + 3]
            if len(escape) != 2 or any(digit not in "0123456789abcdefABCDEF" for digit in escape):
                raise ValueError("Malformed path escape")
            character = chr(int(escape, 16))
            if character not in _UNRESERVED:
                raise ValueError("Path encoding has ambiguous routing semantics")
            index += 2
        if character in "\\?#" or ord(character) <= 32 or ord(character) == 127:
            raise ValueError("Path contains ambiguous separators or controls")
        output.append(character)
        index += 1
    normalized = "".join(output)
    if "//" in normalized or any(segment in {".", ".."} for segment in normalized.split("/")):
        raise ValueError("Path contains ambiguous routing segments")
    return normalized


def _host_matches(rule: ScopeRule, host: str) -> bool:
    if rule.rule_type is ScopeTargetType.HOST:
        return host == rule.value
    if rule.rule_type is ScopeTargetType.WILDCARD_HOST:
        return host != rule.value and host.endswith("." + rule.value)
    if rule.rule_type is ScopeTargetType.URL:
        return host == urlsplit(rule.value).hostname
    if rule.rule_type is ScopeTargetType.NETWORK:
        try:
            return ip_address(host) == ip_address(rule.value)
        except ValueError:
            return False
    raise ValueError(f"Unsupported rule type: {rule.rule_type}")


def _missing_exclusion_context(rule: ScopeRule, request: ResourceRequest) -> bool:
    """Unknown exclusion constraints must not fall through to a broader allow rule."""
    if rule.ports and request.port is not None and request.port not in rule.ports:
        return False
    if rule.methods and request.method is not None and request.method not in rule.methods:
        return False
    parsed: SplitResult | None = None
    if rule.rule_type is ScopeTargetType.URL:
        parsed = urlsplit(rule.value)
        if request.scheme is not None and request.scheme != parsed.scheme:
            return False
        if request.port is not None and request.port != _effective_port(parsed.scheme, parsed.port):
            return False
    return (
        (bool(rule.ports) and request.port is None)
        or (bool(rule.methods) and request.method is None)
        or (
            parsed is not None
            and (request.scheme is None or request.port is None or request.path is None)
        )
    )


def _matches(rule: ScopeRule, request: ResourceRequest) -> bool:
    if not _host_matches(rule, request.host):
        return False
    if rule.ports and request.port not in rule.ports:
        return False
    if rule.methods and request.method not in rule.methods:
        return False

    if rule.rule_type is ScopeTargetType.URL:
        parsed = urlsplit(rule.value)
        if request.scheme != parsed.scheme:
            return False
        if request.port != _effective_port(parsed.scheme, parsed.port):
            return False
        if request.path is None:
            return False
        req_path = request.path
        rule_path = parsed.path or "/"
        if rule_path == "/":
            return True
        normalized_rule = rule_path.rstrip("/")
        return req_path == normalized_rule or req_path.startswith(normalized_rule + "/")
    return True
