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
        declaration_validator, materialization_probe, portfolio_review, portfolio_sensors,
    )
    from ..modules.project.application import ProjectOperationsApplication, ProjectPortfolioFacts

    declaration_validator.configure_declarations(declarations)
    materialization_probe.configure_declarations(declarations)
    services = ApplicationServices(principal="portfolio-sensor", founder=True)
    facts = ProjectPortfolioFacts(
        services.project_api,
        services.workitem_api,
        services.work_plan_api,
        services.execution_api,
    )
    portfolio_sensors.configure_snapshot_loader(facts.snapshot)
    return ProjectOperationsApplication(portfolio_review)


def build_project_materialization_probe():
    from . import declarations
    from ..modules.project.adapters import materialization_probe

    materialization_probe.configure_declarations(declarations)
    return materialization_probe


def build_project_suggestions_writer() -> Callable[[str, object], object]:
    from storage import paths as storage_paths
    from ..modules.project.application.suggestions import write_suggestions

    return lambda project, document: write_suggestions(
        project, document, target_for_project=storage_paths.project_suggestions
    )


def build_project_intent_dream_command() -> Callable[..., int]:
    from ..modules.project_intent.application import dream

    return dream.main


def build_idea_top3_draft() -> Callable[[str], tuple[str, dict]]:
    from ..modules.workitem.application import build_idea_top3_draft

    return build_idea_top3_draft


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
    return services.work_plan_api.assignee_counts()


__all__ = [
    "build_idea_top3_draft",
    "build_project_intent_dream_command",
    "build_project_materialization_probe",
    "build_project_portfolio",
    "build_project_suggestions_writer",
    "build_team_operations",
]
