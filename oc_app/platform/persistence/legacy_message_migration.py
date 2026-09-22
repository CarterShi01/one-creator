"""Frozen predecessor schema used only to verify and migrate historical ledgers."""

# This SQL is immutable: its checksum is already present in deployed migration
# ledgers. Runtime code never reads or writes this table; message.v1 migrates and
# drops it atomically.
PREDECESSOR_INBOX_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS founder_signal (
  signal_id       TEXT PRIMARY KEY,
  producer_id     TEXT NOT NULL,
  source_event_id TEXT NOT NULL,
  signal_type     TEXT NOT NULL,
  group_name      TEXT NOT NULL,
  severity        TEXT NOT NULL,
  blocking        INTEGER NOT NULL,
  state           TEXT NOT NULL,
  occurred_at     TEXT NOT NULL,
  received_at     TEXT NOT NULL,
  resolved_at     TEXT,
  payload_digest  TEXT NOT NULL,
  doc             TEXT NOT NULL,
  UNIQUE(producer_id, source_event_id)
);
CREATE INDEX IF NOT EXISTS ix_founder_signal_attention
  ON founder_signal(state, blocking DESC, severity, occurred_at DESC, signal_id);
CREATE INDEX IF NOT EXISTS ix_founder_signal_group
  ON founder_signal(group_name, state, occurred_at DESC, signal_id);
CREATE INDEX IF NOT EXISTS ix_founder_signal_producer
  ON founder_signal(producer_id, signal_type, state, occurred_at DESC);
"""

__all__ = ["PREDECESSOR_INBOX_SCHEMA_SQL"]
