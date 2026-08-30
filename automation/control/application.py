"""Authorized Automation Lane and Project admission use cases."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone

from .domain import AutomationLane, ProjectAutomationPolicy
from .repository import AutomationControlRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class AutomationControlActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class AutomationControlApplication:
    repository: AutomationControlRepository
    actor: Callable[[], AutomationControlActor]
    project_exists: Callable[[str], bool]
    clock: Callable[[], str] = _now
    audit: Callable[[dict], object] | None = None

    def list_lanes(self, project: str | None = None) -> dict:
        actor = self.actor()
        if project is not None:
            slug = self._authorize_project(project)
            policy = self.repository.policy(slug)
            allowed = set(policy.allowed_lane_refs if policy else ())
            rows = [lane for lane in self.repository.lanes() if lane.lane_ref in allowed]
        elif actor.founder:
            rows = self.repository.lanes()
        else:
            visible: set[str] = set()
            for slug in actor.allowed_projects:
                policy = self.repository.policy(slug)
                if policy:
                    visible.update(policy.allowed_lane_refs)
            rows = [lane for lane in self.repository.lanes() if lane.lane_ref in visible]
        return {"count": len(rows), "lanes": [self._lane(row) for row in rows]}

    def get_lane(self, lane_ref: str) -> dict:
        lane = self._required_lane(lane_ref)
        actor = self.actor()
        if not actor.founder and not set(lane.allowed_projects).intersection(actor.allowed_projects):
            raise KeyError(lane_ref)
        return self._lane(lane)

    def create_lane(self, *, lane_ref: str, name: str, agent_ref: str,
                    placement_selector: str, max_concurrency: int = 1,
                    allowed_projects: Iterable[str] = (),
                    status: str = "disabled") -> dict:
        actor = self._founder()
        projects = tuple(dict.fromkeys(str(value).strip() for value in allowed_projects))
        self._require_projects(projects)
        stamp = self.clock()
        lane = AutomationLane(
            lane_ref=lane_ref, name=name, agent_ref=agent_ref,
            placement_selector=placement_selector, status=status,
            max_concurrency=max_concurrency, allowed_projects=projects,
            created_by=actor.principal_id, updated_by=actor.principal_id,
            created_at=stamp, updated_at=stamp,
        )
        created = self.repository.put_lane(lane, expected_revision=None)
        self._audit("lane-created", f"automation://lane/{lane.lane_ref}", lane.revision)
        return {"created": created, "lane": self._lane(lane)}

    def update_lane(self, lane_ref: str, expected_revision: int, *,
                    name: str | None = None, agent_ref: str | None = None,
                    placement_selector: str | None = None,
                    max_concurrency: int | None = None,
                    allowed_projects: Iterable[str] | None = None,
                    status: str | None = None) -> dict:
        actor = self._founder()
        current = self._required_lane(lane_ref)
        if current.revision != int(expected_revision):
            raise RuntimeError("Automation Lane revision conflict")
        changes: dict = {
            "revision": current.revision + 1,
            "updated_by": actor.principal_id,
            "updated_at": self.clock(),
        }
        for key, value in {
            "name": name, "agent_ref": agent_ref,
            "placement_selector": placement_selector,
            "max_concurrency": max_concurrency, "status": status,
        }.items():
            if value is not None:
                changes[key] = value
        if allowed_projects is not None:
            projects = tuple(dict.fromkeys(str(value).strip() for value in allowed_projects))
            self._require_projects(projects)
            changes["allowed_projects"] = projects
        updated = current.model_copy(update=changes)
        # model_copy deliberately does not revalidate; validate the final document.
        updated = AutomationLane.model_validate(updated.model_dump())
        self.repository.put_lane(updated, expected_revision=current.revision)
        self._audit("lane-updated", f"automation://lane/{lane_ref}", updated.revision)
        return {"created": False, "lane": self._lane(updated)}

    def drain_lane(self, lane_ref: str, expected_revision: int) -> dict:
        return self.update_lane(
            lane_ref, expected_revision, status="draining",
        )

    def get_project_policy(self, project: str) -> dict:
        slug = self._authorize_project(project)
        policy = self.repository.policy(slug)
        return {"project": slug, "configured": policy is not None,
                "policy": self._policy(policy) if policy else None}

    def list_project_policies(self) -> dict:
        actor = self.actor()
        rows = self.repository.policies()
        if not actor.founder:
            allowed = set(actor.allowed_projects)
            rows = [row for row in rows if row.project in allowed]
        return {"count": len(rows), "policies": [self._policy(row) for row in rows]}

    def set_project_policy(self, *, project: str, enabled: bool,
                           default_lane_ref: str | None = None,
                           allowed_lane_refs: Iterable[str] = (),
                           max_concurrency: int = 1,
                           expected_revision: int | None = None) -> dict:
        actor = self._founder()
        slug = str(project).strip()
        self._require_projects((slug,))
        lane_refs = tuple(dict.fromkeys(str(value).strip() for value in allowed_lane_refs))
        for lane_ref in lane_refs:
            lane = self._required_lane(lane_ref)
            if slug not in lane.allowed_projects:
                raise ValueError(f"Automation Lane {lane_ref!r} does not allow Project {slug!r}")
        current = self.repository.policy(slug)
        if current is None and expected_revision is not None:
            raise RuntimeError("Project automation policy revision conflict")
        if current is not None and current.revision != expected_revision:
            raise RuntimeError("Project automation policy revision conflict")
        stamp = self.clock()
        policy = ProjectAutomationPolicy(
            project=slug, enabled=enabled, default_lane_ref=default_lane_ref,
            allowed_lane_refs=lane_refs, max_concurrency=max_concurrency,
            revision=1 if current is None else current.revision + 1,
            created_by=actor.principal_id if current is None else current.created_by,
            updated_by=actor.principal_id,
            created_at=stamp if current is None else current.created_at,
            updated_at=stamp,
        )
        created = self.repository.put_policy(
            policy, expected_revision=current.revision if current else None,
        )
        self._audit(
            "project-policy-created" if created else "project-policy-updated",
            f"project://{slug}", policy.revision,
        )
        return {"created": created, "policy": self._policy(policy)}

    def enabled_projects(self) -> tuple[str, ...]:
        return tuple(row.project for row in self.repository.policies() if row.enabled)

    def resolve_lane(self, project: str, lane_ref: str | None = None) -> AutomationLane:
        policy = self.repository.policy(str(project))
        if policy is None or not policy.enabled:
            raise RuntimeError(f"automation is not enabled for Project {project!r}")
        selected = str(lane_ref or policy.default_lane_ref or "")
        if not selected or selected not in policy.allowed_lane_refs:
            raise RuntimeError("Task does not select an allowed Automation Lane")
        lane = self._required_lane(selected)
        if lane.status != "enabled":
            raise RuntimeError(f"Automation Lane {selected!r} is not enabled")
        if str(project) not in lane.allowed_projects:
            raise RuntimeError(f"Automation Lane {selected!r} does not allow this Project")
        return lane

    def _founder(self) -> AutomationControlActor:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("Automation policy changes require founder scope")
        return actor

    def _authorize_project(self, project: str) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        actor = self.actor()
        if not slug or not self.project_exists(slug):
            raise KeyError(project)
        if not actor.founder and slug not in actor.allowed_projects:
            raise KeyError(project)
        return slug

    def _require_projects(self, projects: Iterable[str]) -> None:
        for project in projects:
            if not project or not self.project_exists(project):
                raise KeyError(project)

    def _required_lane(self, lane_ref: str) -> AutomationLane:
        selected = self.repository.lane(str(lane_ref))
        if selected is None:
            raise KeyError(lane_ref)
        return selected

    def _audit(self, action: str, target_ref: str, revision: int) -> None:
        if self.audit is None:
            return
        self.audit({
            "action": action, "target_ref": target_ref,
            "revision": revision, "timestamp": self.clock(),
            "actor": self.actor().principal_id,
        })

    @staticmethod
    def _lane(lane: AutomationLane) -> dict:
        return lane.model_dump(mode="json")

    @staticmethod
    def _policy(policy: ProjectAutomationPolicy) -> dict:
        return policy.model_dump(mode="json")


__all__ = ["AutomationControlActor", "AutomationControlApplication"]
