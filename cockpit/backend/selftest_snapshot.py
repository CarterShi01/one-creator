"""Cockpit snapshot is a native projection and fails soft per source."""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from .snapshot import build
from . import http_api


async def _request(method: str, path: str, *, body: dict | None = None,
                   headers: dict[str, str] | None = None) -> tuple[int, dict]:
    sent = []
    incoming = [{"type": "http.request", "body": json.dumps(body or {}).encode(),
                 "more_body": False}]

    async def receive():
        return incoming.pop(0)

    async def send(message):
        sent.append(message)

    values = {"content-type": "application/json", **(headers or {})}
    await http_api.application(
        {"type": "http", "method": method, "path": path,
         "query_string": b"", "headers": [(key.encode(), value.encode())
                                              for key, value in values.items()]},
        receive, send,
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


async def _check_rest_surface() -> None:
    token = "selftest-cockpit-token"
    previous = os.environ.get("OC_COCKPIT_BACKEND_TOKEN")
    os.environ["OC_COCKPIT_BACKEND_TOKEN"] = token
    try:
        auth = {
            "authorization": f"Bearer {token}",
            "x-oc-principal": "founder",
            "x-oc-principal-kind": "founder",
        }
        status, problem = await _request("POST", "/v1/projects", body={}, headers=auth)
        assert status == 422 and problem["type"].endswith("invalid-arguments")
        status, _ = await _request(
            "POST", "/v1/projects", body={},
            headers={"authorization": f"Bearer {token}", "x-oc-principal": "founder"},
        )
        assert status == 401
        status, _ = await _request("POST", "/v1/not-published", body={}, headers=auth)
        assert status == 404
    finally:
        if previous is None:
            os.environ.pop("OC_COCKPIT_BACKEND_TOKEN", None)
        else:
            os.environ["OC_COCKPIT_BACKEND_TOKEN"] = previous


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-cockpit-backend-") as directory:
        root = Path(directory)
        # The empty root is intentional: unavailable data must be marked in
        # sources, never fabricated as an empty authoritative collection.
        document = build(principal="founder", storage_root=root)
    assert document["generator"] == "cockpit/backend"
    assert {"projects", "workitems", "team", "goals", "boards"} <= set(document["sources"])
    assert all("ok" in value and "fetched_at" in value for value in document["sources"].values())
    assert {"applied_intents", "decision_queue", "work_pipeline", "cost"} <= set(document)
    if document["sources"]["team"]["ok"]:
        assert "portal" in document["team"]
        assert {"roles", "resources", "drafts", "health"} <= set(document["team"]["portal"])
    assert "importlib" not in Path(__file__).with_name("snapshot.py").read_text(encoding="utf-8")
    routes = {(route.method, route.path): route.invokes for route in http_api.ROUTES}
    assert routes[("POST", "/v1/goals")] == "goal/upsert-goal"
    assert routes[("POST", "/v1/areas")] == "goal/upsert-area"
    assert routes[("POST", "/v1/receipts")] == "audit/append"
    assert routes[("GET", "/v1/memory/read")] == "memory/read"
    assert routes[("POST", "/v1/board/complete")] == "work-execution/control-complete-card"
    assert routes[("POST", "/v1/board/block")] == "work-execution/control-block-card"
    assert routes[("GET", "/v1/conversations")] == "conversation/list-conversations"
    assert routes[("POST", "/v1/conversation/turn")] == "conversation/append-conversation-turn"
    assert routes[("POST", "/v1/schedule/create")] == "schedule/create-schedule"
    assert routes[("GET", "/v1/desk/read")] == "desk/read"
    assert routes[("GET", "/v1/notebook/read")] == "notebook/read"
    assert routes[("GET", "/v1/project-intent/read")] == "project-intent/get-intent-node"
    assert routes[("POST", "/v1/activity/dismiss")] == "activity/activity-dismiss"
    assert routes[("POST", "/v1/team/drafts")] == "team/ops/create-draft"
    assert routes[("GET", "/v1/team/drafts")] == "team/ops/list-drafts"
    assert routes[("GET", "/v1/team/draft")] == "team/ops/get-draft"
    assert routes[("POST", "/v1/team/draft-decision")] == "team/ops/decide-draft"
    assert len(routes) == 44
    asyncio.run(_check_rest_surface())
    print("cockpit backend: native fail-soft snapshot projection passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
