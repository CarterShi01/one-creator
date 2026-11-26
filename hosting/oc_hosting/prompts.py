"""The messages hosting sends into an Agent session (read by the Agent, so English).

The first message carries everything OC returned with the claimed Task plus
the unattended rules; later messages only nudge. The Agent reaches OC through
the MCP server named ``oc`` that hosting attached to this session.
"""

from __future__ import annotations

import json

UNATTENDED_RULES = """\
You are running unattended: nobody is watching this terminal.
- Use OC through the MCP connection named `oc`: open the `work/claim` role to work with your lease; publish your conclusion and acceptance evidence through the execution role named in the Task.
- Never wait in the terminal for a person. When a person has to decide something, call `work/claim/ask-human`, then call `report-progress` every few minutes to see whether there is an answer.
- After each stage, write one sentence with `report-progress`. Its answer carries what the person wants now (continue / pause / wait / stop); follow it.
- When the attempt is done: publish findings and an exact PASS, PARTIAL or BLOCKED acceptance conclusion, then call `submit-task` with the matching `succeeded`, `partial` or `blocked` outcome. If evidence is missing, add it and submit again.
- Use `release-task` only when you cannot form an evidenced result; say why.
- Work on this one Task only; do not change files unrelated to it."""


def first_message(work: dict, *, machine_label: str, restart_note: str = "") -> str:
    task = work.get("task") or {}
    lease = work.get("lease") or {}
    parts = [
        f"# OC Task {task.get('ref') or task.get('id')}: {task.get('title') or ''}",
        "",
        UNATTENDED_RULES,
        "",
        f"Computer: {machine_label}",
        f"Lease token (pass it on every work/claim call; never show it to anyone): {lease.get('token')}",
        f"Call report-progress at least every {lease.get('report_every_seconds') or 300} seconds.",
    ]
    if restart_note:
        parts += ["", f"Note: {restart_note}"]
    if task.get("description"):
        parts += ["", "## Task description", str(task["description"])]
    if work.get("inherited"):
        parts += ["", "## Handed over from upstream", _compact(work["inherited"])]
    if work.get("earlier_attempts"):
        parts += ["", "## Earlier attempts", _compact(work["earlier_attempts"])]
    if (work.get("control") or {}).get("note"):
        parts += ["", "## Direction from the person", str(work["control"]["note"])]
    parts += [
        "", "## OC's instructions for the holder", str(work.get("instructions") or ""),
        "", "## Execution", _compact(work.get("execution") or {}),
    ]
    return "\n".join(parts)


def restart_note(why: str) -> str:
    return (f"{why}. OC stopped the previous session and opened this one. Call report-progress "
            "first to read the current instruction, look at the changes already in the working "
            "folder, then finish the Task.")


def continue_message(round_number: int, max_rounds: int) -> str:
    return (
        f"(OC: round {round_number}/{max_rounds}) This Task has not been submitted yet. "
        "Call report-progress to read the current instruction, then keep working; "
        "when done, publish the evidence and submit-task; if a person must decide, ask-human; "
        "if you cannot go on, release-task."
    )


def answered_message() -> str:
    return "(OC) A person has answered your question. Call report-progress to read the answer, then continue."


def steer_message(note: str) -> str:
    return f"(OC) The person gave a new direction; adjust to it and continue:\n{note}"


def _compact(value: object, limit: int = 6000) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=1)
    return text if len(text) <= limit else text[:limit] + "\n… (truncated)"


__all__ = ["UNATTENDED_RULES", "answered_message", "continue_message", "first_message",
           "restart_note", "steer_message"]
