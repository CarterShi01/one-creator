"""Composition root for the long-running OC App service Host."""

from __future__ import annotations

import os

from contexture.server import ContextureOptions, compile_application

from oc_app.hosts.service.application import ServiceHost, transport_security
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.http_api import build_http_api
from oc_app.machine_api import ActivityHttpApplication, RunnerHttpApplication
from oc_app.modules.team.adapters import learning_report
from oc_app.platform.http import BearerAuthenticator

from .application import app as oc_application


def _learning_report_operation(channels):
    drafts = channels.team_api.list_drafts(status="").get("drafts") or []
    skills = [row["name"] for row in
              channels.team_api.list_resources("skill").get("resources") or []]
    text = learning_report.build_report(drafts=drafts, declared_skills=skills)
    delivery = learning_report.deliver(text)
    receipt = learning_report.write_receipt(delivery)
    return {"ok": learning_report.delivery_ok(delivery), "delivery": delivery,
            "receipt": "storage://ledger.usage/" + os.path.basename(receipt)}


def build_service_host(options: ContextureOptions) -> ServiceHost:
    """Construct one object graph; do not open a listener or run a lifecycle."""
    if options.transport != "streamable-http":
        raise ValueError("the unified OC App Host requires streamable-http transport")
    compiled = compile_application(oc_application)
    mcp_surface = build_mcp_surface(compiled, options)
    authenticate = BearerAuthenticator(options.auth)
    channels = compiled.index.channels
    return ServiceHost(
        compiled=compiled,
        server=mcp_surface.server,
        mcp=mcp_surface.application,
        http=build_http_api(
            channels, authenticate, lambda: _learning_report_operation(channels)
        ),
        runner=RunnerHttpApplication(
            authenticate,
            channels.activity_api,
            channels.execution_api,
            channels.work_plan_api,
            channels.runtime_api,
        ),
        activity=ActivityHttpApplication(authenticate, channels.activity_api),
        authenticate=authenticate,
        security=transport_security(options, mcp_surface.transport),
    )


__all__ = ["build_service_host"]
