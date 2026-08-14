"""Operation interface for the Project domain, and the `project-manager` profile
definition.

The only port is egress: `project_record` trimming, brain-mcp's cross-cutting
security boundary, which belongs to no single citizen.

The read surface reads this domain's own truth rather than a derived view. The
sort rule reproduces the previous implementation (filename order, which is
`YamlDir.read()`'s order), so the read output is byte-identical.
"""
from datetime import datetime, timezone

from domain import (
    CitizenError, CitizenNotFound, HumanConfirmation, Manager, ValidatorSpec, cas, compile, read,
    transition, write,
)
from project.model import Project
from project.context import ProjectContext

# Post-write validation: project's own cross-table check.
_WRITE_VALIDATORS = (
    ValidatorSpec("project", ("project/project-ops/validate_project_objects.py",)),
)

# Refresh the derived view after a successful write: it is the only read point
# downstream, and CI's in-sync gate goes red if it is stale.
def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _server(existing, expected_revision):
    if existing is not None and expected_revision is None:
        raise CitizenError("expected_revision is required for an existing object")
    now = _now()
    return {"owner_ref": (existing or {}).get("owner_ref") or "principal://founder",
            "revision": 1 if existing is None else expected_revision + 1,
            "created_at": (existing or {}).get("created_at") or now,
            "updated_at": now}


_PORTS = {"project_record": None, "context_pack": None, "session_envelope": None,
          "visible_projects": None, "project_document": None}


def configure_ports(**kw):
    """brain-mcp injects the egress trimmer at registration time."""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _shape(row, visibility):
    port = _PORTS.get("project_record")
    if port is None:
        raise CitizenError("project_record port is not configured")
    return port(row, visibility=visibility)


def _rows():
    """Normalized rows; the truth is `Project.normalized()` and this is just a short name."""
    return Project.normalized()


def _visible(visibility):
    """A non-founder sees only `exposure: public` projects.

    Row-level visibility, not the same as `visibility="founder"`, which decides
    whether a whole resource is listed at all. Both come from the `visibility`
    brain-mcp passes in, but they act at different granularities.
    """
    rows = _rows()
    visible = _PORTS.get("visible_projects")
    if visible is None:
        raise CitizenError("Project scope is not configured")
    allowed = set(visible())
    return [row for row in rows if row.get("slug") in allowed]


