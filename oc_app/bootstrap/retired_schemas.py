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


#: Tables of features deleted in the 2026-11 simplification (round one). Each
#: entry is one append-only migration ``retired.drop.v<N>`` that follows every
#: earlier migration; existing rows were test data and are not preserved. Append
#: a new entry for each later deletion, never edit an applied one. An optional
#: third item names SQL that runs before the drops (a name, so the tuple stays a
#: literal that the storage selftests can read without importing the app).
RETIRED_DROPS = (
    # D1: the Project Intent graph.
    ("retired.drop.v2", ("project_intent_node",)),
    # D2: Project execution workspaces and the old directory-binding tickets.
    ("retired.drop.v3", ("project_execution_workspace", "workspace_instance",
                         "project_binding_ticket")),
    # D3: Project Adoption, removed by ADR 0158, left only its three tables.
    ("retired.drop.v4", ("project_adoption_receipt", "project_adoption_checkpoint",
                         "project_adoption_run")),
    # D5: knowledge-sync bindings and Coverage. ``reconcile_run`` referenced
    # ``reconcile_binding``, so the run tables are rebuilt first (third item).
    ("retired.drop.v5", ("reconcile_binding", "reconcile_coverage"),
     "reconciliation:RETIRE_BINDING_AND_COVERAGE_SQL"),
    # D7: SkillOpt capability optimisation. No table is dropped; the Team record
    # rows of its kinds (and the old learning kinds) are deleted.
    ("retired.drop.v6", (), "team:RETIRE_SKILLOPT_RECORDS_SQL"),
    # D8: Team capability construction (acquisition records); no table is dropped.
    ("retired.drop.v7", (), "team:RETIRE_ACQUISITION_RECORDS_SQL"),
    # D10: the Team usage ledger; its gateway sweep, OTEL receiver and CLI are gone.
    ("retired.drop.v8", ("oc_usage_event", "oc_usage_cursor", "oc_usage_status",
                         "oc_usage_authority")),
)


def _prelude(name: str) -> str:
    """SQL an entry runs before its drops, e.g. to rebuild a table that referenced one."""
    if name == "reconciliation:RETIRE_BINDING_AND_COVERAGE_SQL":
        from oc_app.modules.reconciliation.adapters.schema import RETIRE_BINDING_AND_COVERAGE_SQL
        return RETIRE_BINDING_AND_COVERAGE_SQL
    if name == "team:RETIRE_SKILLOPT_RECORDS_SQL":
        from oc_app.modules.team.adapters.sql_state import RETIRE_SKILLOPT_RECORDS_SQL
        return RETIRE_SKILLOPT_RECORDS_SQL
    if name == "team:RETIRE_ACQUISITION_RECORDS_SQL":
        from oc_app.modules.team.adapters.sql_state import RETIRE_ACQUISITION_RECORDS_SQL
        return RETIRE_ACQUISITION_RECORDS_SQL
    raise KeyError(name)


def retired_drop_contributions(after: str = "retired.drop.v1"):
    """Return the round-one drop migrations, each depending on the one before."""
    migrations = []
    previous = after
    for migration_id, tables, *before in RETIRED_DROPS:
        version = int(migration_id.rsplit(".v", 1)[1])
        sql = "\n".join(f"DROP TABLE IF EXISTS {name};" for name in tables)
        if before:
            sql = _prelude(before[0]) + sql
        migrations.append(Migration(migration_id, "retired.drop", version, sql,
                                    (previous,), baseline=False))
        previous = migration_id
    return tuple(migrations)


__all__ = ["RETIRED_DROPS", "assistant_schema_contributions",
           "hands_host_link_schema_contributions", "retired_drop_contributions"]
