"""Explicit authorities for every fact in the architecture disclosure tree.

Nothing here discovers directories.  A fact enters the architecture view only
when an owner names its authority, classification, source document and any
Runtime capability refs that must remain present at release time.
"""

from __future__ import annotations

from dataclasses import dataclass

from .business_roles import BUSINESS_DOMAINS


@dataclass(frozen=True, slots=True)
class SourceContract:
    key: str
    owner: str
    classification: str
    source: str
    runtime_refs: tuple[str, ...] = ()


CONTRACTS = (
    SourceContract(
        "architecture-decision",
        "OC Architecture",
        "design-decision",
        "docs/adr/0124-independent-architecture-disclosure-and-brain.md",
    ),
    SourceContract(
        "vertical-ownership-decision",
        "OC Architecture",
        "design-decision",
        "docs/adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md",
    ),
    SourceContract(
        "task-work-decision",
        "OC Architecture",
        "design-decision",
        "docs/adr/0126-kanboard-task-omnigent-hand-prefect-attempt.md",
        ("work/task-graph", "work/task-attempts", "hands/task-sessions"),
    ),
    SourceContract(
        "product-direction",
        "Goal + Project + Work",
        "owner-module-contract",
        "docs/design/20-modules/work.md",
        ("goal/list-goals", "project/list-projects", "work/task-graph"),
    ),
    SourceContract(
        "hand-management",
        "Account + Team",
        "owner-module-contract",
        "docs/design/20-modules/collaboration.md",
        ("account/get-my-account", "team/ops/list-hands"),
    ),
    SourceContract(
        "work-execution",
        "Work",
        "owner-module-contract",
        "docs/design/20-modules/work.md",
        ("work/task-graph", "work/task-attempts"),
    ),
    SourceContract(
        "hands-control",
        "Hands Plane",
        "product-responsibility-contract",
        "docs/design/20-modules/work.md",
        ("hands/capabilities", "hands/task-sessions", "hands/task-session-get"),
    ),
    SourceContract(
        "kanboard",
        "Kanboard",
        "external-authority",
        "docs/design/20-modules/work.md",
        ("work/task-graph",),
    ),
    SourceContract(
        "prefect",
        "Prefect",
        "runtime-provider",
        "docs/design/20-modules/work.md",
        ("work/task-attempts",),
    ),
    SourceContract(
        "omnigent",
        "Omnigent",
        "runtime-provider",
        "docs/design/20-modules/work.md",
        ("hands/task-session-get",),
    ),
    SourceContract(
        "resident-automation",
        "Schedule + Agent Run",
        "owner-module-contract",
        "docs/design/40-runtime/runtime.md",
        ("schedule/list-schedule",),
    ),
    SourceContract(
        "hermes",
        "Resident Hermes",
        "runtime-provider",
        "docs/design/40-runtime/integrations.md",
        ("schedule/schedule-run-output",),
    ),
    SourceContract(
        "knowledge",
        "Memory + Notebook",
        "owner-module-contract",
        "docs/design/60-data/authorities.md",
        ("notebook/search", "memory/append"),
    ),
    SourceContract(
        "silverbullet",
        "Notebook provider",
        "external-authority",
        "docs/design/60-data/authorities.md",
        ("notebook/read",),
    ),
    SourceContract(
        "deployment",
        "Operations",
        "deployment-declaration",
        "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
    ),
    SourceContract(
        "business-domain-catalog",
        "OC App owner modules",
        "runtime-domain-projection",
        "oc_app/bootstrap/application.py",
        tuple(domain.runtime_ref for domain in BUSINESS_DOMAINS),
    ),
)

BY_KEY = {contract.key: contract for contract in CONTRACTS}

# Every disclosed node is deliberately tied to one or more contracts.  Adding
# a node without extending this table makes validation fail closed.
NODE_SOURCE_KEYS = {
    "one-creator-system": ("architecture-decision", "vertical-ownership-decision"),
    "one-creator-system/brain": ("architecture-decision", "vertical-ownership-decision"),
    "one-creator-system/product-direction": ("product-direction", "task-work-decision"),
    "one-creator-system/hand-management": ("hand-management",),
    "one-creator-system/hand-management/hands-control": (
        "hands-control", "task-work-decision",
    ),
    "one-creator-system/hand-management/hands-control/provider-omnigent": (
        "omnigent",
    ),
    "one-creator-system/resident-automation": ("resident-automation",),
    "one-creator-system/resident-automation/provider-hermes": (
        "hermes",
    ),
    "one-creator-system/work-lifecycle": ("work-execution", "task-work-decision"),
    "one-creator-system/work-lifecycle/task-authority": (
        "work-execution", "task-work-decision",
    ),
    "one-creator-system/work-lifecycle/task-authority/authority-kanboard": (
        "kanboard", "task-work-decision",
    ),
    "one-creator-system/work-lifecycle/task-automation": (
        "work-execution", "task-work-decision",
    ),
    "one-creator-system/work-lifecycle/task-automation/provider-prefect": (
        "prefect", "task-work-decision",
    ),
    "one-creator-system/knowledge-context": ("knowledge",),
    "one-creator-system/knowledge-context/provider-silverbullet": (
        "silverbullet",
    ),
    "one-creator-system/deployment-boundaries": ("deployment",),
    "one-creator-business": ("business-domain-catalog",),
    **{
        f"one-creator-business/{domain.name}": ("business-domain-catalog",)
        for domain in BUSINESS_DOMAINS
    },
}


__all__ = ["BY_KEY", "CONTRACTS", "NODE_SOURCE_KEYS", "SourceContract"]
