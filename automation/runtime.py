"""Small production composition for automation, independent of legacy Execution."""

from __future__ import annotations

from pathlib import Path
import json
import os

from hands.providers.omnigent import configured_hands_provider
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.modules.work.adapters import KanboardWorkStore
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.modules.project.adapters import ObjectDbProjectRepository

from .application import TaskAutomationApplication
from .control import (
    AutomationControlActor, AutomationControlApplication, AutomationControlRepository,
)
from .repository import AutomationAttemptRepository


def configured_placement(task: dict, lane: dict | None = None) -> dict:
    """Resolve a logical Kanboard selector without storing Host paths there."""

    selector = str(
        (lane or {}).get("placement_selector")
        or (task.get("execution") or {}).get("host_selector") or ""
    ).strip()
    if not selector:
        return {}
    raw = os.environ.get("OC_AUTOMATION_PLACEMENTS_JSON", "{}").strip()
    try:
        configured = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError("OC_AUTOMATION_PLACEMENTS_JSON is invalid") from error
    selected = configured.get(selector) if isinstance(configured, dict) else None
    if not isinstance(selected, dict):
        raise RuntimeError(f"automation placement is not configured: {selector}")
    host_ref = str(selected.get("provider_host_ref") or "").strip()
    workspace = str(selected.get("workspace") or "").strip()
    if not host_ref or not workspace.startswith("/"):
        raise RuntimeError(f"automation placement is incomplete: {selector}")
    return {"provider_host_ref": host_ref, "workspace": workspace}


def build_automation_control_application(
    *, object_db_path: str | Path | None = None,
    principal: str = "automation://prefect",
) -> AutomationControlApplication:
    projects = ObjectDbProjectRepository(object_db_path)
    return AutomationControlApplication(
        AutomationControlRepository(object_db_path),
        actor=lambda: AutomationControlActor(principal_id=principal, founder=True),
        project_exists=lambda slug: projects.project(slug) is not None,
    )


def build_automation_application(*, object_db_path: str | Path | None = None,
                                 principal: str = "automation://prefect") -> TaskAutomationApplication:
    """Build only the three authorities needed by a Prefect worker."""

    projects = ObjectDbProjectRepository(object_db_path)
    work = WorkApplication(
        KanboardWorkStore(),
        actor=lambda: WorkActor(principal_id=principal, founder=True),
        project_lookup=projects.project,
    )
    sessions = TaskSessionApplication(
        work, configured_hands_provider(), TaskSessionRepository(object_db_path),
        actor=lambda: TaskSessionActor(principal_id=principal, founder=True),
    )
    control = build_automation_control_application(
        object_db_path=object_db_path, principal=principal,
    )
    return TaskAutomationApplication(
        work, sessions, AutomationAttemptRepository(object_db_path),
        placement=configured_placement, lane_resolver=control.resolve_lane,
    )


__all__ = [
    "build_automation_application", "build_automation_control_application",
    "configured_placement",
]
