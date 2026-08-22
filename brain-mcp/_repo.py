"""brain-mcp · _repo -- reaches **outside brain-mcp** into the
surrounding repository to fetch things.

Division of labor with `_paths.py` (don't conflate them):
  `_paths.py`  handles **in-package** flat imports (app / domains /
               kernel / usecases / ...) -- unconditional, wired up at
               startup.
  `_repo.py`   handles **out-of-package** dependencies (infra/, team/,
               project/, goal/) -- **lazy, and allowed to fail**.

Why this must be lazy and allowed to fail: on a bare host (no
hermes/docker/infra), these directories might simply not exist, and
`app/snapshot`'s design invariant is that availability is never a
product of multiple sources -- a source that can't be reached should
only mark itself `ok:false`, never crash the whole process at import
time. That's why `ensure_*()` raises RuntimeError, which
`snapshot.probe()` catches.

History: migrated in from `dumper/_bootstrap.py` when dumper was
folded into brain-mcp. The original file did two things at once -- (1)
wiring up dumper's own flat paths, and (2) reaching outside the
package -- and after the move, (1) is now handled by `_paths.py`,
leaving only (2) here.

Known duplication: brain-mcp has roughly 8 other files that each
compute their own `_REPO`/`REPO`/`_repo_root()`. Consolidating them
into this module is **a separate piece of work** -- a move shouldn't
bundle in a refactor, or rename detection breaks down and the diff
turns into an unreadable mess. This module currently only serves the
code that was migrated in from dumper.
"""
import os
import sys
import importlib
import importlib.util
import json

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)          # brain-mcp/ -> repo root
_PUBLIC_APIS = {}


def _add(*parts):
    p = os.path.join(*parts)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
    return os.path.isdir(p)


def ensure_brain_mcp():
    """Wires up brain-mcp's in-package flat paths, so app adapters can lazily import domains/kernel/usecases."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import _paths  # noqa: F401
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"brain-mcp 导入引导不可达:{type(e).__name__}: {e}")


def ensure_usage():
    if not _add(REPO, "team", "governance", "usage"):
        raise RuntimeError("team/governance/usage 不存在")


def _public_api(alias, *parts):
    """Load a domain public API under a collision-free module name.

    Brain intentionally uses flat imports and already has modules named
    ``project`` and ``team``. Loading by unique aliases keeps those legacy
    modules and domain APIs in the same process without package-name races.
    """
    if alias in _PUBLIC_APIS:
        return _PUBLIC_APIS[alias]
    path = os.path.join(REPO, *parts)
    if not os.path.isfile(path):
        raise RuntimeError("public domain API is missing: %s" % path)
    spec = importlib.util.spec_from_file_location(alias, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("public domain API cannot be loaded: %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _PUBLIC_APIS[alias] = module
    return module


def _domain_module(alias, directory, module):
    """Load a top-level authority package without colliding with Brain flat names."""
    if REPO not in sys.path:
        sys.path.append(REPO)
    if alias not in sys.modules:
        root = os.path.join(REPO, directory)
        init_path = os.path.join(root, "__init__.py")
        if not os.path.isfile(init_path):
            raise RuntimeError("public domain package is missing: %s" % init_path)
        spec = importlib.util.spec_from_file_location(
            alias, init_path, submodule_search_locations=[root])
        if spec is None or spec.loader is None:
            raise RuntimeError("public domain package cannot be loaded: %s" % init_path)
        package = importlib.util.module_from_spec(spec)
        sys.modules[alias] = package
        spec.loader.exec_module(package)
    return importlib.import_module(alias + "." + module)


def memory_api():
    if REPO not in sys.path:
        sys.path.append(REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import MarkdownMemoryRepository

    class Contract:
        @staticmethod
        def manager(*, catalog=None):
            return MarkdownMemoryRepository(catalog or StorageCatalog())
    return Contract


def memory_resources():
    if REPO not in sys.path:
        sys.path.append(REPO)
    from oc_app.domains.memory import infrastructure
    return infrastructure


def desk_api():
    class Contract:
        @staticmethod
        def parse_desk_ref(uri):
            from desk_resources import _parse_desk_ref
            return _parse_desk_ref(uri)

        @staticmethod
        def manager(owner, audit=None):
            from oc_app_bridge import desk_factory
            return desk_factory(owner, audit=audit)
    return Contract


def desk_resources():
    from desk_resources import templates

    class Contract:
        templates = staticmethod(templates)
    return Contract


def notebook_api():
    return _domain_module("oc_notebook_domain", "notebook", "api")


def notebook_resources():
    return _domain_module("oc_notebook_domain", "notebook", "resources")


def workitem_api():
    """Return the OC App WorkItem compatibility contract for host adapters."""
    from oc_app.domains.workitem.models import WorkItem, make_workitem_ref, parse_workitem_ref, work_unit_ref

    class Contract:
        workitem_ref = staticmethod(make_workitem_ref)
        parse_workitem_ref = staticmethod(parse_workitem_ref)
        work_unit_ref = staticmethod(work_unit_ref)

        @staticmethod
        def validation_errors(document):
            try:
                WorkItem.model_validate(document)
            except Exception as error:
                return [str(error)]
            return []
    return Contract


def team_api():
    """Read Team through the migrated OC App declaration authority."""
    if REPO not in sys.path:
        sys.path.append(REPO)
    from oc_app.domains.team import public_api
    return public_api


def team_public_api():
    """Compatibility name for callers already explicit about the boundary."""
    return team_api()


def activity_api():
    """Read Activity through its own boundary, with the repo root on sys.path.

    Loaded as the real package rather than by path (as `project_api` is, and for
    the same reason): `activity/model.py` does `from domain import ...`, which a
    load-by-path never resolves. There is no flat `activity.py` inside brain-mcp
    to collide with, so no private alias is needed.
    """
    if REPO not in sys.path:
        sys.path.append(REPO)          # append -- see kernel/atomic_file.py for the reasoning
    import activity.api
    return activity.api


def activity_manager():
    """The Activity operation surface, for the composition root and the API layer."""
    if REPO not in sys.path:
        sys.path.append(REPO)
    from activity.manager import ActivityManager
    return ActivityManager


def infra_api():
    return _public_api("oc_infra_api", "infra", "api.py")


def infra_view():
    """Load the Infra read model without colliding with Brain's flat ``infra.py``."""
    return _domain_module("oc_infra_domain", "infra", "views.infra_view")


