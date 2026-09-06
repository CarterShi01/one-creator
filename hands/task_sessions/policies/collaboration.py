"""Adjustable instructions for making a Session participate in one Task."""

from __future__ import annotations


TASK_SESSION_COLLABORATION_POLICY = {
    "policy_id": "oc.hands.task-session-collaboration",
    "version": 1,
}


def activation_receipt(*, task: dict, context: dict, automatic: bool) -> dict:
    return {
        **TASK_SESSION_COLLABORATION_POLICY,
        "task_ref": str(task.get("ref") or ""),
        "task_revision": str(task.get("revision") or ""),
        "context_ref": str(context.get("context_ref") or task.get("context_ref") or ""),
        "inherited_ref": str(context.get("inherited_ref") or ""),
        "automatic": bool(automatic),
    }


def task_collaboration_message(
    task: dict, *, context_ref: str, initial_message: str | None = None,
    automatic: bool = False,
) -> str:
    """Compile the small Task bootstrap delivered through Omnigent."""

    task_ref = str(task.get("ref") or "").rstrip("/")
    lines = [
        f"Task: {task.get('title')}",
        f"Reference: {task_ref}",
        f"Context: {context_ref or task_ref + '/context'}",
        "Call Contexture open directly with ref `work/context` and follow that Role's "
        "execution-record instructions; the exact Role ref is already known, so do not "
        "spend steps rediscovering it. List metadata first; on a Root Task read `spec.md`, "
        "then read `brief.md` and `inherited.md` when present, then only selected documents "
        "needed for this turn. Before reporting completion, append reviewable outputs and "
        "discoveries to `findings.md`, record evidence for every acceptance criterion in "
        "`acceptance.md`, and leave `notes.md` when a later turn may need to resume. Do not "
        "edit system-managed `brief.md` or `inherited.md`. Add the exact standalone line "
        "`OC-ACCEPTANCE: PASS` to `acceptance.md` only after every criterion has actually "
        "passed; partial evidence, an out-of-workspace workaround, or a blocker must not "
        "include that line.",
    ]
    if automatic:
        lines.append(
            "This is an unattended automatic execution turn. Continue doing the work now; "
            "do not stop after announcing or describing the next step. End the turn only "
            "after the requested work and acceptance evidence are complete, or after raising "
            "an Omnigent native human-interaction request for a decision that is genuinely "
            "required."
        )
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
