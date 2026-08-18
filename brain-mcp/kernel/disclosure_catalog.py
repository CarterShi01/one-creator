"""Read-only helpers over DomainSurfaceCatalog v2 and Brain application policy."""
from __future__ import annotations

import json
import os

import _repo
from application_surface_policy import APPLICATION_MUTATIONS


CATALOG_PATH = os.path.join(_repo.REPO, ".gen", "domain-surfaces.v2.json")


def load(path=CATALOG_PATH):
    with open(path, encoding="utf-8") as stream:
        document = json.load(stream)
    if document.get("schema") != "oc.domain-surface-catalog/2":
        raise ValueError("unsupported DomainSurfaceCatalog")
    return document


def _name(domain):
    return str(domain.get("ref") or "").removeprefix("domain://")


def domain_summaries(catalog=None):
    out = []
    for domain in (catalog or load()).get("domains") or []:
        operator = domain.get("operator") or {}
        schemes = sorted({str(item.get("uri_template") or "").split("://", 1)[0]
                          for item in domain.get("resources") or []
                          if "://" in str(item.get("uri_template") or "")})
        out.append({
            "domain": _name(domain), "title": domain.get("title"),
            "summary": domain.get("summary"), "manager": operator.get("id"),
            "manager_status": "implemented" if operator else None,
            "commands": [], "refs": schemes,
        })
    return out


def implemented_resource_templates(catalog=None):
    return sorted({str(item["uri_template"])
                   for domain in (catalog or load()).get("domains") or []
                   for item in domain.get("resources") or []
                   if item.get("status") == "implemented"})


def mutations(catalog=None):
    out = {}
    for domain in (catalog or load()).get("domains") or []:
        name = _name(domain)
        for operation in domain.get("operations") or []:
            if operation.get("kind") != "mutation":
                continue
            source = str(operation["source_name"])
            out[source] = {
                "name": source, "domain": name,
                "kind": operation.get("contract_kind") or "mutation",
                "publication": operation.get("publication") or "internal",
                "writes": list(operation.get("writes") or []),
                "approval": operation.get("approval") or "none",
                "validators": list(operation.get("validators") or []),
                # No fallback: every compiled mutation carries this, and guessing
                # `<domain>/manager.py` would satisfy `mutation_contract.require`
                # with a path that is only right while a citizen's directory
                # happens to be its name.
                "implemented_by": operation.get("implemented_by") or "",
                "status": operation.get("status") or "implemented",
            }
    for name, value in APPLICATION_MUTATIONS.items():
        out[name] = {"name": name, "status": "implemented", **value}
    return out


def mutation_tools(*, domains=None, command_exposure=None, catalog=None,
                   include_internal=False):
    wanted = set(domains or ())
    out = []
    for name, item in mutations(catalog).items():
        if wanted and item["domain"] not in wanted:
            continue
        publication = item.get("publication")
        if not include_internal and publication == "internal":
            continue
        exposure = "l3" if publication == "public" else "hidden"
        if command_exposure and exposure != command_exposure:
            continue
        out.append(name)
    return sorted(set(out))


def command_bundle(name, catalog=None):
    """Commands are Distribution entrypoints, not a Brain/Domain artifact."""
    return None


def profile_ask_management_profiles(catalog=None):
    """Brain runtime policy for synchronous management dispatch.

    Agent Profile owns identity/content; this function only grants a runtime
    dispatch mode after confirming the matching Domain operator exists.
    """
    operators = {str((domain.get("operator") or {}).get("id"))
                 for domain in (catalog or load()).get("domains") or []}
    if "infra-manager" not in operators:
        return {}
    return {"infra-manager": {"domain": "infra", "hand": "hermes",
                              "skills": ["infra-ops-lifecycle"],
                              "tasks": ["manage"]}}


__all__ = ["CATALOG_PATH", "command_bundle", "domain_summaries",
           "implemented_resource_templates", "load", "mutation_tools",
           "mutations", "profile_ask_management_profiles"]
