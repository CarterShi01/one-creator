"""Explicit compatibility bridge from Brain MCP hosts to the new `oc_app`.

This is temporary migration infrastructure, not a second domain authority.  It
only constructs `oc_app` adapters using the already-declared Storage catalog;
all request identity, MCP registration and mutation approval stay in Brain.
"""

from __future__ import annotations

import os
import sys

import _repo


# WorkItem aggregate transitions need live execution evidence (Backlog state,
# artifact validation, receipts, and context retirement). Those are Host
# responsibilities, so the bridge receives them from the composition root.
# Do not recover them from the legacy WorkItemManager: doing so would leave an
# invisible production dependency after the aggregate write has cut over.
_WORKITEM_RUNTIME_PORTS = None
_WORKITEM_RUNTIME_PORT_NAMES = frozenset((
    "card_done", "orphan_gate", "artifact_index", "receipt", "harvest",
    "retire_context", "cancel_subgraph",
))


def configure_workitem_runtime_ports(**ports):
    """Bind the complete Host-owned WorkItem runtime port set.

    This is intentionally an all-or-nothing composition operation. A partial
    port set could make one terminal transition silently reach for the legacy
    Manager while another uses ``oc_app``. Isolated tests may still pass an
    explicit ``ports=`` argument to a single bridge operation.
    """
    unknown = set(ports) - _WORKITEM_RUNTIME_PORT_NAMES
    missing = _WORKITEM_RUNTIME_PORT_NAMES - set(ports)
    invalid = sorted(name for name, port in ports.items() if not callable(port))
    if unknown or missing or invalid:
        raise ValueError("invalid WorkItem runtime port binding: unknown=%s missing=%s invalid=%s" %
                         (sorted(unknown), sorted(missing), invalid))
    global _WORKITEM_RUNTIME_PORTS
    _WORKITEM_RUNTIME_PORTS = dict(ports)


def _workitem_runtime_ports(ports, required):
    selected = ports if ports is not None else _WORKITEM_RUNTIME_PORTS
    if selected is None:
        raise RuntimeError("WorkItem runtime ports are not configured by the composition root")
    # The process-wide composition binding is complete by construction. A
    # direct isolated-operation test, however, need only provide the ports
    # consumed by that operation.
    required = set(required)
    missing = required - set(selected)
    invalid = sorted(name for name in required
                     if not callable(selected.get(name)))
    if missing or invalid:
        raise RuntimeError("WorkItem runtime ports are incomplete: missing=%s invalid=%s" %
                           (sorted(missing), invalid))
    return selected


def _load_memory():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import MarkdownMemoryRepository, MemoryResources
    return StorageCatalog, MarkdownMemoryRepository, MemoryResources


def memory_resources(*, allowed_projects: tuple[str, ...], founder: bool, catalog=None):
    StorageCatalog, MarkdownMemoryRepository, MemoryResources = _load_memory()
    return MemoryResources(MarkdownMemoryRepository(catalog or StorageCatalog()),
                           allowed_projects=allowed_projects, founder=founder)


def memory_templates() -> list[dict]:
    _, _, MemoryResources = _load_memory()
    del MemoryResources
    from oc_app.domains.memory.infrastructure import templates
    return templates()


def notebook_resources(*, root: str | None = None):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.notebook.infrastructure import MarkdownGitNotebook, NotebookResources
    return NotebookResources(MarkdownGitNotebook(root))


def notebook_templates() -> list[dict]:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.notebook.infrastructure import templates
    return templates()


def _notebook_repository(*, root: str | None = None):
    """Construct the migrated Notebook port without exposing it to callers.

    Brain remains responsible for request identity, surface selection and
    mutation approval.  This helper is deliberately only the adapter/use-case
    seam used by the old wire-compatible MCP facade below.
    """

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.notebook.infrastructure import MarkdownGitNotebook
    return MarkdownGitNotebook(root)


def notebook_list(*, limit: int = 300, root: str | None = None) -> dict:
    """Return the historical ``notebook_tools.list_`` wire shape."""

    repository = _notebook_repository(root=root)
    from oc_app.domains.notebook.use_cases import list_metadata
    result = list_metadata(repository, limit=limit)
    return {"count": result["count"],
            "files": [row["path"] for row in result["entries"]],
            "truncated": result["truncated"]}


def notebook_search(query: str, *, max_hits: int = 40, root: str | None = None) -> dict:
    """Return the historical ``notebook_tools.search`` wire shape."""

    repository = _notebook_repository(root=root)
    from oc_app.domains.notebook.use_cases import search
    result = search(repository, query, limit=max_hits)
    return {"query": query, "count": len(result["hits"]),
            "hits": [{"file": row["path"], "line": row["line"], "text": row["text"]}
                     for row in result["hits"]]}


def notebook_read(relpath: str, *, limit: int = 20_000, root: str | None = None) -> dict:
    """Return the historical ``notebook_tools.read`` wire shape."""

    repository = _notebook_repository(root=root)
    from oc_app.domains.notebook.use_cases import read
    row = read(repository, relpath, byte_budget=limit)
    return {"file": row["path"],
            "content": row["body"] + ("\n…(truncated)" if row.get("truncated") else ""),
            "truncated": bool(row.get("truncated")), "bytes": row.get("bytes")}


def notebook_capture(*, note_kind: str = "fleeting", body: str = "",
                     title: str | None = None, source_ref: str | None = None,
                     author: str | None = None, inbox_scope: str = "",
                     origin: str = "cockpit", context_view: str | None = None,
                     context_selection: str | None = None,
                     root: str | None = None) -> dict:
    """Return the historical ``notebook_tools.capture`` wire shape."""

    repository = _notebook_repository(root=root)
    from oc_app.domains.notebook.use_cases import capture
    row = capture(repository, note_kind=note_kind, body=body,
                  title=title, source_ref=source_ref, author=author,
                  inbox_scope=inbox_scope, origin=origin,
                  context_view=context_view, context_selection=context_selection)
    return {"ok": True, "note_kind": note_kind, "relpath": row["path"],
            "bytes": row["bytes"], "ref": row["ref"]}


