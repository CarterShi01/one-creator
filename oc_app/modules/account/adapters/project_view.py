"""Account's verifiable SQL Project view and explicit data-only test seam.

No arbitrary factory tag/cast can bless a foreign callback. Production views
read directly from the validated repository; fakes contain only copied rows.
This is composition validation, not a sandbox against malicious Python code.
"""
from dataclasses import dataclass
import json

from storage.relational import SqlStorageError
from oc_app.modules.project.api import ProjectAPI


@dataclass(frozen=True)
class SqlAccountProjects:
    factory: object

    def list_projects(self):
        with self.factory.read() as connection:
            rows = connection.execute('SELECT * FROM project ORDER BY slug').fetchall()
            projects = []
            for row in rows:
                value = json.loads(row['doc'])
                value.update({name: row[name] for name in (
                    'slug', 'owner_ref', 'status', 'exposure', 'revision',
                    'created_at', 'updated_at',
                )})
                value['members'] = [member[0].removeprefix('principal://') for member in connection.execute(
                    'SELECT principal_ref FROM project_member WHERE project=? ORDER BY principal_ref',
                    (row['slug'],),
                ).fetchall()]
                projects.append(value)
        return {'projects': projects}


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
    if type(api) is SqlAccountProjects:
        if (api.factory.path != factory.path
                or tuple(m.identity() for m in api.factory.registry.migrations)
                != tuple(m.identity() for m in factory.registry.migrations)):
            raise SqlStorageError('Account and ProjectAPI resource identities disagree')
        return api
    if not isinstance(api, ProjectAPI):
        raise SqlStorageError('Account ProjectAPI requires a verified SQL view or explicit data-only fake')
    repository = getattr(api, 'repository', None)
    repository_factory = getattr(repository, 'factory', None)
    if (getattr(repository, 'connection', None) is not None
            or repository_factory is None
            or repository_factory.path != factory.path
            or tuple(m.identity() for m in repository_factory.registry.migrations)
            != tuple(m.identity() for m in factory.registry.migrations)):
        raise SqlStorageError('Account and ProjectAPI resource identities disagree')
    # Do not trust methods overwritten on a supplied application/view instance.
    return SqlAccountProjects(factory)