def infra_doctor():
    """Load Infra governance through the same collision-free package alias."""
    return _domain_module("oc_infra_domain", "infra", "governance.doctor")


def infra_manager():
    """Load ``InfraManager`` without colliding with flat ``adapters/infra.py``.

    Brain's legacy flat import path already owns the top-level name ``infra``.
    The declaration domain is therefore loaded once under a private package name;
    callers still receive the canonical class from ``infra/manager.py`` rather
    than introducing a second adapter or registration surface.
    """
    package_name = "oc_infra_domain"
    if package_name not in sys.modules:
        directory = os.path.join(REPO, "infra")
        init_path = os.path.join(directory, "__init__.py")
        spec = importlib.util.spec_from_file_location(
            package_name, init_path, submodule_search_locations=[directory])
        if spec is None or spec.loader is None:
            raise RuntimeError("Infra domain package cannot be loaded: %s" % init_path)
        package = importlib.util.module_from_spec(spec)
        sys.modules[package_name] = package
        spec.loader.exec_module(package)
    return importlib.import_module(package_name + ".manager").InfraManager


def architecture_api():
    """The read gate for the system-wide architecture model (read-only; architecture is a first-class citizen)."""
    return _public_api("oc_architecture_api", "architecture", "api.py")


def system_operator_ids():
    """Read Domain system identities without importing Agent Profile.

    Team owns business roles; DomainSurface owns system operators.  Brain needs
    the union only at cross-domain runtime seams such as WorkItem foreign keys
    and Runner placement.  Keeping this read beside the other repository gates
    prevents those seams from inventing a second system-role registry.
    """
    path = os.path.join(REPO, ".gen", "domain-surfaces.v2.json")
    with open(path, encoding="utf-8") as stream:
        document = json.load(stream)
    if document.get("schema") != "oc.domain-surface-catalog/2":
        raise RuntimeError("unsupported DomainSurface catalog")
    return frozenset(
        str(operator.get("id"))
        for surface in document.get("domains") or ()
        for operator in [surface.get("operator") or {}]
        if operator.get("id")
    )


def storage_api():
    """Load the top-level custody boundary as a normal package.

    Storage uses package-relative imports, so it deliberately follows the same
    repo-root path discipline as the citizen model APIs rather than the
    collision-avoidance loader used for flat legacy modules.
    """
    if REPO not in sys.path:
        sys.path.append(REPO)
    import storage
    return storage


def capability_api():
    """The Team domain's capability-catalog read/write gate (capability/
    was merged back into team/).

    The function name stays `capability_api` -- it describes **what it
    reads** (the capability catalog), not **where that lives**;
    renaming it would touch a dozen-plus call sites for zero semantic
    gain.
    """
    return _public_api("oc_capability_api", "team", "catalog_api.py")
