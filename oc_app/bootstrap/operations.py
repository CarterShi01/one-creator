"""Composition factories for CLI and worker Hosts.

This module wires implementations only. Argument parsing, stdin/stdout, exit
codes, and process lifecycle remain in ``oc_app.hosts``.
"""

from __future__ import annotations

from collections.abc import Callable


def build_project_portfolio(*, storage_catalog=None, sql_runtime=None, storage_root=None):
    from . import declarations
    from .services import ApplicationServices
    from ..modules.project.adapters import (
        declaration_validator, portfolio_review, portfolio_sensors,
    )
    from ..modules.project.application import ProjectOperationsApplication, ProjectPortfolioFacts

    declaration_validator.configure_declarations(declarations)
    services = ApplicationServices(principal="portfolio-sensor", founder=True,
                                   storage_catalog=storage_catalog, sql_runtime=sql_runtime,
                                   storage_root=storage_root)
    facts = ProjectPortfolioFacts(
        services.project_api,
        services.work_api,
    )
    portfolio_sensors.configure_runtime_facts_loader(facts.load)
    return ProjectOperationsApplication(portfolio_review)


def build_project_suggestions_writer(*, storage_catalog=None, sql_runtime=None, storage_root=None) -> Callable[[str, object], object]:
    from .storage import configure_storage
    from ..modules.team.adapters.sql_state import SqlSuggestions
    from ..modules.project.application.suggestions import write_suggestions
    _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime, storage_root=storage_root,
        path=sql_runtime.relational.path if sql_runtime is not None else None)
    repository = SqlSuggestions(factory=runtime.relational)
    return lambda project, document: write_suggestions(
        project, document, repository=repository
    )


def build_project_intent_dream_command() -> Callable[..., int]:
    from ..modules.project_intent.application import dream

    return dream.main


def build_team_operations(*, storage_catalog=None, sql_runtime=None, storage_root=None):
    from ..modules.team.adapters import (
        otel_usage, suggestion_projection, usage, usage_sweep, hermes_usage,
    )
    from ..modules.team.application import TeamOperationsApplication

    from .storage import configure_storage
    catalog, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime,
                                         storage_root=storage_root,
                                         path=sql_runtime.relational.path if sql_runtime is not None else None)
    from functools import partial
    from types import SimpleNamespace
    import os
    from ..modules.team.adapters.sql_usage import UsageStore
    from ..modules.team.adapters.sql_state import SqlSuggestions
    store = UsageStore(factory=runtime.relational,
        role_counts=lambda: _team_role_counts(storage_catalog=catalog, sql_runtime=runtime))
    # Configuration is captured once by this host, never re-read by adapters.
    gateway_url = os.environ.get('OC_AGENTGATEWAY_METRICS')
    import hashlib
    def source(kind, identity, endpoint=''):
        if not identity or identity.strip() in ('default', kind + ':default'):
            return None
        return kind + ':' + hashlib.sha256((identity + '\0' + endpoint).encode()).hexdigest()
    gateway_source = source('gateway', os.environ.get('OC_USAGE_GATEWAY_SOURCE') or gateway_url,
                            gateway_url or '')
    hermes_url = os.environ.get('OC_HERMES_PROVIDER_URL')
    hermes_source = source('hermes', os.environ.get('OC_USAGE_HERMES_SOURCE') or hermes_url,
                           hermes_url or '')
    hermes_loader = (hermes_usage.provider_loader(hermes_url, os.environ.get('OC_HERMES_PROVIDER_KEY', ''))
                     if hermes_url and hermes_source else None)
    otel_source = source('otel', os.environ.get('OC_USAGE_OTEL_SOURCE'))
    return TeamOperationsApplication(
        usage=store,
        usage_sweep=usage_sweep.UsageSweep(store, gateway_url=gateway_url,
            gateway_source=gateway_source, hermes_source=hermes_source, hermes_loader=hermes_loader),
        otel_ingest=SimpleNamespace(main=partial(otel_usage.main, store=store, source=otel_source)),
        suggestions=SimpleNamespace(main=partial(suggestion_projection.main,
            store=SqlSuggestions(factory=runtime.relational))),
    )


def _team_role_counts(*, storage_catalog=None, sql_runtime=None):
    from storage import configured as storage_configured

    if storage_catalog is None and not storage_configured():
        return None
    from .services import ApplicationServices

    services = ApplicationServices(principal="founder", founder=True,
                                   storage_catalog=storage_catalog, sql_runtime=sql_runtime,
                                   goal_db_path=sql_runtime.relational.path if sql_runtime is not None else None)
    counts: dict[str, int] = {}
    for project in services.project_api.list_projects().get("projects") or ():
        slug = str(project.get("slug") or "")
        if not slug:
            continue
        for task in services.work_api.list_tasks(slug).get("tasks") or ():
            assignee = str(task.get("assignee") or "").strip()
            if assignee:
                counts[assignee] = counts.get(assignee, 0) + 1
    return counts


__all__ = [
    "build_project_intent_dream_command",
    "build_project_portfolio",
    "build_project_suggestions_writer",
    "build_team_operations",
]
