#!/usr/bin/env python3
"""Founder-only HTTP checks for the Founder Communication read surface."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from contexture import Principal

from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.modules.founder_communication.adapters import (
    BoundFounderSignalSink, ObjectDbFounderSignalRepository,
)
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication
from oc_app.platform.invocation import caller_from_current_principal


class TokenAuth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return {
            "founder": Principal(subject="founder", scopes={"oc:founder"}),
            "member": Principal(subject="member"),
        }.get(token)


async def _request(app, method: str, path: str, token: str, query: str = ""):
    sent: list[dict] = []
    handled = await app.try_handle(
        {
            "type": "http", "method": method, "path": path,
            "headers": [(b"authorization", f"Bearer {token}".encode())],
            "query_string": query.encode(),
        },
        lambda: asyncio.sleep(0, result={"type": "http.request", "body": b"{}"}),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    if not handled:
        return False, 0, {}
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    body = json.loads(next(item["body"] for item in sent if item["type"] == "http.response.body"))
    return True, status, body


def main() -> None:
    with TemporaryDirectory() as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "object.db").initialize()
        clock = lambda: "2026-09-06T02:00:00Z"
        application = FounderCommunicationApplication(
            ObjectDbFounderSignalRepository(Path(directory) / "object.db"),
            actor=lambda: FounderCommunicationActor(
                principal_id=(caller := caller_from_current_principal()).principal_id,
                founder=caller.founder,
                permissions=caller.permissions,
            ),
            clock=clock,
        )
        signal = BoundFounderSignalSink(application, "idea_factory.daily").publish(
            source_event_id="top3:2026-09-06",
            signal_type="idea_factory.daily_top3",
            summary="Idea Factory 今日 Top3 已生成",
            evidence_ref={"label": "Idea Factory", "href": "https://idea.example/top3"},
            occurred_at=clock(),
        )["signal"]
        http = ModuleRouteHttpApplication(
            TokenAuth(), SimpleNamespace(founder_communication_api=application), HUMAN_ROUTES,
        )
        handled, status, body = asyncio.run(_request(
            http, "GET", "/v1/founder-signals", "founder", "state=open&limit=20",
        ))
        assert handled and status == 200 and body["signals"][0]["signal_id"] == signal["signal_id"]
        handled, status, body = asyncio.run(_request(
            http, "GET", "/v1/founder-signal", "founder", "signal_id=" + signal["signal_id"],
        ))
        assert handled and status == 200 and body["signal"]["summary"].startswith("Idea Factory")
        _, status, body = asyncio.run(_request(
            http, "GET", "/v1/founder-signals", "member",
        ))
        assert status == 403 and body["error"] == "forbidden"
        handled, _, _ = asyncio.run(_request(
            http, "POST", "/v1/founder-signals", "founder",
        ))
        assert handled is False
    print("founder communication HTTP checks: PASS")


if __name__ == "__main__":
    main()
