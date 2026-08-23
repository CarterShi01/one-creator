"""Team public BusinessRole view → Business AgentProfile."""
from __future__ import annotations

from profile_model import AgentProfile, Requirement
from profile_refs import content_ref, profile_ref, skill_ref, team_resource_ref


def project(role: dict[str, object], team_api, store) -> AgentProfile:
    name = str(role["name"])
    body = team_api.role_body(name)
    if body is None:
        body = (f"# {name}\n\n{role['description']}\n").encode()
    instruction = content_ref("team", "role", name)
    store.add(instruction, body, provenance="team-business-role")

    skills = []
    for skill in role.get("skills") or ():
        content = team_api.skill_body(skill)
        cref = None
        if content is not None:
            cref = content_ref("team", "skill", skill)
            if cref not in store.records:
                store.add(cref, content, provenance="team-business-skill")
        skills.append(Requirement(skill_ref("team", skill), source_name=skill,
                                  content_ref=cref))

    hand_names = [str(role["hand"])]
    for fallback in (role.get("execution") or {}).get("fallback_hands") or ():
        if fallback not in hand_names:
            hand_names.append(str(fallback))
    hands = tuple(f"hand://{hand}" for hand in hand_names)
    operations = []
    for connector, allow in sorted((role.get("mcp_grants") or {}).items()):
        for wire_name in allow or ():
            operations.append(Requirement(
                team_api.connector_operation_ref(str(connector), str(wire_name)),
                source_name=str(wire_name),
            ))
    for ref in role.get("oc_app_grants") or ():
        value = str(ref).strip()
        if value:
            operations.append(Requirement(f"oc-app://tool/{value}", source_name=value))
    return AgentProfile(
        ref=profile_ref("business", name), kind="business",
        source_ref=f"team://role/{name}", display_name=name.replace("-", " ").title(),
        discovery_description=_short_description(str(role["description"])),
        routing_description=str(role["description"]), instructions=(instruction,),
        hands=hands, primary_hand=hands[0], skills=tuple(skills),
        operations=tuple(operations),
        resources=tuple(Requirement(team_resource_ref(item), source_name=item)
                        for item in role.get("mcp") or ()),
        plugins=tuple(Requirement(team_resource_ref(item), source_name=item)
                      for item in role.get("plugins") or ()),
        constraints={"invocation": "execute", "scope": role.get("project") or "*",
                     "division": role.get("division")},
    )


def _short_description(value: str, limit: int = 180) -> str:
    compact = " ".join(value.split())
    for marker in ("【交付物】", "【不做】"):
        compact = compact.split(marker, 1)[0].rstrip(" ;；,，")
    if len(compact) <= limit:
        return compact
    return compact[:limit - 1].rstrip(" ;；,，") + "…"


__all__ = ["project"]
