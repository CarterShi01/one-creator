"""Decision 1: ExpertCompose is an import source for the managed Team, not an authority.

A published ExpertNet Blueprint (schema_version 1) is projected with the
existing ``ExpertNetProfileCatalog`` and translated into the same closed,
typed Team graph drafts the Cockpit uses (``oc.team-graph-draft/1``): missing
Profiles are added, existing ones updated, Skills added or updated. Every
change is an ordinary previewed, admitted transaction; changes refused by
locks or barriers are reported, never forced.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from contexture.core.graph.errors import GraphError

from .graph_team_drafts import _paths, draft_commands, parse_graph_draft

_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def blueprint_specs(blueprint: Mapping[str, Any], definition) -> tuple[list[dict], list[dict]]:
    """Typed draft specs for one Blueprint against the current head (and skips)."""
    import yaml

    from oc_app.capabilities.team.declarations import hand_descriptors
    from oc_app.modules.team.adapters.expertcompose import ExpertNetProfileCatalog

    catalog = ExpertNetProfileCatalog(blueprint=lambda: dict(blueprint), hands=hand_descriptors)
    paths = _paths(definition)
    specs: list[dict] = []
    skipped: list[dict] = []
    for profile in catalog.profiles():
        name = profile.name
        if not _NAME.fullmatch(name):
            skipped.append({"profile": name, "reason": "profile name is not a Team node name"})
            continue
        instructions = (catalog.profile_body(name) or b"").decode("utf-8")
        description = profile.description or name
        exists = f"team/{name}" in paths
        if exists:
            specs.append({"op": "update_profile", "profile": name, "description": description,
                          "instructions": instructions})
        else:
            specs.append({"op": "add_profile", "profile": name, "hand": profile.hand,
                          "project": profile.project if profile.project != "*" else "one-creator",
                          "description": description, "instructions": instructions})
        for skill in profile.skills:
            body = (catalog.skill_body(skill) or b"").decode("utf-8")
            if not _NAME.fullmatch(skill):
                skipped.append({"profile": name, "skill": skill, "reason": "skill name is not a node name"})
                continue
            op = "update_skill" if exists and f"team/{name}/{skill}" in paths else "add_skill"
            specs.append({"op": op, "profile": name, "skill": skill, "description": skill,
                          "instructions": body})
    for spec in specs:  # validate through the same closed draft schema
        parse_graph_draft(yaml.safe_dump({"schema": "oc.team-graph-draft/1", **spec}))
    return specs, skipped


def import_blueprint(graph, blueprint: Mapping[str, Any], *, source: str) -> dict:
    """Apply a Blueprint to the managed graph as governed deployment transactions."""
    import yaml
    from uuid import uuid4

    from .graph_policy import later, utc_now
    with graph.policy.deployment("import ExpertCompose Blueprint"):
        specs, skipped = blueprint_specs(blueprint, graph.owner.read(graph.graph_id).definition)
    applied: list[dict] = []
    for index, spec in enumerate(specs):
        draft = {"draft_id": f"expertcompose-{source}-{index}"}
        parsed = parse_graph_draft(yaml.safe_dump({"schema": "oc.team-graph-draft/1", **spec}))
        with graph.policy.deployment("import ExpertCompose Blueprint"):
            head = graph.owner.read(graph.graph_id)
            try:
                commands = draft_commands(draft, parsed, head.definition)
                key = "oc.expertcompose." + uuid4().hex
                preview = graph.owner.preview({
                    "schema": "contexture.transaction/v1", "graph_id": graph.graph_id,
                    "base_revision": head.revision, "idempotency_key": key,
                    "reason": f"ExpertCompose {source}: {spec['op']} {spec['profile']}",
                    "correlation_id": key, "approval_ref": "oc.deployment.expertcompose",
                    "commands": commands,
                }, expires_at=later(utc_now(), 300))
                committed = graph.owner.commit(preview, approval_ref="oc.deployment.expertcompose")
                applied.append({**{k: spec[k] for k in ("op", "profile") }, **({"skill": spec["skill"]} if "skill" in spec else {}),
                                "revision": committed.get("revision")})
            except GraphError as error:
                skipped.append({**{k: spec[k] for k in ("op", "profile")},
                                **({"skill": spec["skill"]} if "skill" in spec else {}), "reason": error.code})
    return {"ok": True, "source": source, "applied": applied, "skipped": skipped}


__all__ = ["blueprint_specs", "import_blueprint"]