def _work_unit_memory_repository():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import StorageWorkUnitRepository
    return StorageWorkUnitRepository(StorageCatalog())


def _memory_search_repository():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import StorageMemorySearchRepository
    return StorageMemorySearchRepository(StorageCatalog())


def _work_unit_cache_repository():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import StorageWorkUnitCacheRepository
    return StorageWorkUnitCacheRepository(StorageCatalog())


def _memory_repository():
    """Build the catalog-backed project/global Memory adapter for Cockpit."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.memory.infrastructure import MarkdownMemoryRepository
    return MarkdownMemoryRepository(StorageCatalog())


def memory_append(content: str, *, scope: str, slug: str | None, title: str | None) -> dict:
    """Preserve Cockpit's historical append receipt through the new use case.

    Cockpit has already established the orchestrator permission and resolved a
    project scope.  This bridge maps that trusted scope into the Memory URI and
    deliberately returns the old public shape rather than leaking repository
    metadata as a new protocol.
    """

    from oc_app.domains.memory.use_cases import append
    try:
        if scope == "global":
            result = append(_memory_repository(), "memory://global/global-notes.md", content,
                            title=title, founder=True)
            return {"ok": True, "scope": "global", "slug": None,
                    "file": "_global/global-notes.md", "appended_bytes": result["appended_bytes"]}
        if not slug:
            return {"error": "project write needs a resolved project (pass project= "
                    "(roots auto-detect is deprecated per MCP SEP-2577 — fallback only)"}
        result = append(_memory_repository(), f"memory://project/{slug}", content,
                        title=title, allowed_projects=(slug,))
        return {"ok": True, "scope": scope, "slug": slug,
                "file": f"{slug}/memory.md", "appended_bytes": result["appended_bytes"]}
    except ValueError as error:
        # The legacy facade reports invalid content as an ordinary tool result.
        return {"error": "empty content" if not str(content or "").strip() else str(error)}


def memory_ingest_adr(markdown: str, *, slug: str | None) -> dict:
    """Preserve the Cockpit ADR-ingestion receipt through the new use case."""

    if not slug:
        return {"error": "ingest 需要已解析的 project:请显式传 project=(roots 兜底已废弃,SEP-2577)"}
    from oc_app.domains.memory.use_cases import ingest_adr
    try:
        result = ingest_adr(_memory_repository(), markdown, project=slug,
                            allowed_projects=(slug,))
    except ValueError:
        return {"error": "ADR frontmatter 解析失败(需 --- id/title/status --- 头)"}
    response = {"ok": True, "slug": slug, "adr": result["adr"],
                "file": f"{slug}/memory.md"}
    if result.get("deduped"):
        response["deduped"] = True
    else:
        response["title"] = result.get("title")
    return response


def _work_unit_memory_authorize(ref: str, principal: str):
    """Keep Memory visibility at the authenticated host boundary.

    The central Memory tools intentionally present malformed, absent and
    unauthorized unit refs as the same response.  The legacy host owns the
    project-members provider, so this bridge consumes that policy rather than
    recreating a second membership reader in the repository.
    """

    import memory_center as center
    from oc_app.domains.memory.models import parse_work_unit_ref
    try:
        target = parse_work_unit_ref(ref)
    except ValueError as error:
        raise center.MemoryNotFound("not_found") from error
    if not center.can_see(target.project, principal):
        raise center.MemoryNotFound("not_found")
    return target


def memory_work_unit_read(ref: str, principal: str, *, byte_budget: int) -> dict:
    target = _work_unit_memory_authorize(ref, principal)
    from oc_app.domains.memory.use_cases import read_work_document
    try:
        return read_work_document(_work_unit_memory_repository(), target.uri, byte_budget=byte_budget)
    except (FileNotFoundError, ValueError) as error:
        import memory_center as center
        raise center.MemoryNotFound("not_found") from error


def memory_work_unit_open(project: str, unit: str, principal: str) -> dict:
    ref = f"work://{project}/{unit}"
    _work_unit_memory_authorize(ref, principal)
    from oc_app.domains.memory.use_cases import open_work_unit
    try:
        return open_work_unit(_work_unit_memory_repository(), project, unit)
    except ValueError as error:
        import memory_center as center
        raise center.MemoryRejected(str(error)) from error


def memory_work_unit_write(ref: str, principal: str, *, body: str, front: dict) -> dict:
    _work_unit_memory_authorize(ref, principal)
    from oc_app.domains.memory.use_cases import write_work_document
    try:
        return write_work_document(_work_unit_memory_repository(), ref, body,
                                   owner=principal, doc=front.get("doc", "note"),
                                   tier=front.get("tier", 1))
    except ValueError as error:
        import memory_center as center
        raise center.MemoryRejected(str(error)) from error


def memory_work_unit_list(project: str, principal: str) -> dict:
    # A syntactically valid dummy unit lets the same gate remain project scoped.
    _work_unit_memory_authorize(f"work://{project}/wi_0-list", principal)
    from oc_app.domains.memory.use_cases import list_work_units
    try:
        return list_work_units(_work_unit_memory_repository(), project)
    except ValueError as error:
        import memory_center as center
        raise center.MemoryNotFound("not_found") from error


def memory_work_unit_search(query: str, principal: str, *, project: str | None,
                            limit: int) -> dict:
    """Search the new Storage adapter after reusing Brain's membership policy."""

    import memory_center as center
    if project is not None:
        if not center.can_see(project, principal):
            raise center.MemoryNotFound("not_found")
        projects = [project]
    else:
        projects = sorted(center.visible_projects(principal))
    from oc_app.domains.memory.use_cases import search_work_memory
    try:
        return search_work_memory(_memory_search_repository(), query, projects=projects,
                                  limit=limit)
    except ValueError as error:
        raise center.MemoryNotFound("not_found") from error


