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
        "Project + Work",
        "owner-module-contract",
        "docs/design/20-modules/work.md",
        ("project/list-projects", "work/task-graph"),
    ),
    SourceContract(
        "hand-management",
        "Account + Team",
        "owner-module-contract",
        "docs/design/20-modules/collaboration.md",
        ("account/get-my-account", "team/ops/inspect/list-hands"),
    ),
    SourceContract(
        "task-work",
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
        "resident-capabilities",
        "Resident",
        "owner-module-contract",
        "docs/design/40-runtime/integrations.md",
        (
            "resident/manifest", "resident/providers/list",
            "resident/automations/definitions/list", "resident/connections/list",
        ),
    ),
    SourceContract(
        "knowledge",
        "Project Resources + Notebook",
        "owner-module-contract",
        "docs/design/60-data/authorities.md",
        ("notebook/search", "project/resource/search"),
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
    "one-creator-system/resident-capabilities": ("resident-capabilities",),
    "one-creator-system/resident-capabilities/provider-contract": (
        "resident-capabilities",
    ),
    "one-creator-system/resident-capabilities/eventual-observation": (
        "resident-capabilities",
    ),
    "one-creator-system/work-lifecycle": ("task-work", "task-work-decision"),
    "one-creator-system/work-lifecycle/task-authority": (
        "task-work", "task-work-decision",
    ),
    "one-creator-system/work-lifecycle/task-authority/authority-kanboard": (
        "kanboard", "task-work-decision",
    ),
    "one-creator-system/work-lifecycle/task-automation": (
        "task-work", "task-work-decision",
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
