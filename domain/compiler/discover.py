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
    "project-intent": "project-intent.manager:ProjectIntentManager",
    "team": "team.manager:TeamManager",
    "workitem": "workitem.manager:WorkItemManager",
}


def manifests(repo: Path) -> list[tuple[Path, dict[str, object]]]:
    out = []
    for name in DOMAIN_DIRS:
        if name in MANAGERS:
            out.append((repo / name / "manager.py", {"domain": name}))
            continue
        path = repo / name / "domain.yaml"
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


__all__ = ["DOMAIN_DIRS", "MANAGERS", "manager_class", "manifests"]
