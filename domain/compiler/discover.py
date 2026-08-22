"""Discover concrete Domain manifests without importing consumer modules."""
from __future__ import annotations

from pathlib import Path

import yaml


DOMAIN_DIRS = (
    "activity", "architecture", "desk", "goal", "infra", "memory", "notebook",
    "project", "project-intent", "team", "workitem",
)

MANAGERS = {
    "activity": "activity.manager:ActivityManager",
    "architecture": "architecture.manager:ArchitectureManager",
    "infra": "infra.manager:InfraManager",
    "team": "team.manager:TeamManager",
}

# Where a domain's files live, for the domains whose directory is not simply the
# domain name. A domain's identity is a flat kebab-case id and can never carry a
# path segment (`domain/refs.py:26`), so a citizen's directory is free to move
# without any ref, schema or tool name moving with it. That freedom only holds
# while the location is stated in one place: spelling `repo / <domain>` at each
# use site turns "the domain is named X" into "the domain lives at ./X", and the
# two then have to be moved together in every file that assumed it.
DOMAIN_PATHS: dict[str, str] = {
    "project": "oc_app/domains/project",
    "goal": "oc_app/domains/goal",
    "project-intent": "oc_app/domains/project_intent",
    "workitem": "oc_app/domains/workitem",
}


def domain_dir(repo: Path, domain: str) -> Path:
    """The directory holding one domain's declaration and owned source."""
    return repo / DOMAIN_PATHS.get(domain, domain)


def manifests(repo: Path) -> list[tuple[Path, dict[str, object]]]:
    out = []
    for name in DOMAIN_DIRS:
        if name in MANAGERS:
            out.append((domain_dir(repo, name) / "manager.py", {"domain": name}))
            continue
        path = domain_dir(repo, name) / "domain.yaml"
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if document.get("domain") != name:
            raise ValueError(f"{path}: domain identity mismatch")
        out.append((path, document))
    return out


def manager_class(domain: str):
    spec = MANAGERS.get(domain)
    if not spec:
        return None
    module_name, class_name = spec.split(":", 1)
    module = __import__(module_name, fromlist=[class_name])
    return getattr(module, class_name)


__all__ = ["DOMAIN_DIRS", "DOMAIN_PATHS", "MANAGERS", "domain_dir",
           "manager_class", "manifests"]
