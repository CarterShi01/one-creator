"""Fail-closed migration from legacy Lane/placement rows to Workspace + Runner.

The command never confirms a Project Workspace and never enables a Runner.
Those two actions require live Project Binding and Omnigent evidence after the
new runtime has been deployed.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from oc_app.capabilities.team import declarations as team_declarations
from oc_app.modules.project.adapters import (
    ObjectDbProjectRepository, ObjectDbProjectWorkspaceRepository,
)
from oc_app.modules.project.application import ProjectWorkspaceActor, ProjectWorkspaceApplication
from oc_app.modules.team.adapters import ContextureProfileCatalog, JsonDraftRepository
from oc_app.modules.team.application import TeamActor, TeamApplication
from oc_app.bootstrap.storage import storage_runtime
from substrate.machines.adapters import MachineDeclarationRepository

from .control import AutomationControlActor, AutomationControlApplication, AutomationControlRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _mapping(values: list[str], *, label: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in values:
        key, separator, value = str(raw).partition("=")
        if not separator or not key.strip() or not value.strip():
            raise ValueError(f"{label} must use KEY=VALUE")
        result[key.strip()] = value.strip()
    return result


def _legacy_lanes(factory) -> list[dict]:
    with factory.read() as connection:
        rows = connection.execute(
            "SELECT doc FROM automation_lane ORDER BY lane_ref"
        ).fetchall()
    return [json.loads(row["doc"]) for row in rows]


def _placements(raw: str | None) -> dict[str, dict]:
    value = json.loads(raw if raw is not None else os.environ.get(
        "OC_AUTOMATION_PLACEMENTS_JSON", "{}"
    ))
    if not isinstance(value, dict):
        raise ValueError("legacy placements must be a JSON object")
    return {str(key): dict(item) for key, item in value.items() if isinstance(item, dict)}


def _applications(factory):
    principal = "automation://workspace-runner-migration"
    projects = ObjectDbProjectRepository(factory=factory)
    machines = MachineDeclarationRepository()
    team = TeamApplication(
        ContextureProfileCatalog(
            profiles=team_declarations.profile_descriptors,
            hands=team_declarations.hand_descriptors,
            profile_body=team_declarations.profile_body,
            skill_body=team_declarations.skill_body,
        ),
        JsonDraftRepository(factory=factory),
        actor=lambda: TeamActor(
            principal_id=principal, founder=True,
            permissions=frozenset({"team.govern"}),
        ),
        clock=_now,
    )

    def project_exists(slug: str) -> bool:
        try:
            projects.project(slug)
            return True
        except KeyError:
            return False

    workspaces = ProjectWorkspaceApplication(
        ObjectDbProjectWorkspaceRepository(factory=factory),
        actor=lambda: ProjectWorkspaceActor(
            principal_id=principal, founder=True,
            allowed_projects=tuple(row.slug for row in projects.projects()),
            permissions=frozenset({"runtime.infrastructure"}),
        ),
        project_exists=project_exists,
        machine_exists=lambda ref: ref in machines.machine_refs(),
        clock=_now,
        runtime_machine_owned=lambda actor, machine: True,
    )
    control = AutomationControlApplication(
        AutomationControlRepository(factory=factory),
        actor=lambda: AutomationControlActor(
            principal_id=principal, founder=True,
            allowed_projects=tuple(row.slug for row in projects.projects()),
            permissions=frozenset({"automation.manage"}),
        ),
        project_exists=project_exists, team=team, project_workspaces=workspaces,
        machine_exists=lambda ref: ref in machines.machine_refs(), clock=_now,
    )
    return workspaces, control


def report(*, object_db_path: str | Path | None = None,
           placements_json: str | None = None,
           placement_machines: dict[str, str] | None = None,
           lane_hands: dict[str, str] | None = None,
           default_hand: str | None = None, apply: bool = False) -> dict:
    placements = _placements(placements_json)
    machines = dict(placement_machines or {})
    hands = dict(lane_hands or {})
    factory = storage_runtime(object_db_path).relational
    lanes = _legacy_lanes(factory)
    workspace_candidates: dict[str, dict] = {}
    runner_candidates: list[dict] = []
    problems: list[dict] = []
    for lane in lanes:
        lane_ref = str(lane.get("lane_ref") or "")
        selector = str(lane.get("placement_selector") or "")
        placement = placements.get(selector)
        machine_ref = machines.get(selector, "")
        hand = hands.get(lane_ref, str(default_hand or ""))
        if not placement or not machine_ref or not hand:
            problems.append({
                "lane_ref": lane_ref,
                "reason": "placement, machine mapping and Hand are all required",
            })
            continue
        runner_candidates.append({
            "runner_ref": lane_ref, "name": str(lane.get("name") or lane_ref),
            "machine_ref": machine_ref, "hand": hand,
            "agent_ref": str(lane.get("agent_ref") or ""),
            "max_concurrency": int(lane.get("max_concurrency") or 1),
            "status": "disabled",
        })
        for project in lane.get("allowed_projects") or ():
            candidate = {
                "project": str(project), "machine_ref": machine_ref,
                "workspace": str(placement.get("workspace") or ""),
                "verification": "unverified",
            }
            existing = workspace_candidates.get(str(project))
            if existing is not None and existing != candidate:
                problems.append({"project": str(project),
                                 "reason": "legacy Lanes disagree on Project placement"})
            else:
                workspace_candidates[str(project)] = candidate

    changes: list[dict] = []
    if apply and problems:
        raise RuntimeError("migration input is incomplete; inspect the dry-run problems")
    if apply:
        workspaces, control = _applications(factory)
        for candidate in workspace_candidates.values():
            current = workspaces.repository.workspace(candidate["project"])
            if current is None:
                workspaces.set_workspace(**{key: candidate[key] for key in (
                    "project", "machine_ref", "workspace",
                )})
                changes.append({"kind": "workspace", "ref": candidate["project"],
                                "result": "created-unverified"})
            else:
                changes.append({"kind": "workspace", "ref": candidate["project"],
                                "result": "already-configured"})
        for candidate in runner_candidates:
            current = control.repository.runner(candidate["runner_ref"])
            if current is None:
                control.create_runner(**candidate)
                changes.append({"kind": "runner", "ref": candidate["runner_ref"],
                                "result": "created-disabled"})
            else:
                changes.append({"kind": "runner", "ref": candidate["runner_ref"],
                                "result": "already-configured"})
        for project in sorted(workspace_candidates):
            current = control.repository.policy(project)
            if current is not None:
                control.set_project_policy(
                    project=project, enabled=False,
                    max_concurrency=current.max_concurrency,
                    expected_revision=current.revision,
                )
                changes.append({"kind": "policy", "ref": project,
                                "result": "rewritten-v2-disabled"})
    return {
        "schema_version": "oc.workspace-runner-migration/1",
        "mode": "apply" if apply else "dry-run",
        "workspaces": list(workspace_candidates.values()),
        "runners": runner_candidates, "problems": problems, "changes": changes,
        "safety": "Workspaces stay unverified; Runners and migrated policies stay disabled",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--placements-json", default=None)
    parser.add_argument("--placement-machine", action="append", default=[],
                        help="legacy-selector=machine://stable-ref")
    parser.add_argument("--lane-hand", action="append", default=[],
                        help="legacy-lane-ref=TeamHand")
    parser.add_argument("--default-hand", default=None)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--database", help="explicit initialized database; run storage_sql init/upgrade first")
    arguments = parser.parse_args(argv)
    print(json.dumps(report(
        object_db_path=arguments.database,
        placements_json=arguments.placements_json,
        placement_machines=_mapping(arguments.placement_machine, label="--placement-machine"),
        lane_hands=_mapping(arguments.lane_hand, label="--lane-hand"),
        default_hand=arguments.default_hand, apply=arguments.apply,
    ), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "report"]
