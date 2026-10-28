"""Project declarations require a live Team Role for every Type."""

from __future__ import annotations

from oc_app.modules.project.adapters import declaration_validator
from oc_app.modules.project.adapters.declarations import catalog
from oc_app.modules.team.api.types import ProfileDescriptor


class TeamView:
    def __init__(self, *, include_goal: bool) -> None:
        self.include_goal = include_goal

    def profile_descriptors(self) -> tuple[ProfileDescriptor, ...]:
        rows = [
            ("area", "project"),
            ("strategy-role", "strategy"),
            ("product-role", "product"),
            ("engineering-role", "engineering"),
        ]
        if self.include_goal:
            rows.append(("goal", "project"))
        return tuple(
            ProfileDescriptor(
                name=name, hand="hermes", project="*", division=division,
                model="brain-model", description=name,
            )
            for name, division in rows
        )

    def hand_descriptors(self):
        return ()


def findings(*, include_goal: bool) -> list[dict]:
    catalog.configure_team_view(TeamView(include_goal=include_goal))
    declaration_validator.configure_declarations(catalog)
    return declaration_validator.check()


def main() -> int:
    complete = findings(include_goal=True)
    assert not [item for item in complete if item["level"] == "error"], complete
    assert not any(item["code"] == "S1-type-role-skipped" for item in complete)

    incomplete = findings(include_goal=False)
    type_errors = [item for item in incomplete if item["code"] == "S1-type-role"]
    assert type_errors and all("goal" in item["detail"] for item in type_errors)
    print("Project declarations: Type Role completeness gate passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
