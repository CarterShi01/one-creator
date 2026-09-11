"""Explicit isolated fixture helpers, never used by production bootstrap."""
from oc_app.bootstrap.storage import storage_runtime
from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.modules.account.adapters.sql_store import AccountStore, bind


from oc_app.modules.account.adapters.project_view import InMemoryAccountProjects


EmptyProjects = InMemoryAccountProjects


def account_store(path, *, project_api=None, initialize=True):
    runtime=storage_runtime(path)
    if initialize:
        runtime.initialize()
        initialize_empty(dataset='account',factory=runtime.relational)
    # Explicit test-only materialization, not a production identity bypass.
    projects = EmptyProjects() if project_api is None else InMemoryAccountProjects(project_api.list_projects()['projects'])
    return AccountStore(factory=runtime.relational,project_api=projects)