def _memory_cache_base(*, base: str | None = None) -> str:
    return base or os.environ.get("OC_CACHE_ROOT") or os.path.join(
        os.path.expanduser("~"), ".oc", "cache")


def memory_work_unit_cache(project: str, principal: str, *, unit: str | None,
                           base: str | None = None) -> dict:
    """Export only host-visible units through the migrated cache adapter."""

    import memory_center as center
    if not center.can_see(project, principal):
        raise center.MemoryNotFound("not_found")
    from oc_app.domains.memory.use_cases import export_work_unit_cache
    try:
        # The use case receives the parent cache root; its adapter creates the
        # stable `<root>/<project>` destination used by the established wire contract.
        return export_work_unit_cache(_work_unit_cache_repository(), project, unit=unit,
                                      root=_memory_cache_base(base=base))
    except ValueError as error:
        raise center.MemoryNotFound("not_found") from error


def desk_factory(principal: str, audit=None, *, catalog=None):
    """Create a principal-bound Desk through the oc_app Storage adapter.

    `principal` is supplied by Brain's authenticated host context, never by an
    `oc_app` tool argument.  Keeping this factory here preserves that boundary
    while allowing the legacy resource presentation to consume the new adapter.
    """

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from storage.api import StorageCatalog
    from oc_app.domains.desk.infrastructure import DeskFactory
    selected = catalog or StorageCatalog()
    location = selected.location("desk.files", principal=principal)
    return DeskFactory(location.path, audit=audit).for_principal(principal)


def desk_read(repository, path: str, *, byte_budget: int):
    """Invoke Desk through its oc_app application service."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.desk.use_cases import read
    return read(repository, path, byte_budget=byte_budget)


def desk_operations() -> dict[str, object]:
    """Expose migrated Desk application services for a host protocol facade.

    The returned functions intentionally receive an already principal-bound
    repository.  The host, not an MCP argument, resolves that repository and
    still supplies the mutation/audit protocol around writes.
    """

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.desk.use_cases import (
        list_metadata, mkdir, move, read, restore, stat, trash, write,
    )
    return {
        "list": list_metadata, "stat": stat, "read": read, "write": write,
        "mkdir": mkdir, "move": move, "trash": trash, "restore": restore,
    }


def activity_query(*, view: str | None = None, kind: str | None = None, machine: str | None = None):
    """Activity read facade with the legacy host's runtime facts injected."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    import activity_runtime
    from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository
    from oc_app.domains.activity.use_cases import query

    owner = activity_runtime._principal()
    repository = ObjectDbActivityRepository(owner_ref=owner)
    def panorama_facts():
        work = activity_runtime.work(owner)
        roles = {role: activity_runtime.roles(role) for role in {item.get("role") for item in work if item.get("role")}}
        return {"seats": activity_runtime.seats(), "work": work, "roles": roles}
    return query(repository, view=view, kind=kind, machine=machine,
                 at=activity_runtime.clock, panorama_facts=panorama_facts)


def activity_schedulable() -> list[dict]:
    """Return Activity-owned placement candidates using the host's clock."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    import activity_runtime
    from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository
    from oc_app.domains.activity.use_cases import schedulable
    repository = ObjectDbActivityRepository(owner_ref=activity_runtime._principal())
    return schedulable(repository.nodes(), now=activity_runtime.clock())


def _activity_repository_and_clock():
    """Bind Activity's new repository to the host-selected telemetry owner."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    import activity_runtime
    from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository
    return ObjectDbActivityRepository(owner_ref=activity_runtime._principal()), activity_runtime.clock


def activity_beat(node_id: str, *, kind: str | None = None, driver: str | None = None,
                  executor: str | None = None, hand_ref: str | None = None,
                  machine_ref: str | None = None, projects: list[str] | None = None,
                  project: str | None = None, capacity: int | None = None,
                  active: int | None = None, health: str | None = None,
                  renew_errors: int | None = None, last_error: str | None = None) -> dict:
    repository, clock = _activity_repository_and_clock()
    from oc_app.domains.activity.use_cases import beat
    return beat(repository, node_id, at=clock, kind=kind, driver=driver,
                executor=executor, hand_ref=hand_ref, machine_ref=machine_ref,
                projects=projects, project=project, capacity=capacity, active=active,
                health=health, renew_errors=renew_errors,
                last_error=last_error).model_dump(mode="json")


def activity_scan(machine: str, *, machine_ref: str | None = None,
                  sightings: list[dict] | None = None) -> dict:
    repository, clock = _activity_repository_and_clock()
    from oc_app.domains.activity.use_cases import scan
    return scan(repository, machine, machine_ref=machine_ref,
                sightings=list(sightings or ()), at=clock).model_dump(mode="json")


def activity_dismiss(machine: str, entries: list[dict]) -> dict:
    repository, clock = _activity_repository_and_clock()
    from oc_app.domains.activity.use_cases import dismiss
    return dismiss(repository, machine, list(entries or ()), at=clock).model_dump(mode="json")


def architecture_map():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.architecture.infrastructure import SystemModelRepository
    from oc_app.domains.architecture.use_cases import map_architecture
    return map_architecture(SystemModelRepository())


