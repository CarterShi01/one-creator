"""Composition roots for CLI, worker, and telemetry hosts.

Hosts depend on these factories instead of importing module internals. Imports
stay lazy so Contexture discovery remains I/O-free.
"""

from __future__ import annotations


def project_portfolio_main(argv=None) -> int:
    from . import declarations
    from ..modules.project.adapters import (
        declaration_validator, materialization_probe, portfolio_review, portfolio_sensors,
    )
    from ..modules.project.application import ProjectOperationsApplication
    declaration_validator.configure_declarations(declarations)
    materialization_probe.configure_declarations(declarations)
    portfolio_sensors.configure_snapshot_loader(_project_snapshot)
    return ProjectOperationsApplication(portfolio_review).review_portfolio(argv)


def _project_snapshot() -> dict:
    from ..read_models.cockpit import CockpitActor
    from .services import ApplicationServices
    services = ApplicationServices(principal="portfolio-sensor", founder=True)
    return services.cockpit_query_api.snapshot(
        CockpitActor(principal_id="portfolio-sensor", founder=True)
    )


def project_materialization_drift(*, as_json: bool = False) -> int:
    from . import declarations
    from ..modules.project.adapters import materialization_probe
    materialization_probe.configure_declarations(declarations)
    return materialization_probe.drift(as_json=as_json)


def project_suggestions_main(argv=None) -> int:
    import argparse
    import json
    import sys
    from storage import paths as storage_paths
    from ..modules.project.application.suggestions import write_suggestions

    parser = argparse.ArgumentParser(prog="project-suggestions")
    parser.add_argument("--project", required=True)
    arguments = parser.parse_args(argv)
    try:
        target = write_suggestions(
            arguments.project, json.load(sys.stdin),
            target_for_project=storage_paths.project_suggestions,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(target)
    return 0


def project_intent_dream_main(argv=None) -> int:
    from ..modules.project_intent.application import dream
    return dream.main(argv)


def idea_top3_workitem_draft(payload: str) -> tuple[str, dict]:
    from ..modules.workitem.application import build_idea_top3_draft
    return build_idea_top3_draft(payload)


def team_usage_main(argv=None) -> int:
    return _team_operations().run_usage(argv)


def team_usage_sweep_main(argv=None) -> int:
    return _team_operations().run_usage_sweep(argv)


def team_otel_main(argv=None) -> int:
    return _team_operations().run_otel_ingest(argv)


def team_learning_report_main(argv=None) -> int:
    return _team_operations().run_learning_report(argv)


def team_suggestions_main(argv=None) -> int:
    return _team_operations().publish_suggestions(argv)


def _team_operations():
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
    from ..read_models.cockpit import CockpitActor
    from .services import ApplicationServices
    services = ApplicationServices(principal="founder", founder=True)
    snapshot = services.cockpit_query_api.snapshot(CockpitActor("founder", founder=True))
    if not ((snapshot.get("sources") or {}).get("boards") or {}).get("ok"):
        return None
    counts = {}
    for board in snapshot.get("boards_detail") or []:
        for column in (board.get("columns") or {}).values():
            for card in column or []:
                assignee = card.get("assignee")
                if assignee:
                    counts[assignee] = counts.get(assignee, 0) + 1
    return counts


__all__ = [
    "idea_top3_workitem_draft", "project_intent_dream_main", "project_materialization_drift", "project_portfolio_main",
    "project_suggestions_main", "team_learning_report_main", "team_otel_main",
    "team_suggestions_main", "team_usage_main", "team_usage_sweep_main",
]
