"""SQLite persistence for versioned engagement policies."""

import json
import sqlite3
from datetime import UTC, datetime

from corvex.infrastructure.sqlite.database import Migration
from corvex.modules.engagements.domain.policy import EngagementPolicy, ExecutionMode
from corvex.modules.engagements.domain.scope import (
    DiscoveryMethod,
    ScopePolicy,
    ScopeRule,
    ScopeTargetType,
)
from corvex.shared.identifiers import EngagementId

POLICY_MIGRATION = Migration(
    version=4,
    name="create_engagement_policies",
    statements=(
        "CREATE TABLE engagement_policies ("
        "engagement_id TEXT NOT NULL REFERENCES engagements(engagement_id) ON DELETE CASCADE, "
        "revision INTEGER NOT NULL CHECK (revision > 0), "
        "created_at TEXT NOT NULL, execution_mode TEXT NOT NULL, note TEXT NOT NULL, "
        "scope_json TEXT NOT NULL, "
        "PRIMARY KEY (engagement_id, revision))",
        "CREATE INDEX engagement_policies_current "
        "ON engagement_policies (engagement_id, revision DESC)",
    ),
)


def _encode_scope(scope: ScopePolicy) -> str:
    def rule(r: ScopeRule) -> dict[str, object]:
        return {
            "rule_type": r.rule_type.value,
            "value": r.value,
            "ports": list(r.ports),
            "methods": [m.value for m in r.methods],
            "note": r.note,
        }

    return json.dumps(
        {
            "allow_rules": [rule(r) for r in scope.allow_rules],
            "deny_rules": [rule(r) for r in scope.deny_rules],
            "ambiguous_on_unlisted": scope.ambiguous_on_unlisted,
        }
    )


def _decode_scope(raw: str) -> ScopePolicy:
    data = json.loads(raw)

    def rule(d: object) -> ScopeRule:
        if not isinstance(d, dict):
            raise ValueError("Invalid scope rule")
        return ScopeRule(
            rule_type=ScopeTargetType(str(d["rule_type"])),
            value=str(d["value"]),
            ports=tuple(int(p) for p in d.get("ports", [])),
            methods=tuple(DiscoveryMethod(str(m)) for m in d.get("methods", [])),
            note=str(d.get("note", "")),
        )

    return ScopePolicy(
        allow_rules=tuple(rule(d) for d in data["allow_rules"]),
        deny_rules=tuple(rule(d) for d in data["deny_rules"]),
        ambiguous_on_unlisted=bool(data["ambiguous_on_unlisted"]),
    )


class SQLitePolicyRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def get_current(self, engagement_id: EngagementId) -> EngagementPolicy | None:
        row = self._connection.execute(
            "SELECT * FROM engagement_policies WHERE engagement_id = ? "
            "ORDER BY revision DESC LIMIT 1",
            (engagement_id,),
        ).fetchone()
        return None if row is None else self._decode(row)

    def get_revision(self, engagement_id: EngagementId, revision: int) -> EngagementPolicy | None:
        row = self._connection.execute(
            "SELECT * FROM engagement_policies WHERE engagement_id = ? AND revision = ?",
            (engagement_id, revision),
        ).fetchone()
        return None if row is None else self._decode(row)

    def save(self, policy: EngagementPolicy) -> None:
        self._connection.execute(
            "INSERT INTO engagement_policies "
            "(engagement_id, revision, created_at, execution_mode, note, scope_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                policy.engagement_id,
                policy.revision,
                policy.created_at.astimezone(UTC).isoformat(),
                policy.execution_mode.value,
                policy.note,
                _encode_scope(policy.scope),
            ),
        )

    def _decode(self, row: sqlite3.Row) -> EngagementPolicy:
        return EngagementPolicy(
            engagement_id=EngagementId(row["engagement_id"]),
            revision=int(row["revision"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            execution_mode=ExecutionMode(row["execution_mode"]),
            note=str(row["note"]),
            scope=_decode_scope(str(row["scope_json"])),
        )
