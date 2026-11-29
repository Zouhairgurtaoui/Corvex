"""Preserve pre-engagement memory and enforce ownership with a real foreign key."""

from corvex.infrastructure.sqlite.database import Migration

MEMORY_OWNERSHIP_MIGRATION = Migration(
    version=3,
    name="enforce_memory_engagement_ownership",
    statements=(
        # Legacy memory is retained under archived placeholders, never an active testing target.
        "INSERT INTO engagements (engagement_id, name, target, description, created_at, "
        "updated_at, revision, archived_at) "
        "SELECT DISTINCT m.engagement_id, 'Imported legacy memory', 'Unspecified legacy target', "
        "'Archived during ownership migration; no testing authorization is implied.', "
        "strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), 1, "
        "strftime('%Y-%m-%dT%H:%M:%fZ', 'now') FROM memory_records m "
        "WHERE NOT EXISTS (SELECT 1 FROM engagements e WHERE e.engagement_id = m.engagement_id)",
        "DROP INDEX memory_records_by_engagement",
        "ALTER TABLE memory_records RENAME TO memory_records_legacy",
        "CREATE TABLE memory_records ("
        "engagement_id TEXT NOT NULL REFERENCES engagements(engagement_id) ON DELETE RESTRICT, "
        "memory_id TEXT NOT NULL CHECK (length(memory_id) > 0), "
        "revision INTEGER NOT NULL CHECK (revision > 0), "
        "kind TEXT NOT NULL CHECK (kind IN "
        "('observation', 'hypothesis', 'question', 'decision', 'task_summary')), "
        "content TEXT NOT NULL, author TEXT NOT NULL, evidence_ids TEXT NOT NULL, "
        "task_id TEXT, recorded_at TEXT NOT NULL, "
        "PRIMARY KEY (engagement_id, memory_id, revision))",
        "INSERT INTO memory_records (engagement_id, memory_id, revision, kind, content, "
        "author, evidence_ids, task_id, recorded_at) SELECT engagement_id, memory_id, revision, "
        "kind, content, author, evidence_ids, task_id, recorded_at FROM memory_records_legacy",
        "DROP TABLE memory_records_legacy",
        "CREATE INDEX memory_records_by_engagement "
        "ON memory_records (engagement_id, recorded_at DESC)",
    ),
)
