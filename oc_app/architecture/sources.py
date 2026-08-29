"""Explicit authorities for every fact in the architecture disclosure tree.

Nothing here discovers directories.  A fact enters the architecture view only
when an owner names its authority, classification, source document and any
Runtime capability refs that must remain present at release time.
"""

from __future__ import annotations

from dataclasses import dataclass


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
        "product-direction",
        "Goal + Project + WorkItem",
        "owner-module-contract",
        "docs/design/20-modules/modules.md",
        ("goal/list-goals", "project/list-projects", "workitem/list-workitems"),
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
        "WorkPlan + Execution",
        "owner-module-contract",
        "docs/design/20-modules/work.md",
        ("work-execution/commit-plan", "work-execution/next-work"),
    ),
    SourceContract(
        "hands-control",
        "Hands Plane",
        "product-responsibility-contract",
        "docs/adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md",
        ("hands/capabilities", "hands/create-managed-session"),
    ),
    SourceContract(
        "kanboard",
        "Kanboard",
        "external-authority",
        "docs/design/40-runtime/runner.md",
        ("work-execution/card-subgraph",),
    ),
    SourceContract(
        "prefect",
        "Prefect",
        "runtime-provider",
        "docs/design/40-runtime/runner.md",
        ("work-execution/check-run",),
    ),
    SourceContract(
        "omnigent",
        "Omnigent",
        "runtime-provider",
        "docs/design/40-runtime/runtime.md",
        ("hands/session-get",),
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
)

BY_KEY = {contract.key: contract for contract in CONTRACTS}

# Every disclosed node is deliberately tied to one or more contracts.  Adding
# a node without extending this table makes validation fail closed.
NODE_SOURCE_KEYS = {
    "one-creator-system": ("architecture-decision", "vertical-ownership-decision"),
    "one-creator-system/brain": ("architecture-decision", "vertical-ownership-decision"),
    "one-creator-system/product-direction": ("product-direction",),
    "one-creator-system/hand-management": ("hand-management",),
    "one-creator-system/hand-management/hands-control": ("hands-control",),
    "one-creator-system/hand-management/hands-control/provider-omnigent": (
        "omnigent",
    ),
    "one-creator-system/resident-automation": ("resident-automation",),
    "one-creator-system/resident-automation/provider-hermes": (
        "hermes",
    ),
    "one-creator-system/work-lifecycle": ("work-execution",),
    "one-creator-system/work-lifecycle/work-execution": ("work-execution",),
    "one-creator-system/work-lifecycle/work-execution/authority-kanboard": (
        "kanboard",
    ),
    "one-creator-system/work-lifecycle/work-execution/provider-prefect": (
        "prefect",
    ),
    "one-creator-system/knowledge-context": ("knowledge",),
    "one-creator-system/knowledge-context/provider-silverbullet": (
        "silverbullet",
    ),
    "one-creator-system/deployment-boundaries": ("deployment",),
}


__all__ = ["BY_KEY", "CONTRACTS", "NODE_SOURCE_KEYS", "SourceContract"]
