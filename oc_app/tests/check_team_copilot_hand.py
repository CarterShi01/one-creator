"""A Copilot Profile reaches automatic dispatch without a managed terminal.

The provider could already run a managed Copilot Session, but no Team Profile
could name that runtime, so Work could never place an automatic Task on it.
These checks pin the whole seam with the real declarations: the Hand comes from
the shared adapter catalog, the Profile resolves to it, and the pure dispatch
gate admits a Copilot Runner Agent on a Copilot-capable Host.
"""

from __future__ import annotations

from automation.policies.dispatch import dispatch_decision
from hands.adapters import adapters
from oc_app.capabilities.team.declarations import hand_descriptors, profile_descriptors
from oc_app.capabilities.team.hands import BY_NAME, COPILOT
from oc_app.capabilities.team.profiles import placements
from oc_app.modules.team.application import TeamActor, TeamApplication

HOST = {
    "online": True,
    "configured_harnesses": ("claude", "claude-native", "copilot"),
    "harness_readiness": {"claude": True, "copilot": True},
}
RESOURCE = {
    "machine_ref": "machine://desk",
    "project_workspace": {"workspace": "/srv/work", "machine_ref": "machine://desk"},
    "compatible_harnesses": ("copilot",),
}


class Catalog:
    """The real declaration catalog, as the Team module consumes it."""

    def profiles(self):
        return profile_descriptors()


class Drafts:
    def rows(self): return []

    def save(self, rows): return None


def _refuses(**overrides) -> None:
    arguments = {"resource": RESOURCE, "host_ref": "host-1",
                 "agent": {"harness": "copilot"}, "host": HOST, **overrides}
    try:
        dispatch_decision(**arguments)
    except RuntimeError:
        return
    raise AssertionError(f"dispatch should have been refused for {overrides}")


def main() -> int:
    # The Hand is the adapter catalog's own row, not a second declaration.
    assert COPILOT is BY_NAME["copilot"]
    assert COPILOT.name == "copilot"
    assert COPILOT.harnesses == frozenset({"copilot"})
    assert "copilot" in {row.id for row in adapters()}

    # A Profile names it, so an automatic Task can freeze hand=copilot. The
    # runtimes that were already declared must keep their own Hand.
    assert placements()["copilot-operator"] == ("copilot", ())
    assert placements()["copilot-vscode-operator"] == ("copilot", ())
    assert placements()["claude-vscode-operator"] == ("claude-code", ())
    assert placements()["automation-operator"][0] == "pi"
    assert placements()["qa"][0] == "claude-code"

    profile = next(row for row in profile_descriptors() if row.name == "copilot-operator")
    assert profile.hand == "copilot"
    assert profile.compatible_harnesses == ("copilot",)
    assert profile.description

    # Automation admits the Hand itself; the gate reads the same catalog.
    assert any(row.name == "copilot" for row in hand_descriptors())

    # Assignment resolution is what Work calls to snapshot the Task's Hand.
    team = TeamApplication(
        Catalog(), Drafts(),
        actor=lambda: TeamActor("automation", founder=True,
                                permissions=frozenset({"team.govern"})),
        clock=lambda: "2026-10-27T00:00:00Z",
    )
    resolved = team.resolve_assignment("one-creator", "copilot-operator")
    assert resolved["profile"]["hand"] == "copilot"
    assert resolved["profile"]["compatible_harnesses"] == ["copilot"]
    vscode = team.resolve_assignment("one-creator", "copilot-vscode-operator")
    assert vscode["profile"]["hand"] == "copilot"
    claude_vscode = team.resolve_assignment(
        "one-creator", "claude-vscode-operator",
    )
    assert claude_vscode["profile"]["hand"] == "claude-code"

    # The dispatch gate accepts a Copilot Runner Agent on a Copilot-capable Host.
    decision = dispatch_decision(resource=RESOURCE, host_ref="host-1",
                                 agent={"harness": "copilot"}, host=HOST)
    assert decision["allowed"] is True
    assert decision["agent_harness"] == "copilot"
    assert decision["machine_ref"] == "machine://desk"

    # It still refuses a harness the slot does not declare, an unknown harness,
    # a Host that cannot run it, and a Host that is not online.
    _refuses(agent={"harness": "claude-native"})
    _refuses(agent={"harness": ""})
    _refuses(host={**HOST, "configured_harnesses": ("claude",)})
    _refuses(host={**HOST, "online": False})
    _refuses(host_ref="")

    print("oc_app Team: Copilot Hand, Profile and automatic dispatch admission pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
