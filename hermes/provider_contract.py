"""Stable authority boundary for the resident Hermes provider.

This is provider metadata, not an OC App capability declaration.
"""

from __future__ import annotations


def provider_contract() -> dict[str, object]:
    return {
        "provider": "hermes",
        "identities": ["hand", "resident-agent-provider"],
        "responsibilities": [
            "cockpit-assistant-session",
            "external-interaction",
            "scheduled-trigger",
        ],
        "state_store": "provider.hermes.home",
        "business_write_via": "oc-app",
        "forbidden_authorities": [
            "brain",
            "business-orchestrator",
            "kanboard-task",
            "backlog-card-dag",
            "oc-memory",
            "storage",
        ],
    }


__all__ = ["provider_contract"]
