"""DomainSurface OperatorSpec → System AgentProfile."""
from __future__ import annotations

from profile_model import AgentProfile, Requirement
from profile_refs import content_ref, profile_ref, skill_ref, team_resource_ref


def project(domain: dict[str, object], team_api, store) -> AgentProfile | None:
    operator = domain.get("operator")
    if not operator:
        return None
    name = str(operator["id"])
    try:
        legacy = team_api.role_view(name)
    except KeyError:
        legacy = {"name": name, "hand": "hermes", "description": operator["summary"],
                  "skills": [], "mcp": [], "plugins": [], "execution": {}}
    body = team_api.role_body(name)
    if body is None:
        refs = "\n".join(f"- `{ref}`" for ref in operator.get("operations") or ())
        body = (f"# {name}\n\n{operator['summary']}\n\n## Logical operations\n{refs}\n").encode()
    instruction = content_ref("agent-profile", "policy", name)
    store.add(instruction, body, provenance="domain-operator+legacy-system-policy")

    skills = []
    for skill in legacy.get("skills") or ():
        content = team_api.skill_body(skill)
        cref = None
        if content is not None:
            cref = content_ref("agent-profile", "skill", skill)
            if cref not in store.records:
                store.add(cref, content, provenance="legacy-system-skill")
        skills.append(Requirement(skill_ref("agent-profile", skill), source_name=skill,
                                  content_ref=cref))
    hand = str(legacy.get("hand") or "hermes")
    return AgentProfile(
        ref=profile_ref("system", name), kind="system", source_ref=str(domain["ref"]),
        display_name=name.replace("-", " ").title(),
        routing_description=str(legacy.get("description") or operator["summary"]),
        instructions=(instruction,), hands=(f"hand://{hand}",),
        primary_hand=f"hand://{hand}", skills=tuple(skills),
        operations=tuple(Requirement(ref) for ref in operator.get("operations") or ()),
        resources=(tuple(Requirement(ref) for ref in operator.get("resources") or ())
                   + tuple(Requirement(team_resource_ref(item), source_name=item)
                           for item in legacy.get("mcp") or ())),
        plugins=tuple(Requirement(team_resource_ref(item), source_name=item)
                      for item in legacy.get("plugins") or ()),
        constraints={"invocation": operator.get("invocation") or "manage",
                     "scope": "project", "target_features": ["isolated-profile"]},
    )


__all__ = ["project"]
