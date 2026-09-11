"""Frozen Hands owner schema contribution; no connection mechanics."""

from __future__ import annotations

from storage.api import Migration

HANDS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hand_host_link (
  owner_ref TEXT NOT NULL, provider TEXT NOT NULL, provider_host_ref TEXT NOT NULL,
  machine_ref TEXT NOT NULL, paired_by TEXT NOT NULL, created_at TEXT NOT NULL,
  revision INTEGER NOT NULL, doc TEXT NOT NULL,
  PRIMARY KEY(owner_ref, provider, provider_host_ref),
  UNIQUE(owner_ref, machine_ref)
);
"""


def schema_contributions() -> tuple[Migration, ...]:
    return (Migration("hands.host-link.v1", "hands.host-link", 1,
                      HANDS_SCHEMA_SQL, baseline=True),)


__all__ = ["HANDS_SCHEMA_SQL", "schema_contributions"]
