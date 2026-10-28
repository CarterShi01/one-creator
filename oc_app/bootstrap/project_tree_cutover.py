"""Explicit Area/Goal/legacy-Project to Project Tree cutover.

The service never calls this module on startup. Operators must plan, approve
the exact digest, apply, and verify. Legacy rows stay in place as read-only
migration evidence; only the Project authority and additive Project Resources
are changed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from storage import FileConflict, OpenVikingStore
from storage.relational import SQLiteFactory

from oc_app.modules.authorization.adapters import SqlAuthorizationRepository
from oc_app.modules.authorization.application.service import membership_id
from oc_app.modules.authorization.domain.model import ResourceScope, ScopeMembership
from oc_app.modules.project.domain import Project


FORMAT_VERSION = 1
MARKER_ID = 1
ResourceBody = str | bytes


def _canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _resource_bytes(value: ResourceBody) -> bytes:
    return value if isinstance(value, bytes) else value.encode("utf-8")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _full_row(row: Any, *, key: str, indexed: tuple[str, ...]) -> dict[str, Any]:
    value = json.loads(row["doc"])
    value[key] = row[key]
    for name in indexed:
        value[name] = row[name]
    return value


def _legacy_project(value: dict[str, Any]) -> tuple[Project, bool]:
    candidate = dict(value)
    legacy = any(name in candidate for name in ("area", "category", "division", "goals", "members"))
    tags = set(str(tag) for tag in candidate.pop("tags", []) or [])
    types = set(str(item) for item in candidate.pop("types", []) or [])
    legacy_type_tags = tags & {"area", "goal"}
    legacy = legacy or bool(legacy_type_tags)
    types.update(legacy_type_tags)
    tags.difference_update({"area", "goal"})
    area = candidate.pop("area", None)
    category = candidate.pop("category", None)
    division = candidate.pop("division", None)
    goals = candidate.pop("goals", None) or []
    candidate.pop("members", None)
    candidate.setdefault("parent", area)
    if category:
        tags.add(f"category:{category}")
    if division:
        tags.add(f"division:{division}")
    tags.update(f"goal:{goal}" for goal in goals)
    candidate["types"] = sorted(types)
    candidate["tags"] = sorted(tags)
    return Project.model_validate(candidate), legacy


def _area_project(value: dict[str, Any]) -> Project:
    status = value.get("status")
    if status not in {"active", "paused", "archived"}:
        raise ValueError(f"Area {value.get('slug')!r} has unsupported status {status!r}")
    return Project(
        slug=value["slug"], title=value["title"], description=value["why"],
        types=["area"], tags=["source:area"], status=status,
        owner_ref=value["owner_ref"], revision=1,
        created_at=value["created_at"], updated_at=value["updated_at"],
    )


def _goal_project(value: dict[str, Any]) -> Project:
    legacy_status = value.get("status")
    if legacy_status not in {"active", "done", "dropped"}:
        raise ValueError(f"Goal {value.get('slug')!r} has unsupported status {legacy_status!r}")
    return Project(
        slug=value["slug"], title=value["title"], description=value["why"],
        parent=value["area"], types=["goal"],
        tags=["source:goal", f"state:{legacy_status}"],
        status="active" if legacy_status == "active" else "archived",
        owner_ref=value["owner_ref"], revision=1,
        created_at=value["created_at"], updated_at=value["updated_at"],
    )


def _focus_project(value: dict[str, Any]) -> Project:
    return Project(
        slug="focus", title="Current Focus", description=value["main_thread"],
        tags=["focus", "source:focus"], owner_ref=value["owner_ref"], revision=1,
        created_at=value["created_at"], updated_at=value["updated_at"],
    )


def _overview(kind: str, value: dict[str, Any]) -> str:
    if kind == "area":
        objects = "\n".join(f"- {item}" for item in value.get("objects") or []) or "- （未声明）"
        return (
            f"# {value['title']}\n\n"
            f"> type: area · migrated from area://{value['slug']}\n\n"
            f"## Why\n\n{value['why']}\n\n"
            f"## Standard\n\n{value['standard']}\n\n"
            f"## Attention budget\n\n{value['budget']}%\n\n"
            f"## Objects\n\n{objects}\n"
        )
    success = "\n".join(f"- {item}" for item in value.get("success") or []) or "- （未声明）"
    return (
        f"# {value['title']}\n\n"
        f"> type: goal · migrated from goal://{value['slug']}\n\n"
        f"## Why\n\n{value['why']}\n\n"
        f"## Horizon\n\n{value['horizon']}\n\n"
        f"## Success\n\n{success}\n"
    )


def _same_migrated_project(current: Project, generated: Project) -> bool:
    """Allow only the exact target written by an earlier idempotent apply."""
    return current.model_dump(mode="json") == generated.model_dump(mode="json")


@dataclass(frozen=True, slots=True)
class ProjectTreePlan:
    source_digest: str
    target_digest: str
    counts: dict[str, int]
    blockers: tuple[str, ...]
    targets: tuple[Project, ...] = field(repr=False)
    legacy_project_slugs: tuple[str, ...] = field(repr=False)
    resources: tuple[tuple[str, str, ResourceBody], ...] = field(repr=False)
    access: tuple[tuple[str, str, str, str], ...] = field(repr=False)

    @property
    def approved_digest(self) -> str:
        return _digest({
            "format": f"project-tree-cutover/{FORMAT_VERSION}",
            "source_digest": self.source_digest,
            "target_digest": self.target_digest,
            "blockers": self.blockers,
        })

    def receipt(self) -> dict[str, Any]:
        return {
            "format": f"project-tree-cutover/{FORMAT_VERSION}",
            "source_digest": self.source_digest,
            "target_digest": self.target_digest,
            "approved_digest": self.approved_digest,
            "counts": dict(self.counts),
            "blockers": list(self.blockers),
        }


class ProjectTreeCutover:
    def __init__(self, factory: SQLiteFactory, *, content: OpenVikingStore | None = None,
                 memory_owner_ref: str = "principal://founder", authorization: Any | None = None,
                 tenant_id: str = "oc", clock=_utc_now) -> None:
        self.factory = factory
        self.content = content
        self.memory_owner_ref = memory_owner_ref
        self.authorization = authorization
        self.tenant_id = tenant_id
        self.clock = clock

    def plan(self) -> ProjectTreePlan:
        with self.factory.read() as connection:
            area_rows = [
                _full_row(row, key="slug", indexed=("owner_ref", "status", "revision", "created_at", "updated_at"))
                for row in connection.execute("SELECT * FROM area ORDER BY slug")
            ]
            goal_rows = [
                _full_row(row, key="slug", indexed=("owner_ref", "area", "status", "revision", "created_at", "updated_at"))
                for row in connection.execute("SELECT * FROM goal ORDER BY slug")
            ]
            project_rows = [
                _full_row(row, key="slug", indexed=("owner_ref", "status", "exposure", "revision", "created_at", "updated_at"))
                for row in connection.execute("SELECT * FROM project ORDER BY slug")
            ]
            focus_row = connection.execute("SELECT * FROM focus WHERE id='current'").fetchone()
            focus_rows = ([
                _full_row(
                    focus_row, key="id",
                    indexed=("owner_ref", "revision", "created_at", "updated_at"),
                )
            ] if focus_row is not None else [])

        targets: dict[str, Project] = {}
        legacy_slugs: list[str] = []
        blockers: list[str] = []
        for value in project_rows:
            project, legacy = _legacy_project(value)
            targets[project.slug] = project
            if legacy:
                legacy_slugs.append(project.slug)

        resources: list[tuple[str, str, ResourceBody]] = []
        access_kinds: dict[str, str] = {}
        for kind, rows, build in (
            ("area", area_rows, _area_project),
            ("goal", goal_rows, _goal_project),
        ):
            for value in rows:
                generated = build(value)
                current = targets.get(generated.slug)
                if current is not None and not _same_migrated_project(current, generated):
                    blockers.append(f"slug_conflict:{kind}:{generated.slug}")
                    continue
                targets[generated.slug] = generated
                access_kinds[generated.slug] = "shared"
                resources.append((
                    generated.slug,
                    f"content/projects/{generated.slug}/resources/overview.md",
                    _overview(kind, value),
                ))
                if kind == "goal" and self.content is not None:
                    source_root = f"content/goals/{generated.slug}/context"
                    for relative, body in self._content_files(source_root):
                        resources.append((
                            generated.slug,
                            f"content/projects/{generated.slug}/resources/goal-context/{relative}",
                            body,
                        ))

        for value in focus_rows:
            generated = _focus_project(value)
            current = targets.get(generated.slug)
            if current is not None and not _same_migrated_project(current, generated):
                blockers.append("slug_conflict:focus:focus")
                continue
            targets[generated.slug] = generated
            access_kinds[generated.slug] = "shared"
            resources.extend((
                (
                    generated.slug,
                    "content/projects/focus/resources/focus.json",
                    _canonical({
                        "main_thread": value["main_thread"],
                        "week_top": value.get("week_top") or [],
                        "not_doing": value.get("not_doing") or [],
                        "mainline_ref": "project://focus",
                        "weekly_refs": [],
                    }),
                ),
                (
                    generated.slug,
                    "content/projects/focus/resources/overview.md",
                    "# Current Focus\n\n## Main thread\n\n"
                    + str(value["main_thread"])
                    + "\n\n## This week\n\n"
                    + ("\n".join(f"- {item}" for item in value.get("week_top") or []) or "- （未声明）")
                    + "\n\n## Not doing\n\n"
                    + ("\n".join(f"- {item}" for item in value.get("not_doing") or []) or "- （未声明）")
                    + "\n",
                ),
            ))

        global_memory = (
            self._content_files("content/memory/global")
            if self.content is not None else []
        )
        desk_resources = (
            [row for row in self._content_files("content/desk")
             if not row[0].startswith("projects/")]
            if self.content is not None else []
        )
        if global_memory or desk_resources:
            stable_time = max(
                (str(row.get("updated_at") or row.get("created_at") or "")
                 for row in (*area_rows, *goal_rows, *project_rows)),
                default="1970-01-01T00:00:00Z",
            ) or "1970-01-01T00:00:00Z"
            memory_project = Project(
                slug="memory", title="Memory",
                description="Long-term memory migrated into the Project tree.",
                tags=sorted({"knowledge", "memory", "source:memory"}
                            | ({"source:desk"} if desk_resources else set())),
                owner_ref=self.memory_owner_ref, revision=1,
                created_at=stable_time, updated_at=stable_time,
            )
            current = targets.get(memory_project.slug)
            if current is not None and not _same_migrated_project(current, memory_project):
                blockers.append("slug_conflict:memory:memory")
            else:
                targets[memory_project.slug] = memory_project
                access_kinds[memory_project.slug] = "owners"
                for relative, body in global_memory:
                    resources.append((
                        memory_project.slug,
                        f"content/projects/memory/resources/global/{relative}",
                        body,
                    ))
                for relative, body in desk_resources:
                    resources.append((
                        memory_project.slug,
                        f"content/projects/memory/resources/desk/{relative}",
                        body,
                    ))

        legacy_project_documents = 0
        legacy_project_memory = 0
        legacy_task_resources = 0
        if self.content is not None:
            # Copy every legacy Project-owned byte into its single physical
            # Project tree. Sources remain untouched as rollback evidence.
            for slug in sorted(targets):
                for relative, body in self._content_files(
                    f"content/desk/projects/{slug}/documents"
                ):
                    resources.append((
                        slug, f"content/projects/{slug}/documents/{relative}", body,
                    ))
                    legacy_project_documents += 1
                for relative, body in self._content_files(
                    f"content/memory/projects/{slug}"
                ):
                    parts = relative.split("/")
                    if len(parts) >= 4 and parts[0] == "tasks" and parts[2] == "context":
                        resources.append((
                            slug,
                            f"content/projects/{slug}/work/tasks/{parts[1]}/context/"
                            + "/".join(parts[3:]),
                            body,
                        ))
                        legacy_task_resources += 1
                    else:
                        resources.append((
                            slug, f"content/projects/{slug}/resources/memory/{relative}", body,
                        ))
                        legacy_project_memory += 1

        # One deterministic target may be discovered through more than one
        # legacy view. Equal bytes are harmless; divergent bytes are a review
        # blocker and are never resolved by ordering.
        unique_resources: dict[str, tuple[str, str, ResourceBody]] = {}
        for slug, path, body in resources:
            previous = unique_resources.get(path)
            if previous is not None and _resource_bytes(previous[2]) != _resource_bytes(body):
                blockers.append(f"resource_source_conflict:{path}")
                continue
            unique_resources[path] = (slug, path, body)
        resources = [unique_resources[path] for path in sorted(unique_resources)]

        if self.content is not None:
            for _slug, path, body in resources:
                try:
                    encoded = _resource_bytes(body)
                    row = self.content.read(path, byte_budget=len(encoded) + 1)
                except FileNotFoundError:
                    continue
                if row["truncated"] or row["data"] != encoded:
                    blockers.append(f"resource_conflict:{path}")

        known = set(targets)
        for project in targets.values():
            if project.parent is not None and project.parent not in known:
                blockers.append(f"missing_parent:{project.slug}:{project.parent}")
        for project in targets.values():
            visited = {project.slug}
            parent = project.parent
            while parent is not None and parent in targets:
                if parent in visited:
                    blockers.append(f"parent_cycle:{project.slug}:{parent}")
                    break
                visited.add(parent)
                parent = targets[parent].parent

        access: list[tuple[str, str, str, str]] = []
        authority_state = (
            self.authorization.authority_state()
            if self.authorization is not None else None
        )
        if authority_state == "active" and access_kinds:
            tenant_ref = f"tenant://{self.tenant_id}"
            memberships = tuple(
                row for row in self.authorization.memberships_for_scope(
                    self.tenant_id, tenant_ref,
                ) if row.status == "active"
            )
            tenant_owners = tuple(sorted(
                row.principal_id for row in memberships if row.role == "owner"
            ))
            if not tenant_owners:
                blockers.append("authorization:no_active_tenant_owner")
            for slug, audience in sorted(access_kinds.items()):
                selected = (
                    memberships if audience == "shared"
                    else tuple(row for row in memberships if row.role == "owner")
                )
                for membership in selected:
                    access.append((
                        slug, membership.principal_id,
                        "owner" if membership.role == "owner" else "editor",
                        targets[slug].created_at,
                    ))
        elif authority_state not in (None, "active"):
            blockers.append(f"authorization:unsupported_state:{authority_state}")

        source = {
            "format": f"project-tree-source/{FORMAT_VERSION}",
            "areas": area_rows,
            "goals": goal_rows,
            "focus": focus_rows,
            # Project semantics are normalized so apply is idempotent even
            # though the physical legacy JSON representation changes.
            "projects": [
                project.model_dump(mode="json")
                for project in sorted(targets.values(), key=lambda item: item.slug)
            ],
            "resources": [
                {"slug": slug, "path": path, "sha256": hashlib.sha256(_resource_bytes(body)).hexdigest()}
                for slug, path, body in resources
            ],
            "access": [
                {"slug": slug, "principal_id": principal, "role": role, "at": at}
                for slug, principal, role, at in access
            ],
        }
        target_documents = [
            project.model_dump(mode="json")
            for project in sorted(targets.values(), key=lambda item: item.slug)
        ]
        return ProjectTreePlan(
            source_digest=_digest(source), target_digest=_digest(target_documents),
            counts={
                "areas": len(area_rows), "goals": len(goal_rows), "focus": len(focus_rows),
                "desk_resources": len(desk_resources),
                "legacy_project_documents": legacy_project_documents,
                "legacy_project_memory": legacy_project_memory,
                "legacy_task_resources": legacy_task_resources,
                "projects_before": len(project_rows), "projects_after": len(targets),
                "legacy_projects": len(legacy_slugs), "resources": len(resources),
                "access_projects": len(access_kinds) if authority_state == "active" else 0,
                "access_memberships": len(access),
            },
            blockers=tuple(sorted(set(blockers))),
            targets=tuple(sorted(targets.values(), key=lambda item: item.slug)),
            legacy_project_slugs=tuple(sorted(legacy_slugs)),
            resources=tuple(resources),
            access=tuple(access),
        )

    def apply(self, plan: ProjectTreePlan, *, approved_digest: str) -> dict[str, Any]:
        if approved_digest != plan.approved_digest:
            raise ValueError("Project Tree apply requires the exact approved digest")
        if plan.blockers:
            raise ValueError("Project Tree plan has blockers")
        checked = self.plan()
        if checked.source_digest != plan.source_digest or checked.target_digest != plan.target_digest:
            raise ValueError("Project Tree source changed; re-plan required")
        if self.content is None and plan.resources:
            raise ValueError("Project Tree content provider is required")

        # Additive content writes are idempotent. A mismatch is never
        # overwritten: it may be a person's edit or an interrupted foreign run.
        for _slug, path, body in plan.resources:
            self._write_exact(path, _resource_bytes(body))

        applied_at = self.clock()
        targets = {project.slug: project for project in plan.targets}
        legacy = set(plan.legacy_project_slugs)
        with self.factory.uow() as unit:
            connection = unit.connection
            for slug, project in targets.items():
                current = connection.execute(
                    "SELECT revision FROM project WHERE slug=?", (slug,),
                ).fetchone()
                encoded = self._encode(project)
                if current is None:
                    names = tuple(encoded)
                    connection.execute(
                        f"INSERT INTO project({','.join(names)}) VALUES({','.join('?' for _ in names)})",
                        tuple(encoded[name] for name in names),
                    )
                elif slug in legacy:
                    # This is a representation cutover, not a business edit;
                    # preserve CAS revision and timestamps exactly.
                    connection.execute(
                        "UPDATE project SET doc=? WHERE slug=?",
                        (encoded["doc"], slug),
                    )
            marker = connection.execute(
                "SELECT source_digest,state FROM project_tree_cutover WHERE id=?", (MARKER_ID,),
            ).fetchone()
            receipt = plan.receipt()
            if marker is None:
                connection.execute(
                    "INSERT INTO project_tree_cutover(id,state,source_digest,format_version,applied_at,doc) "
                    "VALUES(?,?,?,?,?,?)",
                    (MARKER_ID, "active", plan.source_digest, FORMAT_VERSION, applied_at,
                     _canonical(receipt)),
                )
            elif marker["source_digest"] != plan.source_digest:
                raise ValueError("another Project Tree cutover is already recorded")
            else:
                connection.execute(
                    "UPDATE project_tree_cutover SET state='active',applied_at=?,doc=? WHERE id=?",
                    (applied_at, _canonical(receipt), MARKER_ID),
                )
            unit.commit()
        self._apply_access(plan)
        return {**plan.receipt(), "status": "active", "applied_at": applied_at}

    def verify(self, plan: ProjectTreePlan) -> dict[str, Any]:
        current = self.plan()
        if current.blockers or current.target_digest != plan.target_digest:
            raise ValueError("Project Tree target equivalence failed")
        for _slug, path, body in plan.resources:
            if self.content is None:
                raise ValueError("Project Tree content provider is required")
            encoded = _resource_bytes(body)
            row = self.content.read(path, byte_budget=len(encoded) + 1)
            if row["truncated"] or row["data"] != encoded:
                raise ValueError("Project Tree Resource equivalence failed")
        with self.factory.read() as connection:
            marker = connection.execute(
                "SELECT * FROM project_tree_cutover WHERE id=?", (MARKER_ID,),
            ).fetchone()
        if marker is None or marker["state"] != "active" or marker["source_digest"] != plan.source_digest:
            raise ValueError("Project Tree activation marker is missing or mismatched")
        self._verify_access(plan)
        return {**plan.receipt(), "status": "equivalent"}

    def status(self) -> dict[str, Any]:
        with self.factory.read() as connection:
            row = connection.execute(
                "SELECT * FROM project_tree_cutover WHERE id=?", (MARKER_ID,),
            ).fetchone()
        if row is None:
            return {"status": "not-applied", "format_version": FORMAT_VERSION}
        return {
            "status": row["state"], "format_version": row["format_version"],
            "source_digest": row["source_digest"], "applied_at": row["applied_at"],
            "receipt": json.loads(row["doc"]),
        }

    def _write_exact(self, path: str, data: bytes) -> None:
        assert self.content is not None
        try:
            current = self.content.read(path, byte_budget=len(data) + 1)
        except FileNotFoundError:
            self.content.write(path, data, create_only=True, max_bytes=1_048_576)
            return
        if current["truncated"] or current["data"] != data:
            raise FileConflict(f"Project Tree target Resource differs: {path}")

    def _apply_access(self, plan: ProjectTreePlan) -> None:
        if not plan.access:
            return
        if self.authorization is None or self.authorization.authority_state() != "active":
            raise ValueError("Project Tree Authorization authority changed; re-plan required")
        by_project: dict[str, list[tuple[str, str, str]]] = {}
        for slug, principal_id, role, at in plan.access:
            by_project.setdefault(slug, []).append((principal_id, role, at))
        for slug, assignments in sorted(by_project.items()):
            scope_ref = f"project://{slug}"
            scope = self.authorization.get_scope(self.tenant_id, scope_ref)
            if scope is None:
                owners = [row for row in assignments if row[1] == "owner"]
                if not owners:
                    raise ValueError(f"Project Tree access has no owner: {slug}")
                principal_id, _role, at = owners[0]
                scope = ResourceScope.project(self.tenant_id, slug, now=at)
                owner = ScopeMembership(
                    membership_id(self.tenant_id, scope_ref, principal_id),
                    self.tenant_id, "project", scope_ref, principal_id, "owner",
                    "active", 1, at, at,
                )
                self.authorization.provision_project(scope, owner)
            for principal_id, role, at in assignments:
                current = self.authorization.membership(
                    self.tenant_id, scope_ref, principal_id,
                )
                desired_role = (
                    "owner" if current is not None and current.role == "owner" else role
                )
                if current is not None and current.role == desired_role and current.status == "active":
                    continue
                desired = ScopeMembership(
                    membership_id(self.tenant_id, scope_ref, principal_id),
                    self.tenant_id, "project", scope_ref, principal_id, desired_role,
                    "active", 1 if current is None else current.revision + 1,
                    at if current is None else current.created_at, at,
                )
                self.authorization.save_membership(
                    desired, expected_revision=None if current is None else current.revision,
                )

    def _verify_access(self, plan: ProjectTreePlan) -> None:
        if not plan.access:
            return
        if self.authorization is None or self.authorization.authority_state() != "active":
            raise ValueError("Project Tree Authorization authority is unavailable")
        for slug, principal_id, role, _at in plan.access:
            scope_ref = f"project://{slug}"
            scope = self.authorization.get_scope(self.tenant_id, scope_ref)
            membership = self.authorization.membership(
                self.tenant_id, scope_ref, principal_id,
            )
            role_ok = membership is not None and (
                membership.role == role or (role == "editor" and membership.role == "owner")
            )
            if scope is None or scope.status != "active" or not role_ok or membership.status != "active":
                raise ValueError(f"Project Tree Authorization equivalence failed: {scope_ref}")

    def _content_files(self, root: str) -> list[tuple[str, bytes]]:
        """Return one bounded, stable recursive text snapshot below ``root``."""
        assert self.content is not None
        try:
            first = self.content.list(root, limit=4097)
        except FileNotFoundError:
            return []
        todo = [(root, "", first)]
        result: list[tuple[str, bytes]] = []
        total = 0
        while todo:
            current, relative_root, rows = todo.pop()
            for row in rows:
                relative = f"{relative_root}/{row['name']}".strip("/")
                if row["kind"] == "directory":
                    children = self.content.list(row["path"], limit=4097)
                    todo.append((row["path"], relative, children))
                    continue
                value = self.content.read(
                    row["path"], byte_budget=self.content.config.max_file_bytes + 1,
                )
                if value["truncated"]:
                    raise ValueError(f"Project Tree source exceeds file limit: {row['path']}")
                data = value["data"]
                total += len(data)
                result.append((relative, data))
                if len(result) > 4096 or total > 64 * 1024 * 1024:
                    raise ValueError("Project Tree content snapshot exceeds 4096 files / 64 MiB")
        return sorted(result)

    @staticmethod
    def _encode(project: Project) -> dict[str, Any]:
        document = project.model_dump(mode="json", exclude_none=True)
        for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at"):
            document.pop(name, None)
        return {
            "slug": project.slug, "owner_ref": project.owner_ref,
            "status": project.status, "exposure": project.exposure,
            "revision": project.revision, "created_at": project.created_at,
            "updated_at": project.updated_at,
            "doc": _canonical(document),
        }


def build_project_tree_cutover(
    factory: SQLiteFactory, *, content: OpenVikingStore | None = None,
    tenant_id: str = "oc",
) -> ProjectTreeCutover:
    """Compose the one-off cutover without leaking module adapters to a Host."""
    return ProjectTreeCutover(
        factory, content=content,
        authorization=SqlAuthorizationRepository(factory=factory),
        tenant_id=tenant_id,
    )


__all__ = [
    "FORMAT_VERSION", "ProjectTreeCutover", "ProjectTreePlan",
    "build_project_tree_cutover",
]
