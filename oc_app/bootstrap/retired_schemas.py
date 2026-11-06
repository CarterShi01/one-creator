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


def assistant_schema_contributions():
    """Keep migration position and existing data; no runtime API consumes it."""
    return (Migration(
        "assistant.v1", "assistant", 1, _ASSISTANT_SESSION_BINDING_SQL,
        ("authorization.v1",),
    ),)


__all__ = ["assistant_schema_contributions"]
