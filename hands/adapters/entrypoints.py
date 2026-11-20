"""What a connected Agent does to take work from OC.

Connecting an Agent is one MCP endpoint and one browser consent. After that an
Agent takes work when its person tells it to: there is no wake level to
choose, no scheduled check to set up and no notification channel to configure.
Taking work without a person is what OC Autopilot is for, a separate product
installed on the Agent's machine.
"""
from __future__ import annotations

#: MCP refs of the Role and Tools an Agent uses to take work from OC.
DISPATCH_ROLE = "work/claim"


def dispatch_contract() -> dict:
    """The Tools for holding a Task, and the one sentence that starts it."""

    return {
        "schema": "oc.agent-dispatch/2",
        "role": DISPATCH_ROLE,
        "tools": {
            "register": DISPATCH_ROLE + "/register-agent",
            "next": DISPATCH_ROLE + "/next-task",
            "report": DISPATCH_ROLE + "/report-progress",
            "ask": DISPATCH_ROLE + "/ask-human",
            "submit": DISPATCH_ROLE + "/submit-task",
            "release": DISPATCH_ROLE + "/release-task",
        },
        "when": ("Only when your person tells you to take work from OC. Do not create a "
                 "scheduled task, a hook or any other way of waking yourself for OC."),
        "instruction": (
            "Open OC through its connector, enter work/claim and call next-task with your "
            "agent id; then do what the returned Task asks. If nothing is returned, say so "
            "and stop."
        ),
    }


__all__ = ["DISPATCH_ROLE", "dispatch_contract"]
