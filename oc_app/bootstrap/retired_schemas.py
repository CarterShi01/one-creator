"""Append-only schemas retained after their provider-specific feature retired."""

from storage.migrations import Migration


_ASSISTANT_SESSION_BINDING_SQL = """
CREATE TABLE oc_assistant_session_binding (
 provider_id TEXT NOT NULL,
 session_id TEXT NOT NULL,
 tenant_id TEXT NOT NULL,
 principal_ref TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(provider_id,session_id),
 FOREIGN KEY(tenant_id) REFERENCES oc_tenant(tenant_id)
);
CREATE INDEX oc_assistant_session_owner
 ON oc_assistant_session_binding(tenant_id,principal_ref,provider_id,session_id);
"""


# The Omnigent Host link (``hands.host-link``) was retired with Omnigent on
# 2026-11-10. Its table stays because the migration ledger is append-only.
_HANDS_HOST_LINK_SQL = """
CREATE TABLE IF NOT EXISTS hand_host_link (
  owner_ref TEXT NOT NULL, provider TEXT NOT NULL, provider_host_ref TEXT NOT NULL,
  machine_ref TEXT NOT NULL, paired_by TEXT NOT NULL, created_at TEXT NOT NULL,
  revision INTEGER NOT NULL, doc TEXT NOT NULL,
  PRIMARY KEY(owner_ref, provider, provider_host_ref),
  UNIQUE(owner_ref, machine_ref)
);
"""


# OC-owned Schedule (jobs on an external scheduler) was retired on 2026-11-10:
# OC records Agent-side automations and never schedules work itself.
_SCHEDULE_OWNERSHIP_SQL = """
CREATE TABLE oc_schedule_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
CREATE TABLE oc_schedule_ownership (
 resource_id TEXT PRIMARY KEY, owner TEXT NOT NULL CHECK(length(owner)>0)
);
"""


def schedule_schema_contributions():
    """Keep migration position and existing ownership rows; nothing reads them."""
    return (Migration("schedule.v1", "schedule", 1, _SCHEDULE_OWNERSHIP_SQL, ("account.v1",)),)


def hands_host_link_schema_contributions():
    """Keep migration position and existing data; no runtime API consumes it."""
    return (Migration("hands.host-link.v1", "hands.host-link", 1,
                      _HANDS_HOST_LINK_SQL, baseline=True),)


def assistant_schema_contributions():
    """Keep migration position and existing data; no runtime API consumes it."""
    return (Migration(
        "assistant.v1", "assistant", 1, _ASSISTANT_SESSION_BINDING_SQL,
        ("authorization.v1",),
    ),)


__all__ = ["assistant_schema_contributions", "hands_host_link_schema_contributions"]
