"""Read-only helpers over the generated Domain Capability Catalog."""

from __future__ import annotations

import json
import os

import _repo


CATALOG_PATH = os.path.join(_repo.REPO, ".gen", "domain-capabilities.v1.json")


def load(path=CATALOG_PATH):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def domain_summaries(catalog=None):
    catalog = catalog or load()
    out = []
    for domain in catalog.get("domains") or []:
        manager = domain.get("manager") or {}
        out.append({
            "domain": domain.get("domain"),
            "title": domain.get("title"),
            "summary": domain.get("summary"),
            "manager": manager.get("profile"),
            "manager_status": manager.get("status"),
            "commands": [item.get("name") for item in domain.get("commands") or []],
            "refs": list(domain.get("refs") or []),
        })
    return out


def implemented_resource_templates(catalog=None):
    catalog = catalog or load()
    templates = []
    for uri, item in (catalog.get("indexes") or {}).get("resources_by_uriTemplate", {}).items():
        if item.get("status") == "implemented":
            templates.append(uri)
    return sorted(templates)


def mutation_tools(*, domains=None, command_exposure=None, catalog=None,
                   include_internal=False):
    """Write verbs on this domain's **tool surface**.

    Excludes anything with `exposure == "internal"`: those verbs **were
    never registered as MCP tools** in the first place -- they're typed
    writes living underneath a facade (`ledger_append`/`ledger_ack`
    behind `workitem_ledger`, `role_upsert`/`resource_upsert` behind
    `team_upsert`).

    The manifest used to not record `exposure` at all, so there was
    nothing to filter on, and this function's derived "tool surface"
    ended up with four extra names that were never actually registered.
    The downstream consumer of that surface is
    `persona.WORKITEM_MUTATIONS` and `DECLARE` -- the **intent closed
    set**. Four unregistered tools leaking into that closed set broke
    `selftest_platform`'s master gate; the real risk runs the other way:
    someone could one day grant permissions by reading this closed set
    and end up granting four surfaces that don't exist.

    `include_internal=True` is for callers that genuinely need to see
    "every typed write" (audits, inventories); the default leaves it out
    -- the default should be the option that can't cause harm.
    """
    catalog = catalog or load()
    wanted_domains = set(domains or [])
    out = []
    for name, item in ((catalog.get("indexes") or {}).get("mutations_by_name") or {}).items():
        domain = item.get("domain")
        if wanted_domains and domain not in wanted_domains:
            continue
        if not include_internal and item.get("exposure") == "internal":
            continue
        if command_exposure and item.get("command_exposure") != command_exposure:
            continue
        out.append(item.get("tool") or name)
    return sorted(set(out))


def command_bundle(name, catalog=None):
    catalog = catalog or load()
    command = ((catalog.get("indexes") or {}).get("commands_by_name") or {}).get(name)
    if not command:
        return None
    domain_name = command.get("domain")
    domain = next((item for item in catalog.get("domains") or []
                   if item.get("domain") == domain_name), None)
    if not domain:
        return None
    disclosure = domain.get("disclosure") or {}
    return {
        "command": name,
        "domain": domain_name,
        "summary": domain.get("summary"),
        "purpose": command.get("purpose"),
        "description": command.get("description"),
        "argument_hint": command.get("argument_hint"),
        "command_file": command.get("command_file"),
        "phases": list(command.get("phases") or []),
        "resources": list(((disclosure.get("l2") or {}).get("resources")) or []),
        "tools": list(((disclosure.get("l3") or {}).get("tools")) or []),
        "manager": domain.get("manager") or {},
    }


def profile_ask_management_profiles(catalog=None):
    catalog = catalog or load()
    out = {}
    for domain in catalog.get("domains") or []:
        manager = domain.get("manager") or {}
        ask = manager.get("profile_ask") or {}
        profile = manager.get("profile")
        if manager.get("status") == "implemented" and profile and ask.get("enabled"):
            out[profile] = {
                "domain": domain.get("domain"),
                "hand": manager.get("hand"),
                "skills": list(manager.get("skills") or []),
                "tasks": list(ask.get("tasks") or []),
            }
    return out