class ProjectManager(Manager, owns=[Project], context=ProjectContext(),
                     profile="project-manager", domain="project",
                     manifest={
                         "title": "Project",
                         "summary": "项目身份、归属 Area/Goal、成员可见性与物化落点的声明域。",
                         "truth_kind": "sqlite-store",
                         "truth_paths": ["storage://oc.object-db#project",
                                         "storage://oc.object-db#project_member"],
                         "truth_extra_paths": ["project/documents/schemas/*.json",
                                               "project/documents/templates/*/*.md"],
                         "public_read_boundary": "project/model.py",
                         "providers": ["brain-mcp/domains/project/project_resources.py"],
                         "api_bindings": ["brain-mcp/app/project_resources_api.py"],
                         "mutation_api_binding": "brain-mcp/app/declare_api.py",
                         "hand": "hermes",
                         "skills": ["project-governance"],
                         "manager_note": "project-learner 是只读组合诊断,不是 Project 写 manager。",
                         # The schema-coverage and lifecycle gates previously had no scheduler.
                         "ops": {"validate": ["python3 project/materialize/model/validate_projects.py",
                                              "python3 project/project-ops/selftest_schema_coverage.py",
                                              "python3 project/project-ops/selftest_lifecycle.py"],
                                 "checkup": ["python3 project/project-ops/checkup.py"],
                                 "materialize": ["python3 project/materialize/compile/apply.py"]},
                         "commands": [{"name": "project", "purpose": "explicit-domain-entry",
                                       "phases": ["inspect", "propose", "mutate",
                                                  "validate", "materialize"],
                                       "status": "implemented"}],
                         "disclosure_l2": ["project://index", "project://{project}",
                                           "project://{project}/context",
                                           "project://{project}/session",
                                           "repo://{project}/{path}"],
                     }):
    """OC's project declaration domain: identity, owning Area/Goal, member visibility
    and materialization target.

    Delivers: draft Project declaration changes, or the validation report after
    `project_upsert`. Does not change exposure (a one-way door, edited by hand), does
    not do portfolio-level diagnosis, and does not touch project execution state.
    """

    # ── @read ────────────────────────────────────────────────────────────
    # Definition order load-bears: static addresses first, then template instances.
    @read(address="project://index", name="project-index",
          title="Project declaration index", list_title="项目声明索引")
    def index(self, visibility="founder"):
        """Project roster: ownership, category and visibility."""
        records = [_shape(row, visibility) for row in _visible(visibility)]
        return {"count": len(records), "projects": records}

    @read(address="project://{project}", name="project-declaration",
          title="Project declaration",
          listing=lambda visibility="founder": [
              (row["slug"], "项目声明 · %s" % (row.get("title") or row["slug"]))
              for row in _visible(visibility) if row.get("slug")])
    def project(self, project: str, visibility="founder"):
        """One project declaration."""
        for row in _visible(visibility):
            if row.get("slug") == project:
                return _shape(row, visibility)
        raise KeyError("project://%s" % project)

    @read(address="project://{project}/context", name="project-context",
          title="Compiled Project context")
    def project_context(self, project: str, visibility="founder"):
        """One deterministic Project ContextPack after row-level visibility checks."""
        if not any(row.get("slug") == project for row in _visible(visibility)):
            raise KeyError("project://%s/context" % project)
        port = _PORTS.get("context_pack")
        if port is None:
            raise CitizenError("Project context compiler is not configured")
        return port(ProjectContext(), Project.get(project), visibility)

    @read(address="project://{project}/session", name="project-session",
          title="Compiled Project session")
    def project_session(self, project: str, visibility="founder"):
        """Compile the selected Project through the shared SessionEnvelope boundary."""
        rows = [row for row in _visible(visibility) if row.get("slug") == project]
        if not rows:
            raise KeyError("project://%s/session" % project)
        port = _PORTS.get("session_envelope")
        if port is None:
            raise CitizenError("Project session compiler is not configured")
        return port(ProjectContext(), Project.get(project), visibility,
                    _shape(rows[0], visibility))

    @read(address="repo://{project}/{path}", name="project-document",
          title="Project document", mime="text/plain",
          audience=("user", "assistant"), priority=0.8)
    def project_document(self, project: str, path: str, visibility="founder"):
        """Read one authorized document from this Project's materialized repo."""
        if not any(row.get("slug") == project for row in _visible(visibility)):
            raise KeyError("repo://%s/%s" % (project, path))
        port = _PORTS.get("project_document")
        if port is None:
            raise CitizenError("Project document Resource is not configured")
        return port(project, path)

    # ── @write ───────────────────────────────────────────────────────────
    @write(target=Project,
           fields=("title", "category", "area", "division", "goals", "members", "description"),
            precondition=cas(),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
            writes=("storage://oc.object-db#project",))
    def project_upsert(self, slug: str, description: str = None, title: str = None,
                       category: str = None, division: str = None, area: str = None,
                       goals: list = None, members: list = None,
                       expected_revision: int | None = None):
        """Create or change a project declaration in the central Object DB.

        Idempotent upsert. `exposure` cannot be set here: it is a one-way door on
        data scope, changed only by the founder, and an existing project's exposure
        is preserved as-is.

        `area` is the owning area: single-valued, required on create — an unowned
        project is an attention black hole. `goals` are the goals served:
        many-to-many, optional, may cross areas. `members` is who can *see* this
        project (visibility, not ownership); not given keeps the current value,
        while an explicit empty array partitions it to nobody, which is not the same
        as never declaring it.
        """
        existing = next((r for r in _rows() if r.get("slug") == slug), None)
        result = Project.upsert(slug, {
            "title": (title or (existing or {}).get("title") or slug)[:80],
            "category": category or (existing or {}).get("category") or "lab",
            "area": area,
            "division": division,
            "goals": list(goals) if goals else None,
            "members": list(members) if members is not None else None,
            "description": description,
        }, expected=expected_revision, server=_server(existing, expected_revision))
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"], "exposure": entry["exposure"]}

    # ── @transition: the exit axis ───────────────────────────────────────
    #
    # All three are `exposure="hidden"`. By the intake-vs-mutation criterion,
    # ending or pausing a project is a mutation: cockpit-only, out of the L3 stage
    # sheet. A hand seeing "shut this line down" in its stage sheet gains an option,
    # not help with the task in front of it.

    @transition(target=Project, state_field="status", to="archived",
                from_=("active", "paused"), exposure="hidden",
                precondition=cas(),
                approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
                writes=("storage://oc.object-db#project",))
    def project_archive(self, slug: str, expected_revision: int):
        """Archive a project: it is finished, or it is not being done.

        An exit state is not a deletion: the declaration stays in `project/core/`
        and `project://<slug>` still reads. What disappears is its place in the
        closed set — the answer to "should new things still go into it".

        There is no un-archive path. A reversible terminal state is not terminal.
        For "not for now", use `project_pause`, which is reversible.
        """
        old = next((row for row in _rows() if row.get("slug") == slug), None)
        if old is None:
            raise CitizenNotFound("project://%s" % slug)
        return Project.transition(slug, expected=expected_revision,
                                  bump=_server(old, expected_revision))

    @transition(target=Project, state_field="status", to="paused",
                from_=("active",), exposure="hidden",
                precondition=cas(),
                approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
                writes=("storage://oc.object-db#project",))
    def project_pause(self, slug: str, expected_revision: int):
        """Pause a line: not for now, and reversible.

        A paused project stays out of the closed set — pausing means "don't put new
        things in for now". It differs from archiving in exactly one way, and that
        one way is everything: this one comes back.
        """
        old = next((row for row in _rows() if row.get("slug") == slug), None)
        if old is None:
            raise CitizenNotFound("project://%s" % slug)
        return Project.transition(slug, expected=expected_revision,
                                  bump=_server(old, expected_revision))

    @transition(target=Project, state_field="status", to="active",
                from_=("paused",), exposure="hidden",
                precondition=cas(),
                approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
                writes=("storage://oc.object-db#project",))
    def project_resume(self, slug: str, expected_revision: int):
        """Resume a paused line.

        `from_=("paused",)` rather than any source: there is deliberately no way
        back from archived, held by the base's from_ gate rather than by memory.
        """
        old = next((row for row in _rows() if row.get("slug") == slug), None)
        if old is None:
            raise CitizenNotFound("project://%s" % slug)
        return Project.transition(slug, expected=expected_revision,
                                  bump=_server(old, expected_revision))

    @write(target=Project, fields=("context",), precondition=cas(),
            approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
            writes=("storage://oc.object-db#project",))
    def project_context_update(self, slug: str, context: dict,
                               expected_revision: int):
        """Narrow one Project context configuration under host-level CAS."""
        existing = next((row for row in _rows() if row.get("slug") == slug), None)
        if existing is None:
            raise KeyError("project://%s" % slug)
        result = Project.upsert(slug, {"context": context}, expected=expected_revision,
                                server=_server(existing, expected_revision))
        return {"ok": True, "slug": slug, "revision": result["entry"]["revision"]}

    # ── @compile ─────────────────────────────────────────────────────────
    @compile(gate=lambda mgr: bool(_rows()))
    def review(self):
        """Material for reviewing the Project→Area→Goal chain: unowned projects, broken
        links, and live projects under an archived area."""
        raise NotImplementedError(
            "review 的方法体不在 A2 范围(同 goal 的 review)。本步只落 kind 与反射。")
