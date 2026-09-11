"""Account's verifiable SQL Project view and explicit data-only test seam.

No arbitrary factory tag/cast can bless a foreign callback. Production views
read directly from the validated repository; fakes contain only copied rows.
This is composition validation, not a sandbox against malicious Python code.
"""
from dataclasses import dataclass

from storage.relational import SqlStorageError
from oc_app.modules.project.adapters import ObjectDbProjectRepository


@dataclass(frozen=True)
class SqlAccountProjects:
    repository: ObjectDbProjectRepository

    def list_projects(self):
        return {'projects': [row.model_dump(mode='json') for row in self.repository.projects()]}


class InMemoryAccountProjects:
    """Explicit data-only fake, never a wrapper around a production ProjectAPI."""
    def __init__(self, rows=()):
        import json
        self._rows = json.dumps(list(rows), allow_nan=False)

    def list_projects(self):
        import json
        return {'projects': json.loads(self._rows)}


def project_view(factory, api):
    if api is None or type(api) is InMemoryAccountProjects:
        return api
    from oc_app.modules.project.application import ProjectApplication
    if type(api) not in (ProjectApplication, SqlAccountProjects):
        raise SqlStorageError('Account ProjectAPI requires a verified SQL view or explicit data-only fake')
    repository = api.repository
    if (type(repository) is not ObjectDbProjectRepository
            or repository.connection is not None
            or repository.factory.path != factory.path
            or tuple(m.identity() for m in repository.factory.registry.migrations)
            != tuple(m.identity() for m in factory.registry.migrations)):
        raise SqlStorageError('Account and ProjectAPI resource identities disagree')
    # Do not trust methods overwritten on a supplied application/view instance.
    return SqlAccountProjects(ObjectDbProjectRepository(factory=factory))