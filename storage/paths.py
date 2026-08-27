#!/usr/bin/env python3
"""Stable addressing for OC ledgers and managed provider homes.

OC ledgers are Storage authorities. Hermes Home is exposed only for provider-native
files such as profiles and usage probes; it is never a business-data fallback.
"""
import os
import re
import sys

_PROJECT_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)

_STORAGE_STORES = {
    "resource-usage.jsonl": "ledger.usage",
    "usage-sweep-state.json": "ledger.usage",
    "learning-report-state.json": "ledger.usage",
    "gateway-usage-state.json": "ledger.usage",
    "hermes-usage-state.json": "ledger.usage",
    ".oc-candidates.json": "ledger.reflux",
    ".oc-suggestions.json": "team.operations",
    ".oc-team-drafts.json": "team.operations",
}


def _storage_ledger(name, ensure_dir=False):
    """Resolve a known OC ledger through the sole Storage authority."""
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC_STORAGE_ROOT is required for OC ledger addressing")
    storage.root(required=True)
    storage.require_activation(storage.OC_CORE_SCOPE)
    try:
        store_id = _STORAGE_STORES[name]
    except KeyError as exc:
        raise RuntimeError("OC ledger is not declared in Storage Catalog: %s" % name) from exc
    directory = storage.container_path(store_id)
    if ensure_dir:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.fspath(directory / name)


def resolve_hermes_home(team_dir=None):
    """Resolve the managed Hermes Provider Home through Storage only.

    ``team_dir`` is retained for source compatibility and deliberately ignored.
    """
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC_STORAGE_ROOT is required for Hermes Provider Home")
    storage.root(required=True)
    return os.fspath(storage.provider_home("hermes").path)


def oc_ledger(name, ensure_dir=False):
    """Resolve an OC ledger directly through Storage; Provider Home is not an input."""
    return _storage_ledger(name, ensure_dir=ensure_dir)


def project_suggestions(slug, ensure_dir=False):
    """Project learner suggestions have project scope, unlike team operations."""
    value = str(slug or "")
    if not _PROJECT_SLUG.fullmatch(value):
        raise ValueError("invalid project slug")
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC_STORAGE_ROOT is required for project suggestions")
    storage.root(required=True)
    storage.require_activation(storage.OC_CORE_SCOPE)
    target = storage.location("project.suggestions", project=value).path
    if ensure_dir:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.fspath(target)


def reflux_pending():
    """Resolve the learning queue without exposing its physical ledger layout."""
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC_STORAGE_ROOT is required for the reflux ledger")
    storage.root(required=True)
    storage.require_activation(storage.OC_CORE_SCOPE)
    return os.fspath(storage.container_path("ledger.reflux") / "pending.md")
