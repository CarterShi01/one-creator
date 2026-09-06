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


def information_provider_contract() -> dict[str, object]:
    return {
        "provider": "information-hermes",
        "identities": ["resident-information-provider"],
        "responsibilities": ["information-processing"],
        "fixed_role": "info-interaction-officer",
        "state_store": "provider.hermes-information.home",
        "business_write_via": "oc-app",
        "external_delivery_via": "information-outbox",
        "allowed_role_refs": ["information", "team", "goal", "project", "work", "notebook", "memory"],
        "forbidden_authorities": ["business-orchestrator", "kanboard-task", "oc-memory"],
    }


def cron_provider_contract() -> dict[str, object]:
    return {
        "provider": "hermes-cron",
        "identities": ["scheduled-agent-provider"],
        "responsibilities": ["scheduled-trigger", "schedule-provider"],
        "state_store": "provider.hermes-cron.home",
        "business_write_via": "oc-app",
        "allowed_role_refs": ["team", "work"],
        "forbidden_authorities": ["business-orchestrator", "kanboard-task", "oc-memory"],
    }


def notebook_provider_contract() -> dict[str, object]:
    return {
        "provider": "notebook-hermes",
        "identities": ["resident-notebook-provider"],
        "responsibilities": ["interactive-vault-management"],
        "fixed_role": "notebook-editor",
        "state_store": "provider.hermes-notebook.home",
        "business_write_via": "oc-app",
        "allowed_role_refs": ["notebook", "team/notebook-editor"],
        "forbidden_authorities": ["direct-vault-filesystem", "git-sync", "oc-memory"],
    }


__all__ = ["provider_contract", "cron_provider_contract", "information_provider_contract", "notebook_provider_contract"]
