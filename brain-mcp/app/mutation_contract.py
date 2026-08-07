"""Mutation contract lookup backed by the generated Capability Catalog."""

from __future__ import annotations

import disclosure_catalog


class MutationContractError(RuntimeError):
    pass


def get(name, catalog=None):
    catalog = catalog or disclosure_catalog.load()
    item = ((catalog.get("indexes") or {}).get("mutations_by_name") or {}).get(name)
    if not item:
        return None
    domain_name = item.get("domain")
    domain = next((d for d in catalog.get("domains") or []
                   if d.get("domain") == domain_name), None)
    if not domain:
        return None
    mutation = next((m for m in domain.get("mutations") or []
                     if m.get("name") == name), None)
    return mutation


def require(name, catalog=None):
    contract = get(name, catalog)
    if not contract:
        raise MutationContractError("mutation is not declared in capability catalog: %s" % name)
    if contract.get("status", "implemented") != "implemented":
        raise MutationContractError("mutation is not implemented: %s" % name)
    for key in ("writes", "approval", "implemented_by", "validate_after"):
        if not contract.get(key):
            raise MutationContractError("mutation %s missing %s" % (name, key))
    return contract
