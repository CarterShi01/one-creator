"""Fully wired Project declaration catalog for repository-side tooling."""

from oc_app.capabilities.team import declarations as team_declarations
from oc_app.modules.goal.adapters.declarations import YamlGoalDeclarationView
from oc_app.modules.project.adapters.declarations import catalog
from oc_app.modules.team.adapters import ContextureProfileCatalog


catalog.configure_goal_view(YamlGoalDeclarationView())
catalog.configure_team_view(ContextureProfileCatalog(
    profiles=team_declarations.profile_descriptors,
    hands=team_declarations.hand_descriptors,
    profile_body=team_declarations.profile_body,
    skill_body=team_declarations.skill_body,
))


def __getattr__(name: str):
    return getattr(catalog, name)


__all__ = [name for name in dir(catalog) if not name.startswith("_")]