def architecture_locate(query: str):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.architecture.infrastructure import SystemModelRepository
    from oc_app.domains.architecture.use_cases import locate
    return locate(query, SystemModelRepository())


def architecture_impact(query: str):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.architecture.infrastructure import SystemModelRepository
    from oc_app.domains.architecture.use_cases import impact
    return impact(query, SystemModelRepository())


def infra_query(*, start: str | None = None, direction: str | None = None, follow: list[str] | None = None, depth: int | None = None, goal: str | None = None, subject: str | None = None):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.infra.infrastructure import InfraDeclarationRepository
    from oc_app.domains.infra.use_cases import query_infra
    return query_infra(InfraDeclarationRepository(), start=start, direction=direction,
                       follow=follow, depth=depth, goal=goal, subject=subject)


def team_surface(project: str | None = None, scope: str | None = None) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.team.infrastructure import TeamYamlRepository
    from oc_app.domains.team.use_cases import routing_surface
    return routing_surface(TeamYamlRepository(), project, scope)


def team_resources(project: str | None = None, hand: str = "cc") -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.team.infrastructure import TeamYamlRepository
    from oc_app.domains.team.use_cases import resource_candidates
    return resource_candidates(TeamYamlRepository(), project, hand)


def team_roster(*, role: str | None = None, capability: str | None = None,
                division: str | None = None, tier: str | None = None) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.team.infrastructure import TeamYamlRepository
    from oc_app.domains.team.use_cases import roster_query
    return roster_query(TeamYamlRepository(), role=role, capability=capability,
                        division=division, tier=tier)


def team_manifest() -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.team.infrastructure import TeamYamlRepository
    from oc_app.domains.team.use_cases import manifest
    return manifest(TeamYamlRepository())


def team_consult(question: str) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.team.infrastructure import TeamYamlRepository
    from oc_app.domains.team.use_cases import consult
    return consult(TeamYamlRepository(), question)


def goal_resources(*, area_record, goal_record):
    """Build the migrated Goal declaration resource surface.

    Brain supplies its constructive egress projectors.  They remain at the
    authenticated host boundary; declaration lookup and URI semantics now use
    the ``oc_app`` Goal repository.
    """

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import GoalResources, ObjectDbGoalRepository
    # Isolated compatibility tests inject a concrete ObjectDB path.  Production
    # has no such variable and therefore remains Storage-root owned.
    return GoalResources(ObjectDbGoalRepository(os.environ.get("OC_OBJECT_DB_PATH")),
                         area_record=area_record, goal_record=goal_record)


def project_resources(*, project_record, visible_projects):
    """Build migrated Project declaration reads with host security ports."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository, ProjectResources
    return ProjectResources(ObjectDbProjectRepository(), project_record=project_record,
                            visible_projects=visible_projects)


def project_documents(*, project_root):
    """Build safe document reads with Brain-owned materialization lookup."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ProjectDocuments
    return ProjectDocuments(project_root)


def goal_context(slug: str, *, receiver: str = "assistant", budget: int = 12) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.goal.use_cases import compile_goal_context
    return compile_goal_context(ObjectDbGoalRepository().goal(slug), receiver=receiver, budget=budget)


def goal_session(slug: str, *, goal_record, receiver: str = "assistant", budget: int = 12) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.goal.use_cases import compile_goal_session
    goal = ObjectDbGoalRepository().goal(slug)
    return compile_goal_session(goal, subject_projection=goal_record(goal.model_dump(mode="json")),
                                receiver=receiver, budget=budget)


def _goal_repository():
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    return ObjectDbGoalRepository()


def goal_declaration_mutation(name: str, command: dict, *, approval_ref=None,
                              approval_choice=None, approval_source=None,
                              approval_binding=None) -> dict:
    """Run a Goal declaration write through the new use case and old wire receipt.

    Reflection still owns the MCP signature generated from the frozen Goal
    operation specification.  This bridge owns only the implementation swap:
    it preserves the one mutation/audit entry and maps the legacy ``file`` /
    Focus ``document`` receipt rather than exposing repository internals.
    """

    import mutation_contract as mutation
    from oc_app.domains.goal.use_cases.commands import (
        update_focus, update_goal_context, upsert_area, upsert_goal,
    )

    repository = _goal_repository()

    def run():
        if name == "area_upsert":
            result = upsert_area(repository, **command)
            return {"ok": True, "file": result["storage"], "slug": result["slug"],
                    "created": result["created"], "budget": result["budget"],
                    "status": result["status"]}
        if name == "goal_upsert":
            result = upsert_goal(repository, **command)
            return {"ok": True, "file": result["storage"], "slug": result["slug"],
                    "created": result["created"], "area": result["area"],
                    "status": result["status"]}
        if name == "goal_context_update":
            return update_goal_context(repository, **command)
        if name == "focus_update":
            before = repository.focus().model_dump(mode="json")
            result = update_focus(repository, **command)
            document = result["focus"]
            changed = [field for field in ("main_thread", "week_top", "not_doing")
                       if command.get(field) is not None and before.get(field) != document.get(field)]
            return {"ok": True, "file": "storage://oc.object-db#focus",
                    "document": {field: document.get(field) for field in
                                 ("main_thread", "not_doing", "week_top")},
                    "changed": changed}
        raise KeyError(f"unknown Goal declaration operation: {name}")

    target = (f"area://{command['slug']}" if name == "area_upsert" else
              f"goal://{command['slug']}" if name in {"goal_upsert", "goal_context_update"} else
              "goal://focus")
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [target])
        return mutation.execute(name, run)


