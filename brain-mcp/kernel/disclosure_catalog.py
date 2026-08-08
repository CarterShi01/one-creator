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


def mutation_tools(*, domains=None, command_exposure=None, catalog=None):
    catalog = catalog or load()
    wanted_domains = set(domains or [])
    out = []
    for name, item in ((catalog.get("indexes") or {}).get("mutations_by_name") or {}).items():
        domain = item.get("domain")
        if wanted_domains and domain not in wanted_domains:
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
