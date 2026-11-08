"""Adjustable instructions for making a Session participate in one Task."""

from __future__ import annotations

TASK_SESSION_COLLABORATION_POLICY = {
    "policy_id": "oc.hands.task-session-collaboration",
    "version": 2,
}


def activation_receipt(
    *, task: dict, context: dict, execution: dict, automatic: bool,
) -> dict:
    return {
        **TASK_SESSION_COLLABORATION_POLICY,
        "task_ref": str(task.get("ref") or ""),
        "task_revision": str(task.get("revision") or ""),
        "context_ref": str(context.get("context_ref") or task.get("context_ref") or ""),
        "inherited_ref": str(context.get("inherited_ref") or ""),
        "execution_ref": str(execution.get("execution_ref") or ""),
        "publication_ref": str(execution.get("publication_ref") or ""),
        "execution": dict(execution),
        "automatic": bool(automatic),
    }


def task_collaboration_message(
    task: dict, *, context_ref: str, execution: dict,
    initial_message: str | None = None,
    automatic: bool = False,
) -> str:
    """Compile the small Task bootstrap delivered through Omnigent."""

    task_ref = str(task.get("ref") or "").rstrip("/")
    lines = [
        f"Task: {task.get('title')}",
        f"Reference: {task_ref}",
        f"Context: {context_ref or task_ref + '/context'}",
        "Call Contexture open directly with ref "
        f"`{str(execution.get('execution_ref') or '')}` and follow that Role's ACTIVE "
        "instructions and declared Publication contract. The server selected this exact "
        "ordinary/Root surface from the Task DAG, so do not rediscover or substitute another "
        "Role. Use the Task and Context refs above as the runtime subject; Contexture Role "
        "objects do not carry mutable Task state.",
    ]
    if automatic:
        lines.append(
            "This is an unattended automatic execution turn. Continue doing the work now; "
            "do not stop after announcing or describing the next step. End the turn only "
            "after the requested work and acceptance evidence are complete, or after raising "
            "an Omnigent native human-interaction request for a decision that is genuinely "
            "required. Task lifecycle completion is platform-owned in this mode: do not call "
            "move-task or treat the Task's current lifecycle status as an acceptance criterion. "
            "Judge the requested deliverable, publish `OC-ACCEPTANCE: PASS` when every observable "
            "criterion passes, and let the automation evidence check move the Task to done."
        )
    if execution.get("schema_version") == "oc.task-execution-descriptor/2":
        lines.extend(("", "Use these exact accepted Profile references, never substitute a name:"))
        for row in execution["profile_versions"]:
            version = row["graph_version"]
            lines.append(
                f"- {row['profile_ref']} ({row['participation']}): `{version['reference']}` "
                f"revision {version['revision']}, manifest {version['manifest_digest']}"
            )
        lines.append("These frozen coordinates are not permission; current OC authorization still applies.")
    if str(task.get("description") or "").strip():
        lines.extend(("", str(task["description"]).strip()))
    dependencies = [str(value) for value in task.get("dependencies") or ()]
    if dependencies:
        lines.extend(("", "Completed dependencies: " + ", ".join(dependencies)))
    if str(initial_message or "").strip():
        lines.extend(("", "User instructions:", str(initial_message).strip()))
    return "\n".join(lines)


__all__ = [
    "TASK_SESSION_COLLABORATION_POLICY", "activation_receipt",
    "task_collaboration_message",
]