def project_declaration_mutation(name: str, command: dict, *, approval_ref=None,
                                 approval_choice=None, approval_source=None,
                                 approval_binding=None) -> dict:
    """Compatibility implementation for public Project declaration writes.

    Reflection remains the owner of the frozen MCP schema, approval and audit
    envelope.  Hidden lifecycle transitions deliberately stay with the existing
    Project manager until their distinct runtime protocol has equivalent proof.
    """

    if name not in {"project_upsert", "project_components_update", "project_context_update"}:
        raise KeyError(f"unknown Project declaration operation: {name}")
    import mutation_contract as mutation
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project.models.components import ComponentsConfig
    from oc_app.domains.project.use_cases.commands import replace_components, replace_context, upsert_project

    def run():
        repository = ObjectDbProjectRepository()
        if name == "project_upsert":
            result = upsert_project(repository, ObjectDbGoalRepository(), **command)
            return {"ok": True, "file": result["storage"], "slug": result["slug"],
                    "created": result["created"], "exposure": result["exposure"]}
        if name == "project_components_update":
            result = replace_components(repository, components=ComponentsConfig.model_validate(command["components"]),
                                        slug=command["slug"], expected_revision=command["expected_revision"])
        else:
            result = replace_context(repository, context=command["context"], slug=command["slug"],
                                     expected_revision=command["expected_revision"])
        return {"ok": True, "slug": result["slug"], "revision": result["revision"]}

    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [f"project://{command['slug']}"])
        return mutation.execute(name, run)


# Kept as a narrow named import seam for the already-cut-over upsert route.
project_upsert_mutation = project_declaration_mutation


def team_declaration_mutation(scope: str, name: str, body: str, intent_id=None) -> dict:
    """Apply the frozen ``team_upsert`` façade through Team's oc_app writer.

    The public protocol intentionally remains a scope plus YAML entry body:
    Role and Resource are separate declaration authorities, but exposing their
    internal typed operations would create a second public mutation vocabulary.
    Approval/audit remains with ``declare_api``'s mutation envelope.
    """

    del intent_id  # provenance is already represented by the host audit event.
    import yaml
    import ingress
    from oc_app.domains.team.infrastructure import TeamDeclarationError, TeamDeclarationWriter
    from oc_app.domains.team.use_cases import upsert_resource, upsert_role

    allowed = {
        "role": {"labels", "model", "description", "bind", "metadata"},
        "resource": {"labels", "description", "license", "mcp", "metadata"},
    }
    if scope not in allowed:
        raise ingress.Rejected(f"team 意图的 scope 须是 {sorted(allowed)},得到:{scope!r}")
    if not name:
        raise ingress.Rejected("team 意图缺 slug(= 条目 name;与私域一样,名字即身份)")
    try:
        entry = yaml.safe_load(body)
    except yaml.YAMLError as error:
        raise ingress.Rejected(f"team content 不是合法 YAML:{str(error).splitlines()[0][:120]}") from error
    if not isinstance(entry, dict):
        raise ingress.Rejected("team content 必须是 YAML 映射(条目体,不含 name)")
    if "name" in entry:
        raise ingress.Rejected("content 里不许带 name —— 身份只从 slug 来(单一来源,防两处漂移)")
    unknown = sorted(set(entry) - allowed[scope])
    if unknown:
        raise ingress.Rejected(f"team {scope} 条目含未声明字段:{unknown}")
    try:
        writer = TeamDeclarationWriter()
        if scope == "role":
            result = upsert_role(writer, name, **entry)
        else:
            result = upsert_resource(writer, name, **entry)
    except TeamDeclarationError as error:
        raise ingress.Rejected(str(error)) from error
    return {"ok": True, "file": result["file"], "name": name, "scope": scope,
            "created": result["created"]}


def project_context(slug: str, *, receiver: str = "assistant", budget: int = 12) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project.use_cases import compile_project_context
    return compile_project_context(ObjectDbProjectRepository().project(slug), receiver=receiver, budget=budget)


def project_session(slug: str, *, project_record, receiver: str = "assistant", budget: int = 12) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project.use_cases import compile_project_session
    project = ObjectDbProjectRepository().project(slug)
    return compile_project_session(project, subject_projection=project_record(project.model_dump(mode="json")),
                                   receiver=receiver, budget=budget)


def work_unit_resources(*, authorize, resolve):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import WorkUnitResources
    return WorkUnitResources(authorize=authorize, resolve=resolve)


def artifact_resources(*, find_workitem, authorize, resolve, valid_index):
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ArtifactResources
    return ArtifactResources(find_workitem=find_workitem, authorize=authorize, resolve=resolve,
                             valid_index=valid_index)


def workitem_context(project: str, workitem: str, *, receiver: str = "assistant", budget: int = 12) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.models import make_workitem_ref
    from oc_app.domains.workitem.use_cases import compile_workitem_context
    item = ObjectDbWorkItemRepository().item(make_workitem_ref(project, workitem))
    return compile_workitem_context(item, receiver=receiver, budget=budget)


def workitem_view(workitem_ref: str, *, execution, context_state, repository=None) -> dict:
    """Assemble a WorkItem view without making Backlog or Storage domain code.

    The two callables are host-owned live facts.  ``repository`` is injectable
    solely for an isolated bridge receipt; production uses the central Object
    DB adapter.
    """

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import view_workitem
    selected = repository or ObjectDbWorkItemRepository()
    item = selected.item(workitem_ref)
    return view_workitem(item, execution=execution, context_state=context_state)


