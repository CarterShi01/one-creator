"""DomainSurface OperatorSpec → System AgentProfile."""
from __future__ import annotations

from pathlib import Path

from profile_model import AgentProfile, Requirement
from profile_refs import content_ref, profile_ref, skill_ref, team_resource_ref


# The legacy DomainSurface catalog remains temporarily useful for determining
# which operating roles exist.  Its operation identifiers are not published:
# Contexture owns the executable capability namespace.
_NATIVE_OPERATION = {
    "domain://activity/operation/beat": "activity/activity-beat",
    "domain://activity/operation/scan": "activity/activity-scan",
    "domain://activity/operation/dismiss": "activity/activity-dismiss",
    "domain://activity/operation/query": "activity/activity-query",
    "domain://architecture/operation/map": "architecture/map",
    "domain://architecture/operation/locate": "architecture/locate",
    "domain://architecture/operation/impact": "architecture/impact",
    "domain://infra/operation/query": "infra/query",
}

_NATIVE_RESOURCE_OPERATION = {
    "domain://team/resource/roster": "team/list-roster",
    "domain://team/resource/surface": "team/scope-roster",
    "domain://team/resource/surface-scoped": "team/scope-roster",
    "domain://team/resource/role": "team/get-role",
    "domain://team/resource/resources": "team/list-resources",
}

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

# Several migrated OC domains intentionally no longer carry the retired
# ``operator`` metadata in the legacy surface catalog.  System operating roles
# are still real Distribution inputs, so declare their Domain ownership here
# rather than letting a missing legacy field silently delete a role.
DOMAIN_SYSTEM_ROLE = {
    "domain://goal": "goal-manager",
    "domain://project": "project-manager",
    "domain://project-intent": "project-intent-manager",
    "domain://workitem": "workitem-manager",
}


def project(domain: dict[str, object], team_api, store) -> AgentProfile | None:
    operator = domain.get("operator")
    if not operator and str(domain.get("ref") or "") in DOMAIN_SYSTEM_ROLE:
        operator = {"id": DOMAIN_SYSTEM_ROLE[str(domain["ref"])],
                    "summary": str(domain.get("summary") or domain.get("title") or "")}
    if not operator:
        return None
    name = str(operator["id"])
    binding = SYSTEM_BINDINGS.get(name, {})
    legacy = {"name": name, "hand": "hermes", "description": operator["summary"],
              "skills": binding.get("skills", []), "mcp": binding.get("mcp", []),
              "plugins": [], "execution": {}}
    # The old AgentProfile directory is no longer a content authority.  Its
    # projector remains temporarily while Distribution's compiler is moved,
    # but it reads application-owned Role/Skill assets exclusively.
    system_root = Path(__file__).resolve().parents[3] / "oc_app" / "roles" / "system"
    policy = system_root / "policies" / f"{name}.md"
    body = policy.read_bytes() if policy.is_file() else None
    if body is None:
        refs = "\n".join(f"- `{ref}`" for ref in operator.get("operations") or ())
        body = (f"# {name}\n\n{operator['summary']}\n\n## Logical operations\n{refs}\n").encode()
    instruction = content_ref("oc-app", "system-policy", name)
    store.add(instruction, body, provenance="domain-operator+oc-app-system-role")

    skills = []
    for skill in legacy.get("skills") or ():
        local_skill = system_root / "skills" / f"{skill}.md"
        content = local_skill.read_bytes() if local_skill.is_file() else team_api.skill_body(skill)
        cref = None
        if content is not None:
            cref = content_ref("oc-app", "system-skill", skill)
            if cref not in store.records:
                store.add(cref, content, provenance="oc-app-system-skill")
        skills.append(Requirement(skill_ref("oc-app", skill), source_name=skill,
                                  content_ref=cref))
    hand = str(legacy.get("hand") or "hermes")
    operations = []
    for legacy_ref in operator.get("operations") or ():
        native_ref = _NATIVE_OPERATION.get(str(legacy_ref))
        if native_ref is None:
            raise ValueError(f"no native OC App operation mapping for {legacy_ref}")
        operations.append(Requirement(f"oc-app://tool/{native_ref}"))
    resources = []
    for legacy_ref in operator.get("resources") or ():
        native_ref = _NATIVE_RESOURCE_OPERATION.get(str(legacy_ref))
        if native_ref is None:
            resources.append(Requirement(str(legacy_ref)))
        else:
            operations.append(Requirement(f"oc-app://tool/{native_ref}"))
    unique_operations = tuple({item.ref: item for item in operations}.values())
    return AgentProfile(
        ref=profile_ref("system", name), kind="system", source_ref=str(domain["ref"]),
        display_name=name.replace("-", " ").title(),
        discovery_description=_short_description(
            str(legacy.get("description") or operator["summary"])),
        routing_description=str(legacy.get("description") or operator["summary"]),
        instructions=(instruction,), hands=(f"hand://{hand}",),
        primary_hand=f"hand://{hand}", skills=tuple(skills),
        operations=unique_operations,
        resources=(tuple(resources)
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
