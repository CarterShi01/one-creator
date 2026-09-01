"""Automation consumes Team declaration selectors without the retired Squad."""

from __future__ import annotations

from types import SimpleNamespace

from oc_app.modules.team.application import TeamActor, TeamApplication


class Catalog:
    def profiles(self):
        return (SimpleNamespace(
            name="automation-operator", hand="pi", project="*",
            division="operations/automation",
            to_dict=lambda: {"name": "automation-operator", "hand": "pi",
                             "compatible_harnesses": ["pi"]},
        ),)


class Drafts:
    def rows(self): return []
    def save(self, rows): return None


def main() -> int:
    app = TeamApplication(
        Catalog(), Drafts(), actor=lambda: TeamActor(
            "automation", founder=True,
            permissions=frozenset({"team.govern"}),
        ),
        clock=lambda: "2026-08-31T00:00:00Z",
    )
    selected = app.resolve_assignment(
        "one-creator", "automation-operator", "hand == pi"
    )
    assert selected["profile"]["compatible_harnesses"] == ["pi"]
    try:
        app.resolve_assignment("one-creator", "automation-operator", "hand == codex")
    except ValueError as error:
        assert "does not match automation selector" in str(error)
    else:
        raise AssertionError("selector mismatch was admitted")
    try:
        app.resolve_assignment("one-creator", "missing", "*")
    except ValueError as error:
        assert "not a declared Team Profile" in str(error)
    else:
        raise AssertionError("unknown Team Profile was admitted")
    print("Team assignment: declaration applicability and selector routing pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
