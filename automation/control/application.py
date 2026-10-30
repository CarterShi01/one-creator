"""Authorized Automation Runner and Project admission use cases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from oc_app.platform.invocation.permissions import require_permission

from .domain import AutomationResolution, AutomationRunner, ProjectAutomationPolicy
from .repository import AutomationControlRepository


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


_UNSET = object()


@dataclass(frozen=True, slots=True)
class AutomationControlActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class AutomationControlApplication:
    repository: AutomationControlRepository
    actor: Callable[[], AutomationControlActor]
    project_exists: Callable[[str], bool]
    team: object
    project_workspaces: object
    machine_exists: Callable[[str], bool]
    agent_resolver: Callable[[str], object] | None = None
    clock: Callable[[], str] = _now
    audit: Callable[[dict], object] | None = None
    access_authorize: Callable[[str, str], None] | None = None

    def list_runners(self) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "automation.manage")
        rows = self.repository.runners()
        return {"count": len(rows), "runners": [self._runner(row) for row in rows]}

    def observe_runners(self) -> dict:
        """Read Runner placement for Runtime Center without granting mutation."""
        require_permission(self.actor().permissions, "runtime.workbench")
        rows = self.repository.runners()
        return {"count": len(rows), "runners": [self._runner(row) for row in rows]}

    def get_runner(self, runner_ref: str) -> dict:
        row = self._required_runner(runner_ref)
        require_permission(self.actor().permissions, "automation.manage")
        return self._runner(row)

    def create_runner(self, *, runner_ref: str, name: str, machine_ref: str,
                      hand: str, agent_ref: str, profile: str | None = None,
                      max_concurrency: int = 1,
                      status: str = "disabled") -> dict:
        actor = self._automation_manager()
        self._require_machine(machine_ref)
        self._require_hand(hand)
        selected_profile = str(profile or "").strip() or None
        if selected_profile is not None:
            self._require_profile(selected_profile, hand)
        stamp = self.clock()
        row = AutomationRunner(
            runner_ref=runner_ref, name=name, machine_ref=machine_ref,
            hand=hand, profile=selected_profile, agent_ref=agent_ref, status=status,
            max_concurrency=max_concurrency,
            created_by=actor.principal_id, updated_by=actor.principal_id,
            created_at=stamp, updated_at=stamp,
        )
        self._validate_enabled_slot(row)
        self._validate_enabled_agent(row)
        created = self.repository.put_runner(row, expected_revision=None)
        self._audit("runner-created", f"automation://runner/{row.runner_ref}", row.revision)
        return {"created": created, "runner": self._runner(row)}

    def update_runner(self, runner_ref: str, expected_revision: int, *,
                      name: str | None = None, machine_ref: str | None = None,
                      hand: str | None = None, agent_ref: str | None = None,
                      profile: str | None | object = _UNSET,
                      max_concurrency: int | None = None,
                      status: str | None = None) -> dict:
        actor = self._automation_manager()
        current = self._required_runner(runner_ref)
        if current.revision != int(expected_revision):
            raise RuntimeError("Automation Runner revision conflict")
        if machine_ref is not None:
            self._require_machine(machine_ref)
        if hand is not None:
            self._require_hand(hand)
        target_hand = str(hand or current.hand)
        profile_provided = profile is not _UNSET
        target_profile = (
            str(profile or "").strip() or None
            if profile_provided else current.profile
        )
        if target_profile is not None:
            self._require_profile(target_profile, target_hand)
        changes = {
            "revision": current.revision + 1,
            "updated_by": actor.principal_id,
            "updated_at": self.clock(),
        }
        for key, value in {
            "name": name, "machine_ref": machine_ref, "hand": hand,
            "agent_ref": agent_ref,
            "max_concurrency": max_concurrency,
            "status": status,
        }.items():
            if value is not None:
                changes[key] = value
        # Omission preserves the current binding; explicit null/empty clears
        # it. This keeps both HTTP PATCH semantics and direct Python callers
        # unambiguous.
        if profile_provided:
            changes["profile"] = target_profile
        row = AutomationRunner.model_validate(
            current.model_copy(update=changes).model_dump(mode="json")
        )
        self._validate_enabled_slot(row, ignore_ref=current.runner_ref)
        if row.status == "enabled" and (
            current.status != "enabled" or status is not None
            or agent_ref is not None or hand is not None or machine_ref is not None
            or profile_provided
        ):
            self._validate_enabled_agent(row)
        self.repository.put_runner(row, expected_revision=current.revision)
        self._audit("runner-updated", f"automation://runner/{row.runner_ref}", row.revision)
        return {"created": False, "runner": self._runner(row)}

    def drain_runner(self, runner_ref: str, expected_revision: int) -> dict:
        return self.update_runner(runner_ref, expected_revision, status="draining")

    def get_project_policy(self, project: str) -> dict:
        require_permission(self.actor().permissions, "automation.manage")
        slug = self._authorize_project(project, "read")
        policy = self.repository.policy(slug)
        return {"project": slug, "configured": policy is not None,
                "policy": self._policy(policy) if policy else None}

    def list_project_policies(self) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "automation.manage")
        allowed = set(actor.allowed_projects)
        rows = [row for row in self.repository.policies() if row.project in allowed]
        return {"count": len(rows), "policies": [self._policy(row) for row in rows]}

    def observe_project_policies(self) -> dict:
        """Read Project automation admission without granting policy mutation."""
        require_permission(self.actor().permissions, "runtime.workbench")
        allowed = set(self.actor().allowed_projects)
        rows = [row for row in self.repository.policies() if row.project in allowed]
        return {"count": len(rows), "policies": [self._policy(row) for row in rows]}

    def set_project_policy(self, *, project: str, enabled: bool,
                           max_concurrency: int = 1,
                           default_runner_ref: str | None = None,
                           expected_revision: int | None = None) -> dict:
        actor = self._automation_manager()
        slug = self._authorize_project(project, "administer")
        current = self.repository.policy(slug)
        if current is None and expected_revision is not None:
            raise RuntimeError("Project automation policy revision conflict")
        if current is not None and current.revision != expected_revision:
            raise RuntimeError("Project automation policy revision conflict")
        stamp = self.clock()
        selected_runner = (current.default_runner_ref if current is not None
                           and default_runner_ref is None
                           else str(default_runner_ref or "").strip() or None)
        if selected_runner is not None:
            self._required_runner(selected_runner)
        row = ProjectAutomationPolicy(
            project=slug, enabled=enabled, max_concurrency=max_concurrency,
            default_runner_ref=selected_runner,
            revision=1 if current is None else current.revision + 1,
            created_by=actor.principal_id if current is None else current.created_by,
            updated_by=actor.principal_id,
            created_at=stamp if current is None else current.created_at,
            updated_at=stamp,
        )
        created = self.repository.put_policy(
            row, expected_revision=current.revision if current else None,
        )
        self._audit("project-policy-created" if created else "project-policy-updated",
                    f"project://{slug}", row.revision)
        return {"created": created, "policy": self._policy(row)}

    def enabled_projects(self) -> tuple[str, ...]:
        return tuple(row.project for row in self.repository.policies() if row.enabled)

    def resolve_task_runner(self, project: str, assignee: str | None,
                            hand: str | None) -> AutomationResolution:
        slug = self._authorize_project(project, "execute")
        policy = self.repository.policy(slug)
        if policy is None or not policy.enabled:
            raise RuntimeError(f"automation is not enabled for Project {slug!r}")
        workspace = self.project_workspaces.resolve_confirmed(slug)
        task_hand = str(hand or "").strip()
        profile = None
        if assignee or task_hand:
            assignment = self.team.resolve_assignment(slug, str(assignee or ""))
            profile = assignment.get("profile") if isinstance(assignment, dict) else None
            if not isinstance(profile, dict):
                raise RuntimeError("Team assignment resolver returned an invalid projection")
            declared_hand = str(profile.get("hand") or "")
            if not task_hand:
                raise RuntimeError("assigned automatic Task has no Hand snapshot")
            if task_hand != declared_hand:
                raise RuntimeError(
                    f"Task Hand {task_hand!r} no longer matches Team Profile "
                    f"{str(assignee or '')!r} ({declared_hand!r})"
                )

        candidates = [
            row for row in self.repository.runners()
            if row.status == "enabled" and row.machine_ref == workspace.machine_ref
            and (not task_hand or row.hand == task_hand)
            and (
                bool(task_hand)
                or not policy.default_runner_ref
                or row.runner_ref == policy.default_runner_ref
            )
        ]
        if profile is not None:
            profile_name = str(profile.get("name") or assignee or "")
            exact = [row for row in candidates if row.profile == profile_name]
            generic = [row for row in candidates if row.profile is None]
            # An explicit Profile binding is authoritative.  Legacy generic
            # Hand slots remain the migration-safe fallback only when no
            # exact slot exists.
            candidates = exact or generic
        if not candidates:
            expected = (
                f"enabled {task_hand!r} execution slot on {workspace.machine_ref}"
                if task_hand else
                f"configured execution slot {policy.default_runner_ref!r}"
                if policy.default_runner_ref else
                f"enabled execution slot on {workspace.machine_ref}"
            )
            raise RuntimeError(
                f"no {expected} is available for Project {slug!r}"
            )
        if len(candidates) != 1:
            raise RuntimeError(
                f"multiple execution slots are available on {workspace.machine_ref}; "
                "configure a Project default"
            )
        runner = candidates[0]
        if profile is not None:
            harnesses = tuple(str(value) for value in profile.get("compatible_harnesses") or ())
            if not harnesses:
                raise RuntimeError(f"Team Hand {task_hand!r} has no harness compatibility contract")
        else:
            if self.agent_resolver is None:
                raise RuntimeError("Automation Agent validation is unavailable")
            selected = self.agent_resolver(runner.agent_ref)
            agent = (selected.as_dict()
                     if callable(getattr(selected, "as_dict", None))
                     else selected.model_dump(mode="json")
                     if callable(getattr(selected, "model_dump", None))
                     else dict(selected))
            harness = str(agent.get("harness") or "")
            if not harness:
                raise RuntimeError("Project default Agent has no harness")
            harnesses = (harness,)
        return AutomationResolution(
            runner=runner, workspace=workspace,
            assignee=(str(profile.get("name") or assignee or "") if profile else None),
            hand=task_hand or runner.hand,
            compatible_harnesses=harnesses,
        )

    def _validate_enabled_slot(self, candidate: AutomationRunner,
                               ignore_ref: str | None = None) -> None:
        if candidate.status != "enabled":
            return
        conflicts = [row.runner_ref for row in self.repository.runners()
                     if row.runner_ref != ignore_ref and row.status == "enabled"
                     and row.machine_ref == candidate.machine_ref
                     and row.hand == candidate.hand
                     and row.profile == candidate.profile]
        if conflicts:
            slot = (f" Profile {candidate.profile!r}" if candidate.profile
                    else f" {candidate.hand!r} generic")
            raise ValueError(
                f"Machine {candidate.machine_ref} already has an enabled{slot} "
                f"Runner: {conflicts[0]}"
            )

    def _require_hand(self, hand: str) -> None:
        if not any(str(row.name) == str(hand) for row in self.team.hand_descriptors()):
            raise KeyError(hand)

    def _require_profile(self, profile: str, hand: str) -> None:
        getter = getattr(self.team, "get_role", None)
        if callable(getter):
            selected = getter(profile)
        else:
            rows = (self.team.list_roster().get("roles", [])
                    if callable(getattr(self.team, "list_roster", None)) else [])
            selected = next((row for row in rows if row.get("name") == profile), None)
        if not isinstance(selected, dict):
            raise KeyError(profile)
        if str(selected.get("hand") or "") != hand:
            raise ValueError(
                f"Automation Runner Profile {profile!r} uses Hand "
                f"{str(selected.get('hand') or 'unknown')!r}, not {hand!r}"
            )

    def _validate_enabled_agent(self, candidate: AutomationRunner) -> None:
        if candidate.status != "enabled":
            return
        if self.agent_resolver is None:
            raise RuntimeError("Automation Runner Agent validation is unavailable")
        selected = self.agent_resolver(candidate.agent_ref)
        agent = (selected.as_dict()
                 if callable(getattr(selected, "as_dict", None))
                 else selected.model_dump(mode="json")
                 if callable(getattr(selected, "model_dump", None))
                 else dict(selected))
        harness = str(agent.get("harness") or "")
        hand = next(
            (row for row in self.team.hand_descriptors()
             if str(row.name) == candidate.hand),
            None,
        )
        compatible = {str(value) for value in getattr(hand, "harnesses", ())}
        if not harness or harness not in compatible:
            raise ValueError(
                f"Automation Runner Agent harness {harness or 'unknown'!r} "
                f"cannot execute Team Hand {candidate.hand!r}"
            )

    def _require_machine(self, machine_ref: str) -> None:
        if not self.machine_exists(str(machine_ref)):
            raise KeyError(machine_ref)

    def _project(self, project: str) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug or not self.project_exists(slug):
            raise KeyError(project)
        return slug

    def _authorize_project(self, project: str, action: str = "read") -> str:
        slug = self._project(project)
        if slug not in set(self.actor().allowed_projects):
            raise PermissionError("Automation is outside the authorized Project scope")
        if self.access_authorize is not None:
            self.access_authorize(slug, action)
        return slug

    def require_project_access(self, project: str, action: str) -> str:
        """Expose the shared project policy to composed runtime projections."""

        return self._authorize_project(project, action)

    def _required_runner(self, runner_ref: str) -> AutomationRunner:
        row = self.repository.runner(str(runner_ref))
        if row is None:
            raise KeyError(runner_ref)
        return row

    def _automation_manager(self) -> AutomationControlActor:
        actor = self.actor()
        require_permission(actor.permissions, "automation.manage")
        return actor

    @staticmethod
    def _runner(row: AutomationRunner) -> dict:
        return row.model_dump(mode="json")

    @staticmethod
    def _policy(row: ProjectAutomationPolicy) -> dict:
        return row.model_dump(mode="json")

    def _audit(self, action: str, target_ref: str, revision: int) -> None:
        if self.audit is not None:
            self.audit({"action": action, "target_ref": target_ref,
                        "revision": revision, "timestamp": self.clock(),
                        "actor": self.actor().principal_id})


__all__ = ["AutomationControlActor", "AutomationControlApplication"]
