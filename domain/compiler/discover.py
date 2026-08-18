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
    "goal": "goal.manager:GoalManager",
    "infra": "infra.manager:InfraManager",
    "project": "project.manager:ProjectManager",
    "project-intent": "project.intent.manager:ProjectIntentManager",
    "team": "team.manager:TeamManager",
    "workitem": "project.workitem.manager:WorkItemManager",
}

# Where a domain's files live, for the domains whose directory is not simply the
# domain name. A domain's identity is a flat kebab-case id and can never carry a
# path segment (`domain/refs.py:26`), so a citizen's directory is free to move
# without any ref, schema or tool name moving with it. That freedom only holds
# while the location is stated in one place: spelling `repo / <domain>` at each
# use site turns "the domain is named X" into "the domain lives at ./X", and the
# two then have to be moved together in every file that assumed it.
DOMAIN_PATHS: dict[str, str] = {
    # Project Intent is a graph of one project's internal norms: every node
    # it can hold is addressed `project-intent://<project>/<node>`, so there
    # is no such thing as one outside a project. It keeps its own truth and
    # its own surface — living under `project/` says where it belongs, not
    # who owns it.
    "project-intent": "project/intent",
    # A WorkItem is keyed `workitem://<project>/<id>`: it always belongs to
    # one line of work. The directory says which line, not who owns the
    # facts — WorkItem alone answers "is this done", and Project holds none
    # of that.
    "workitem": "project/workitem",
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
