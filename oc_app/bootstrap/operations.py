"""Composition factories for CLI and worker Hosts.

This module wires implementations only. Argument parsing, stdin/stdout, exit
codes, and process lifecycle remain in ``oc_app.hosts``.
"""

from __future__ import annotations

from collections.abc import Callable


def build_project_portfolio():
    from . import declarations
    from .services import ApplicationServices
    from ..modules.project.adapters import (
        declaration_validator, portfolio_review, portfolio_sensors,
    )
    from ..modules.project.application import ProjectOperationsApplication, ProjectPortfolioFacts

    declaration_validator.configure_declarations(declarations)
    services = ApplicationServices(principal="portfolio-sensor", founder=True)
    facts = ProjectPortfolioFacts(
        services.project_api,
        services.work_api,
    )
    portfolio_sensors.configure_runtime_facts_loader(facts.load)
    return ProjectOperationsApplication(portfolio_review)


def build_project_suggestions_writer() -> Callable[[str, object], object]:
    from storage import paths as storage_paths
    from ..modules.project.application.suggestions import write_suggestions

    return lambda project, document: write_suggestions(
        project, document, target_for_project=storage_paths.project_suggestions
    )


def build_project_intent_dream_command() -> Callable[..., int]:
    from ..modules.project_intent.application import dream

    return dream.main


def build_team_operations():
    from ..modules.team.adapters import (
        learning_report, otel_usage, suggestion_projection, usage, usage_sweep,
    )
    from ..modules.team.application import TeamOperationsApplication

    usage.configure_role_counts(_team_role_counts)
    return TeamOperationsApplication(
        usage=usage,
        usage_sweep=usage_sweep,
        otel_ingest=otel_usage,
        learning_report=learning_report,
        suggestions=suggestion_projection,
    )


def _team_role_counts():
    from storage import configured as storage_configured

    if not storage_configured():
        return None
    from .services import ApplicationServices

    services = ApplicationServices(principal="founder", founder=True)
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
