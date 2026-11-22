"""Baseline schema of the retired Team usage ledger.

Usage collection (the gateway sweep, the OTEL receiver and the usage CLI) was
removed in 2026-11 (round one, D10): nothing read the ledger. ``usage.v1`` stays
registered so existing databases keep their migration history; ``retired.drop.v8``
drops all four tables.
"""
from storage.migrations import Migration

# Retired by ``retired.drop.v8``.
SQL = """
CREATE TABLE oc_usage_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
CREATE TABLE oc_usage_event (
 source TEXT NOT NULL, event_key TEXT NOT NULL, ts INTEGER NOT NULL,
 ingested_at INTEGER NOT NULL, name TEXT NOT NULL CHECK(length(name)>0),
 kind TEXT, hand TEXT, user TEXT, outcome TEXT,
 count INTEGER NOT NULL CHECK(count>0), envelope TEXT NOT NULL CHECK(json_valid(envelope)),
 PRIMARY KEY(source,event_key)
);
CREATE INDEX oc_usage_event_time ON oc_usage_event(ts,source,event_key);
CREATE TABLE oc_usage_cursor (
 source TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>=1),
 position TEXT NOT NULL CHECK(json_valid(position))
);
CREATE TABLE oc_usage_status (
 id TEXT PRIMARY KEY, at REAL NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload))
);
"""


def schema_contributions():
    return (Migration('usage.v1', 'usage', 1, SQL, ('team.v1',)),)
