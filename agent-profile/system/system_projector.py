"""DomainSurface OperatorSpec → System AgentProfile."""
from __future__ import annotations

from pathlib import Path

from profile_model import AgentProfile, Requirement
from profile_refs import content_ref, profile_ref, skill_ref, team_resource_ref

SYSTEM_BINDINGS = {
    "goal-manager": {"skills": ["goal-governance"]},
    "infra-manager": {"skills": ["infra-ops-lifecycle"]},
    "project-intent-manager": {"skills": ["project-intent-governance"]},
    "project-manager": {"skills": ["project-governance"]},
    "system-architect": {"skills": ["system-architecture"]},
    "team-builder": {"skills": ["github", "learn-from-agency-agents", "learn-from-yao",
                                "research", "skill-creator", "skill-eval-gate",
                                "team-ops-lifecycle"], "mcp": ["team-ops"]},
    "workitem-manager": {"skills": ["workitem-governance"]},
}


def project(domain: dict[str, object], team_api, store) -> AgentProfile | None:
    operator = domain.get("operator")
    if not operator:
        return None
    name = str(operator["id"])
    binding = SYSTEM_BINDINGS.get(name, {})
    legacy = {"name": name, "hand": "hermes", "description": operator["summary"],
              "skills": binding.get("skills", []), "mcp": binding.get("mcp", []),
              "plugins": [], "execution": {}}
    system_root = Path(__file__).resolve().parent
    policy = system_root / "policies" / f"{name}.md"
    body = policy.read_bytes() if policy.is_file() else None
    if body is None:
        refs = "\n".join(f"- `{ref}`" for ref in operator.get("operations") or ())
        body = (f"# {name}\n\n{operator['summary']}\n\n## Logical operations\n{refs}\n").encode()
    instruction = content_ref("agent-profile", "policy", name)
    store.add(instruction, body, provenance="domain-operator+legacy-system-policy")

    skills = []
    for skill in legacy.get("skills") or ():
        local_skill = system_root / "skills" / f"{skill}.md"
        content = local_skill.read_bytes() if local_skill.is_file() else team_api.skill_body(skill)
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
        discovery_description=_short_description(
            str(legacy.get("description") or operator["summary"])),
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


def _short_description(value: str, limit: int = 180) -> str:
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return compact[:limit - 1].rstrip(" ;；,，") + "…"


__all__ = ["project"]