def workitem_list(project_ref: str | None = None, *, repository=None) -> dict:
    """List validated WorkItems through the shared Object DB authority."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import list_workitems
    selected = repository or ObjectDbWorkItemRepository()
    return list_workitems(selected.items(project_ref))


def workitem_authorities() -> dict[str, set[str]]:
    """Supply the WorkItem host with current cross-domain reference sets.

    Project and Goal truth are read from their oc_app Object DB repositories;
    Team remains behind its own YAML adapter until that domain's storage move.
    Infra/system identities stay host-owned.  This is a query-only port, not
    an aggregate containment relationship.
    """
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.team.infrastructure import TeamYamlRepository

    projects = {f"project://{item.slug}" for item in ObjectDbProjectRepository().projects()
                if item.status == "active"}
    goals = {f"goal://{item.slug}" for item in ObjectDbGoalRepository().goals()
             if item.status == "active"}
    roster = TeamYamlRepository().roster()
    roles = {f"agent://{row['name']}" for row in roster.get("roles", [])
             if isinstance(row, dict) and row.get("name")}
    roles |= {f"agent://{name}" for name in _repo.system_operator_ids()}
    workflow_refs = set()
    from pathlib import Path
    import yaml
    for path in (Path(_repo.REPO) / "tools" / "script").glob("*.yaml"):
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            continue
        if document.get("name") and isinstance(document.get("tasks"), list):
            workflow_refs.add(f"workflow://{document['name']}")
    return {"project_refs": projects, "goal_refs": goals, "role_refs": roles,
            "hand_refs": _repo.infra_api().hand_refs(),
            "workflow_refs": workflow_refs}


def _workitem_compatibility_error(error: Exception) -> Exception:
    """Translate oc_app persistence/domain failures into the frozen MCP family."""

    from workitem_errors import WorkItemConflict, WorkItemError, WorkItemNotFound, WorkItemValidationError
    if isinstance(error, WorkItemError):
        return error
    if isinstance(error, KeyError):
        return WorkItemNotFound(str(error))
    # The pure aggregate deliberately has no dependency on Brain's error
    # module.  At the host boundary, retain the old distinction: stale or
    # impossible execution state is a conflict; malformed business intent is
    # validation rather than an availability failure.
    if type(error).__name__ == "WorkItemConflictError":
        return WorkItemConflict(str(error))
    if type(error).__name__ == "WorkItemDomainError":
        message = str(error)
        if "terminal WorkItem" in message or "root Card must be done" in message or "failed to archive" in message:
            return WorkItemConflict(message)
        return WorkItemValidationError(message)
    return error


def workitem_update_operation(name: str, command: dict) -> dict:
    """Apply the pure WorkItem CAS update through the shared Object DB.

    This intentionally covers only ``workitem_update``.  Creating a root
    card, terminal transitions, receipts, and retirement are host-runtime
    sagas and stay on their existing ports until each has its own parity
    receipt.
    """

    if name != "workitem_update":
        raise KeyError(f"unknown WorkItem operation: {name}")
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import update_workitem
    from workitem_service import utc_now

    goals = ObjectDbGoalRepository()

    def goal_exists(ref: str) -> bool:
        try:
            goals.goal(ref.removeprefix("goal://"))
        except Exception:  # The legacy authority set treats an unreadable goal as absent.
            return False
        return True

    fields = ("title", "objective", "goal_refs", "success_criteria", "constraints",
              "labels", "execution_policy", "autonomy", "ask")
    try:
        result = update_workitem(
            ObjectDbWorkItemRepository(), workitem_ref=command["workitem_ref"],
            expected_revision=command["expected_revision"], now=utc_now, goal_exists=goal_exists,
            **{field: command.get(field) for field in fields},
        )
    except Exception as error:  # Map only at the Brain compatibility boundary.
        raise _workitem_compatibility_error(error) from error
    # The reflector's established write envelope is ``{ok, entry}``, while
    # the new use case returns a minimal command receipt.  Re-read the
    # aggregate so the public protocol remains byte-for-byte compatible.
    entry = ObjectDbWorkItemRepository().item(result["ref"]).model_dump(mode="json")
    return {"ok": True, "entry": entry}


def workitem_update_mutation(name: str, command: dict, *, approval_ref=None,
                             approval_choice=None, approval_source=None,
                             approval_binding=None) -> dict:
    """Keep Brain's approval/audit envelope around the migrated CAS update."""

    import mutation_contract as mutation
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [command["workitem_ref"]])
        return mutation.execute(name, workitem_update_operation, name, command)


