"""OC composition root for owner schemas and the explicit SQL lifecycle.

Cold construction is allowed to resolve layout configuration, never business DB
I/O. Production calls without an override require OC_STORAGE_ROOT. Test fixtures
must explicitly call initialize(); a nonempty path is NOT an initialization flag.
"""

from pathlib import Path

from storage.api import StorageRuntime, SQLitePolicy, StorageCatalog, SQLiteFactory, root
from oc_app.platform.persistence.object_db import (
    object_db_path, project_tree_schema_contribution, schema_contributions,
)


def registered_schemas():
    from oc_app.platform.messaging.sqlite_store import schema_contributions as messaging_schemas
    from oc_app.modules.account.adapters.sql_store import schema_contributions as account_schemas
    from oc_app.modules.authorization.adapters import schema_contributions as authorization_schemas
    from oc_app.bootstrap.retired_schemas import (
        assistant_schema_contributions,
        hands_host_link_schema_contributions as hands_schemas,
        retired_drop_contributions,
        schedule_schema_contributions as schedule_schemas,
    )
    from oc_app.modules.automation.reports.adapters.reports import schema_contributions as resident_schemas
    from oc_app.modules.team.adapters.sql_state import schema_contributions as team_schemas
    from oc_app.modules.team.adapters.sql_usage import schema_contributions as usage_schemas
    from oc_app.modules.account.adapters.sql_store import recovery_schema_contributions
    from oc_app.modules.account.adapters.sql_store import identity_schema_contributions
    from oc_app.modules.account.adapters.sql_store import passwordless_schema_contributions
    from oc_app.modules.account.adapters.sql_store import oauth_schema_contributions
    from oc_app.modules.automation.delivery.adapters import schema_contributions as notification_schemas
    from oc_app.modules.automation.inbox.adapters import schema_contributions as message_schemas
    from oc_app.modules.automation.inbox.adapters import retired_notebook_contribution
    from oc_app.modules.agent.adapters import schema_contributions as reconciliation_schemas
    from oc_app.modules.automation.router.adapters import schema_contributions as automation_schemas
    from oc_app.modules.account.adapters.sharing_store import schema_contributions as sharing_schemas
    # The registry order is an append-only production contract.  New owners
    # must follow the complete historical prefix even when their dependencies
    # would permit an earlier topological position.
    team = team_schemas()
    return (
        *schema_contributions(), *hands_schemas(), *messaging_schemas(),
        *account_schemas(), *schedule_schemas(), team[0], *usage_schemas(),
        *recovery_schema_contributions(), *notification_schemas(), *message_schemas(),
        *authorization_schemas(), *assistant_schema_contributions(),
        project_tree_schema_contribution(), *team[1:], *resident_schemas(),
        *identity_schema_contributions(), *passwordless_schema_contributions(),
        *reconciliation_schemas(), *oauth_schema_contributions(),
        work_tasks_schema_contribution(), retired_notebook_contribution(),
        work_leases_schema_contribution(), work_planning_v2_schema_contribution(),
        work_tasks_v2_schema_contribution(), *automation_schemas(),
        *retired_drop_contributions(), *sharing_schemas(),
        work_affairs_schema_contribution(),
    )


def work_tasks_schema_contribution():
    """The Object DB Work authority (Tasks, dependencies, comments)."""
    from storage.api import Migration
    from oc_app.modules.work.adapters.objectdb_store import WORK_TASKS_SCHEMA_SQL
    return Migration("work.tasks.v1", "work.tasks", 1, WORK_TASKS_SCHEMA_SQL, (), baseline=False)

def work_affairs_schema_contribution():
    """Stable affair membership; legacy rows require an approved owner backfill."""
    from storage.api import Migration
    from oc_app.modules.work.adapters.objectdb_store import WORK_AFFAIRS_V1_SQL
    return Migration("work.affairs.v1", "work.tasks", 3, WORK_AFFAIRS_V1_SQL,
                     ("work.tasks.v2",), baseline=False)


def work_leases_schema_contribution():
    """Task leases, their timeline, dispatch pause and Agent presence."""
    from storage.api import Migration
    from oc_app.modules.work.adapters.objectdb_leases import WORK_LEASES_SCHEMA_SQL
    return Migration("work.leases.v1", "work.leases", 1, WORK_LEASES_SCHEMA_SQL,
                     ("work.tasks.v1",), baseline=False)


