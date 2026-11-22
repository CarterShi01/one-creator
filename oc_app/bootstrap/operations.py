"""Composition factories for CLI and worker Hosts.

This module wires implementations only. Argument parsing, stdin/stdout, exit
codes, and process lifecycle remain in ``oc_app.hosts``.
"""

from __future__ import annotations


def build_project_portfolio(*, storage_catalog=None, sql_runtime=None, storage_root=None):
    from .services import ApplicationServices
    from ..modules.project.application import ProjectPortfolioApplication

    services = ApplicationServices(principal="portfolio-sensor", founder=True,
                                   storage_catalog=storage_catalog, sql_runtime=sql_runtime,
                                   storage_root=storage_root)
    return ProjectPortfolioApplication(
        services.project_api,
        services.work_api,
    )


__all__ = [
    "build_project_portfolio",
]
