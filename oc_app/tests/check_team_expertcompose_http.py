"""OC's composition root consumes a scoped ExpertNet over HTTP and fails closed."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.team.adapters import ExpertComposeUnavailableError


RELEASE_ID = "rel_" + "a" * 24


def _blueprint() -> dict:
    return {
        "schema_version": 1,
        "blueprint_id": "bp_" + "b" * 24,
        "project_id": "one-creator-team",
        "name": "one-creator-team",
        "title": "One Creator Team",
        "objective": "Supply a released team.",
        "version": 1,
        "status": "approved",
        "roots": [{
            "name": "team", "description": "Team", "instructions": "Coordinate work.",
            "skills": [], "annotations": {}, "children": [{
                "name": "engineering", "description": "Engineering",
                "instructions": "Coordinate engineering.", "skills": [],
                "annotations": {}, "children": [{
                    "name": "remote-reviewer", "description": "Reviews changes.",
                    "instructions": "Review evidence before accepting changes.",
                    "children": [],
                    "skills": [{
                        "name": "remote-review", "description": "Review evidence.",
                        "instructions": "Review and cite the relevant evidence.",
                        "evidence_refs": ["ev_test"],
                    }],
                    "tool_requirements": [], "evidence_refs": ["ev_test"],
                    "annotations": {
                        "oc.profile_name": "remote-reviewer",
                        "oc.hand": "claude-code", "oc.project": "one-creator",
                        "oc.division": "engineering/review", "oc.model": "tc-code",
                        "oc.fallback_hands": [], "oc.connectors": [],
                        "oc.mcp_bindings": [], "oc.plugins": [],
                        "oc.is_orchestrator": False,
                        "oc.compatible_harnesses": ["claude-code"],
                    },
                }], "tool_requirements": [], "evidence_refs": ["ev_test"],
            }], "tool_requirements": [], "evidence_refs": ["ev_test"],
        }],
        "source_ids": ["src_test"], "claims": [], "procedures": [],
        "tasks": [{"task_id": "task_test", "name": "review", "prompt": "Review."}],
        "tool_requirements": [], "tool_bindings": [],
        "created_at": "2026-10-28T00:00:00Z", "created_by": "test",
        "provider": "source-pack-v1",
    }


def _digest(value: dict) -> str:
    semantic = deepcopy(value)
    semantic.pop("status", None)
    semantic.pop("created_at", None)
    raw = json.dumps(semantic, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _server() -> tuple[ThreadingHTTPServer, Thread]:
    blueprint = _blueprint()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            target = urlsplit(self.path)
            query = parse_qs(target.query)
            assert target.path == f"/v1/releases/{RELEASE_ID}/catalog"
            assert query == {"scope_ref": ["project://one-creator"]}
            if self.headers.get("Authorization") != "Bearer integration-token":
                self.send_response(401); self.end_headers(); return
            value = {
                "release": {
                    "release_id": RELEASE_ID, "status": "published",
                    "blueprint_id": blueprint["blueprint_id"],
                    "blueprint_sha256": _digest(blueprint),
                },
                "catalog_sha256": _digest(blueprint),
                "blueprint": blueprint,
            }
            raw = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers(); self.wfile.write(raw)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def main() -> int:
    server, thread = _server()
    environment = {
        "OC_EXPERTCOMPOSE_URL": f"http://127.0.0.1:{server.server_port}",
        "OC_EXPERTCOMPOSE_RELEASE_ID": RELEASE_ID,
        "OC_EXPERTCOMPOSE_SCOPE_REF": "project://one-creator",
        "OC_EXPERTCOMPOSE_TOKEN": "integration-token",
        "OC_EXPERTCOMPOSE_RETRIES": "0",
        "OC_EXPERTCOMPOSE_TIMEOUT_SECONDS": "1",
        "OC_AUTHORIZATION_ENFORCED": "0",
    }
    try:
        with tempfile.TemporaryDirectory(prefix="oc-expertcompose-http-") as directory:
            with patch.dict(os.environ, environment, clear=False):
                services = ApplicationServices(
                    storage_root=Path(directory), principal="owner", founder=True,
                )
                services.storage_runtime.initialize()
                assert services.team_api.list_roster()["roles"][0]["name"] == "remote-reviewer"
                assert services.team_api.resolve_assignment(
                    "one-creator", "remote-reviewer",
                )["profile"]["hand"] == "claude-code"
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)

    with tempfile.TemporaryDirectory(prefix="oc-expertcompose-down-") as directory:
        with patch.dict(os.environ, environment, clear=False):
            unavailable = ApplicationServices(
                storage_root=Path(directory), principal="owner", founder=True,
            )
            unavailable.storage_runtime.initialize()
            try:
                unavailable.team_api.list_roster()
            except ExpertComposeUnavailableError:
                pass
            else:
                raise AssertionError("OC silently fell back when ExpertCompose was unavailable")
    print("OC Team HTTP: scoped remote catalog, assignment, and fail-closed behavior pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