def workitem_ledger_operation(name: str, command: dict) -> dict:
    """Apply one ledger primitive while the Brain facade keeps its combined API."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import acknowledge_ledger, append_ledger
    from workitem_service import utc_now

    repository = ObjectDbWorkItemRepository()
    try:
        if name == "ledger_append":
            result = append_ledger(repository, workitem_ref=command["workitem_ref"],
                                   entries=command.get("entries"), card_ref=command.get("card_ref"),
                                   expected_revision=command["expected_revision"], now=utc_now)
        elif name == "ledger_ack":
            result = acknowledge_ledger(repository, workitem_ref=command["workitem_ref"],
                                        indexes=command.get("indexes"),
                                        expected_revision=command["expected_revision"], now=utc_now)
        else:
            raise KeyError(f"unknown WorkItem ledger operation: {name}")
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    return {"ok": True, "entry": repository.item(result["ref"]).model_dump(mode="json")}


def workitem_create_operation(name: str, command: dict, *, service=None, repository=None,
                              project_exists=None, goal_exists=None) -> dict:
    """Create the aggregate in oc_app, with Context/Backlog retained as host ports."""

    if name != "workitem_create":
        raise KeyError(f"unknown WorkItem operation: {name}")
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import bind_runtime, create_workitem
    from workitem_service import WorkItemService, utc_now

    selected = repository or ObjectDbWorkItemRepository()
    projects, goals = ObjectDbProjectRepository(), ObjectDbGoalRepository()

    def _project_exists(ref: str) -> bool:
        try:
            projects.project(ref.removeprefix("project://"))
        except Exception:
            return False
        return True

    def _goal_exists(ref: str) -> bool:
        try:
            goals.goal(ref.removeprefix("goal://"))
        except Exception:
            return False
        return True

    project_exists = project_exists or _project_exists
    goal_exists = goal_exists or _goal_exists
    fields = ("project_ref", "title", "objective", "goal_refs", "success_criteria", "constraints",
              "labels", "execution_policy", "autonomy", "ask", "request_id", "created_by_ref")
    try:
        result = create_workitem(
            selected, now=utc_now, project_exists=project_exists, goal_exists=goal_exists,
            **{field: command.get(field) for field in fields},
        )
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    entry = selected.item(result["ref"]).model_dump(mode="json")
    if result["deduped"]:
        return {"ok": True, "created": False, "deduped": True, "entry": entry, "workitem": entry}

    runtime = service or WorkItemService()
    # Context creation precedes card binding in the historical saga.  If it
    # fails, the pending aggregate remains as its explicit recovery record.
    runtime._ensure_context_unit(entry, command["created_by_ref"])

    def persist_runtime(manifest, *, binding_state, root_card_ref, last_error):
        saved = bind_runtime(selected, workitem_ref=manifest["ref"], binding_state=binding_state,
                             root_card_ref=root_card_ref, last_error=last_error,
                             expected_revision=manifest["revision"], now=utc_now)
        return selected.item(saved["ref"]).model_dump(mode="json")

    bound = runtime.bind_root_with(entry, persist_runtime=persist_runtime)
    return {"ok": True, "created": True, "deduped": False, "entry": entry, "workitem": bound}


def workitem_create_mutation(name: str, command: dict, *, approval_ref=None,
                             approval_choice=None, approval_source=None,
                             approval_binding=None) -> dict:
    """Keep explicit confirmation/audit around the migrated create saga."""

    import mutation_contract as mutation
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [command["project_ref"]])
        return mutation.execute(name, workitem_create_operation, name, command)


def workitem_bind_runtime_operation(workitem_ref: str, *, binding_state: str,
                                   root_card_ref: str | None, last_error: str | None,
                                   expected_revision: int, repository=None) -> dict:
    """Persist a root-saga outcome through the migrated aggregate repository."""
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import bind_runtime
    from workitem_service import utc_now

    repository = repository or ObjectDbWorkItemRepository()
    try:
        saved = bind_runtime(repository, workitem_ref=workitem_ref,
                             binding_state=binding_state, root_card_ref=root_card_ref,
                             last_error=last_error, expected_revision=expected_revision,
                             now=utc_now)
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    return repository.item(saved["ref"]).model_dump(mode="json")


def workitem_accept_operation(name: str, command: dict, *, repository=None, ports=None) -> dict:
    """Accept through oc_app after Brain has supplied all live evidence ports."""

    if name != "workitem_accept":
        raise KeyError(f"unknown WorkItem operation: {name}")
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import accept_workitem
    from workitem_service import utc_now

    selected = repository or ObjectDbWorkItemRepository()
    ports = _workitem_runtime_ports(
        ports, ("card_done", "orphan_gate", "artifact_index", "receipt", "harvest", "retire_context"))
    try:
        result = accept_workitem(
            selected, workitem_ref=command["workitem_ref"], artifact_index_ref=command["artifact_index_ref"],
            expected_revision=command["expected_revision"], now=utc_now,
            card_done=lambda item: ports["card_done"](item.model_dump(mode="json")),
            orphan_gate=ports["orphan_gate"],
            artifact_index=ports["artifact_index"],
            receipt=lambda item, outcome, actor, evidence: ports["receipt"](item.model_dump(mode="json"), outcome, actor, evidence),
            harvest=lambda item: ports["harvest"](item.model_dump(mode="json")),
            retire_context=lambda item: ports["retire_context"](item.model_dump(mode="json")),
        )
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    entry = selected.item(result["ref"]).model_dump(mode="json")
    return {"ok": True, "entry": entry, "workitem": entry, "receipt": result["receipt"],
            "harvest": result["harvest"], "retired": result["retired"]}


def workitem_accept_mutation(name: str, command: dict, *, approval_ref=None,
                             approval_choice=None, approval_source=None,
                             approval_binding=None) -> dict:
    import mutation_contract as mutation
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [command["workitem_ref"]])
        return mutation.execute(name, workitem_accept_operation, name, command)


def workitem_cancel_operation(name: str, command: dict, *, repository=None, ports=None) -> dict:
    """Cancel only after the host has successfully retired the card subgraph."""

    if name != "workitem_cancel":
        raise KeyError(f"unknown WorkItem operation: {name}")
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import cancel_workitem
    from workitem_service import utc_now

    selected = repository or ObjectDbWorkItemRepository()
    ports = _workitem_runtime_ports(ports, ("cancel_subgraph", "receipt", "retire_context"))
    try:
        result = cancel_workitem(
            selected, workitem_ref=command["workitem_ref"], expected_revision=command["expected_revision"],
            now=utc_now,
            cancel_subgraph=lambda item: ports["cancel_subgraph"](item.model_dump(mode="json")),
            receipt=lambda item, outcome, actor, evidence: ports["receipt"](item.model_dump(mode="json"), outcome, actor, evidence),
            retire_context=lambda item: ports["retire_context"](item.model_dump(mode="json")),
        )
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    entry = selected.item(result["ref"]).model_dump(mode="json")
    return {"ok": True, "entry": entry, "workitem": entry, "execution": result["execution"],
            "receipt": result["receipt"], "retired": result["retired"]}


def workitem_cancel_mutation(name: str, command: dict, *, approval_ref=None,
                             approval_choice=None, approval_source=None,
                             approval_binding=None) -> dict:
    import mutation_contract as mutation
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [command["workitem_ref"]])
        return mutation.execute(name, workitem_cancel_operation, name, command)


def workitem_record_planner(workitem_ref: str, planner_ref: str | None, *, repository=None) -> dict:
    """Persist internal planner provenance without re-entering the legacy Manager."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
    from oc_app.domains.workitem.use_cases import record_planner
    from workitem_service import utc_now

    selected = repository or ObjectDbWorkItemRepository()
    try:
        result = record_planner(selected, workitem_ref=workitem_ref, planner_ref=planner_ref, now=utc_now)
    except Exception as error:
        raise _workitem_compatibility_error(error) from error
    return {"ok": True, "entry": selected.item(result["ref"]).model_dump(mode="json"),
            "deduped": result["deduped"]}