def work_planning_v2_schema_contribution():
    """Plans and change evidence for Tasks that may have no Project (ADR 0156)."""
    from storage.api import Migration
    from oc_app.modules.work.adapters.objectdb_receipts import WORK_PLANNING_V2_SQL
    return Migration("work.planning.v2", "work.planning", 2, WORK_PLANNING_V2_SQL,
                     ("work.planning.v1",), baseline=False)


def work_tasks_v2_schema_contribution():
    """Project-optional Tasks; leases, offers and timelines keyed by Task (ADR 0156)."""
    from storage.api import Migration
    from oc_app.modules.work.adapters.objectdb_store import WORK_TASKS_V2_SQL
    return Migration("work.tasks.v2", "work.tasks", 2, WORK_TASKS_V2_SQL,
                     ("work.leases.v1",), baseline=False)


def storage_runtime(path: str | Path | None = None, *, policy: SQLitePolicy | None = None,
                    catalog: StorageCatalog | None = None):
    if catalog is not None:
        location = catalog.location("oc.object-db")
        target = location.root / location.relative_path
        if path is not None and Path(path).resolve() != target.resolve():
            raise ValueError("database path and catalog disagree")
        path = target
    # Preserve lexical components for the authentication no-follow boundary.
    target = Path(path).expanduser().absolute() if path is not None else object_db_path()
    return StorageRuntime(path=target, migrations=registered_schemas(),
                          policy=policy, catalog=catalog)


def repository_factory(path=None, *, factory: SQLiteFactory | None = None):
    """Explicit path compatibility only; repositories never resolve global env."""
    if factory is not None:
        if path is not None and Path(path).expanduser().resolve() != factory.path.resolve():
            raise ValueError("repository path and factory disagree")
        return factory
    if path is None:
        raise ValueError("repository requires an explicit path or SQLiteFactory")
    return storage_runtime(path).relational


def configure_storage(*, path=None, storage_root=None, catalog=None, runtime=None):
    """Resolve once at a host boundary. Explicit test paths stay below its root.

    A path-only fixture uses its parent as the file root, never the ambient env.
    Production uses the catalog location. Supplied roots/resources cannot split.
    """
    if catalog is None:
        selected_root = storage_root
        if selected_root is None:
            selected_root = Path(path).expanduser().resolve().parent if path is not None else root(required=True)
        catalog = StorageCatalog(storage_root=selected_root)
    elif storage_root is not None and Path(storage_root).resolve() != catalog.instance_root:
        raise ValueError("storage root and catalog disagree")
    catalog.pin_root()
    location = catalog.location("oc.object-db")
    target = Path(path).expanduser().absolute() if path is not None else location.root / location.relative_path
    if not target.is_relative_to(catalog.instance_root) or not target.resolve().is_relative_to(catalog.instance_root):
        raise ValueError("database path is outside the configured storage root")
    if runtime is None:
        runtime = storage_runtime(target)
    elif runtime.relational.path.resolve() != target.resolve():
        raise ValueError("storage runtime and configured database disagree")
    if runtime.catalog is None:
        runtime.catalog = catalog
    elif (runtime.catalog.instance_root != catalog.instance_root
          or runtime.catalog.inventory() != catalog.inventory()):
        raise ValueError("storage runtime and configured file catalog disagree")
    return catalog, runtime


def check_storage_startup(path: str | Path | None = None, *, catalog=None, runtime=None):
    """Host startup call, never invoked by a cold constructor or every connect."""
    _, runtime = configure_storage(path=path, catalog=catalog, runtime=runtime)
    return runtime.check()


def activate_sql_storage(*, catalog, runtime, mode, source_digest):
    """Explicit approved fresh/import decision; distinct from owner activation.

    Existing layout-v2 evidence is accepted unchanged by startup. No provider
    scope is required and schema init does not imply a physical cutover.
    """
    from storage.activation import OBJECT_DB_SCOPE, activate_scope
    configure_storage(path=runtime.relational.path, catalog=catalog, runtime=runtime)
    runtime.relational.check()
    return activate_scope(OBJECT_DB_SCOPE, mode=mode, source_digest=source_digest,
                          value=catalog)
