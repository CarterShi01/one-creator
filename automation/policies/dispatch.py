"""Pure admission rules for automatic Task placement."""

from __future__ import annotations

import hashlib


AUTOMATION_DISPATCH_POLICY = {
    "policy_id": "oc.automation.dispatch-admission",
    "version": 1,
}


def require_dispatchable(task: dict) -> None:
    execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
    if execution.get("mode") != "automatic":
        raise RuntimeError("task is not automatic")
    if execution.get("materials_committed") is not True:
        raise RuntimeError("automatic Task execution materials are not committed")


def placement_identity(resource: dict) -> tuple[dict, str, str]:
    workspace = resource.get("project_workspace")
    if not isinstance(workspace, dict):
        raise RuntimeError("Automation resolution returned no Project workspace")
    machine_ref = str(resource.get("machine_ref") or workspace.get("machine_ref") or "")
    workspace_path = str(workspace.get("workspace") or "")
    if not machine_ref or not workspace_path.startswith("/"):
        raise RuntimeError("Automation resolution returned an incomplete Project workspace")
    return workspace, machine_ref, workspace_path


def dispatch_decision(*, resource: dict, host_ref: str,
                      agent: dict, host: dict) -> dict:
    _workspace, machine_ref, workspace_path = placement_identity(resource)
    if not host_ref:
        raise RuntimeError(f"Machine {machine_ref} has no Omnigent Host link")
    harness = str(agent.get("harness") or "")
    compatible = tuple(str(value) for value in resource.get("compatible_harnesses") or ())
    if not harness or harness not in compatible:
        raise RuntimeError(
            f"Automation Runner Agent harness {harness or 'unknown'!r} "
            "does not match the selected execution slot"
        )
    if host.get("online") is not True:
        raise RuntimeError(f"Omnigent Host {host_ref} is not online")
    configured = {str(value) for value in host.get("configured_harnesses") or ()}
    if harness not in configured:
        readiness = host.get("harness_readiness")
        detail = readiness.get(harness) if isinstance(readiness, dict) else None
        suffix = f": {detail}" if detail not in {None, False} else ""
        raise RuntimeError(f"Omnigent Host {host_ref} cannot run harness {harness}{suffix}")
    return {
        **AUTOMATION_DISPATCH_POLICY,
        "allowed": True,
        "machine_ref": machine_ref,
        "workspace_digest": hashlib.sha256(workspace_path.encode()).hexdigest(),
        "host_ref": host_ref,
        "agent_harness": harness,
    }


__all__ = [
    "AUTOMATION_DISPATCH_POLICY", "dispatch_decision", "placement_identity",
    "require_dispatchable",
]