def project_intent_get(node_ref: str) -> dict:
    """Read one Project Intent node through the shared Object DB authority."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    # Legacy ProjectIntent rows omit inapplicable optional fields; keep the
    # public projection faithful to that document representation.
    return ObjectDbProjectIntentRepository().node(node_ref).model_dump(mode="json", exclude_none=True)


def project_intent_graph(project: str) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.models.graph import graph_view
    repository = ObjectDbProjectIntentRepository()
    return graph_view(project, repository.nodes(project))


def project_intent_query(project: str, *, start_refs: list[str] | None = None,
                         kinds: list[str] | None = None, states: list[str] | None = None,
                         depth: int = 1) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.models.graph import query_graph
    repository = ObjectDbProjectIntentRepository()
    return query_graph(project, repository.nodes(project), start_refs=start_refs, kinds=kinds,
                       states=states, depth=depth)


def project_intent_validate(project: str) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.models.graph import graph_errors
    repository = ObjectDbProjectIntentRepository()
    errors = graph_errors(project, repository.nodes(project))
    return {"ok": not errors, "project_ref": "project://%s" % project.removeprefix("project://"),
            "errors": errors}


def project_intent_ask_context(project: str) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.models.graph import ask_context
    repository = ObjectDbProjectIntentRepository()
    return ask_context(project, repository.nodes(project))


def project_intent_dream(project: str) -> dict:
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.models.graph import dream_packet
    repository = ObjectDbProjectIntentRepository()
    return dream_packet(project, repository.nodes(project))


def project_intent_operation(name: str, command: dict) -> dict:
    """Run one Project Intent mutation with legacy runtime ports retained."""

    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    from oc_app.domains.project_intent.use_cases.commands import (
        create_node, patch_node, replace_links, transition_node,
    )
    from workitem_service import utc_now

    repository = ObjectDbProjectIntentRepository()
    projects = ObjectDbProjectRepository()

    def project_exists(ref: str) -> bool:
        try:
            projects.project(ref.removeprefix("project://"))
        except KeyError:
            return False
        return True

    if name == "project_intent_create":
        result = create_node(repository, now=utc_now, project_exists=project_exists, **command)
        return {"ok": True, "file": "storage://oc.object-db#project_intent_node",
                "ref": result["ref"], "created": result["created"],
                "deduped": result["deduped"], "entry": result["entry"]}
    if name == "project_intent_patch":
        result = patch_node(repository, now=utc_now, node_ref=command["node_ref"],
                            expected_revision=command["expected_revision"],
                            **{key: command.get(key) for key in
                               ("title", "body", "truth", "refinement_mode", "ordinal")})
        return {"ok": True, "file": "storage://oc.object-db#project_intent_node",
                "ref": result["ref"], "created": False, "entry": result["entry"]}
    if name == "project_intent_set_links":
        result = replace_links(repository, now=utc_now, node_ref=command["node_ref"],
                               expected_revision=command["expected_revision"],
                               **{key: command.get(key) for key in
                                  ("refined_by", "constrained_by", "supported_by", "conflicts_with", "supersedes")})
        return {"ok": True, "file": "storage://oc.object-db#project_intent_node",
                "ref": result["ref"], "created": False, "entry": result["entry"]}
    transitions = {
        "project_intent_accept": "accepted", "project_intent_reject": "rejected",
        "project_intent_archive": "archived", "project_intent_supersede": "superseded",
    }
    if name in transitions:
        before = repository.node(command["node_ref"])
        result = transition_node(repository, now=utc_now, node_ref=command["node_ref"], to=transitions[name],
                                 expected_revision=command["expected_revision"],
                                 replacement_ref=command.get("replacement_ref"))
        return {"ok": True, "file": "storage://oc.object-db#project_intent_node",
                "ref": result["ref"], "from": before.state, "to": transitions[name],
                "entry": result["entry"]}
    raise KeyError(f"unknown Project Intent operation: {name}")


def project_intent_mutation(name: str, command: dict, *, approval_ref=None,
                            approval_choice=None, approval_source=None,
                            approval_binding=None, created_by_ref=None) -> dict:
    """Apply a Project Intent write under its frozen Host envelope.

    ``created_by_ref`` is Host attribution, never caller input.  It used to be
    supplied invisibly by Citizen reflection; keeping it explicit here is what
    lets the public facade retire that reflection without changing identity or
    idempotency semantics.
    """

    import mutation_contract as mutation
    command = dict(command)
    if name == "project_intent_create":
        if created_by_ref is not None:
            command["created_by_ref"] = created_by_ref
        target = command["project_ref"]
    else:
        from oc_app.domains.project_intent.models.entities import parse_ref
        project, _node = parse_ref(command["node_ref"])
        target = f"project://{project}"
    with mutation.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        mutation.consume_explicit_approval(name, command, [target])
        return mutation.execute(name, project_intent_operation, name, command)
