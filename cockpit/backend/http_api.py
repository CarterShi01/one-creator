"""Private HTTP adapter for the Cockpit read model."""
from __future__ import annotations

import json
import os
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .snapshot import build, card_detail


def _board_control(principal: str | None, body: dict) -> dict:
    """Invoke only Cockpit-safe WorkExecution controls through native Tools."""
    action = str(body.get("action") or "")
    refs = {"board.cancel": "work-execution/cancel-card", "board.unblock": "work-execution/unblock-card",
            "board.reassign": "work-execution/reassign-card", "board.respond": "work-execution/respond-work"}
    ref = refs.get(action)
    if not ref: return {"ok": False, "error": "unsupported_board_action"}
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.work_execution import WorkExecutionRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-board-control", roots=(WorkExecutionRole,), channels=channels).disclosure)
    args = {key: value for key, value in body.items() if key != "action"}
    args["card_id"] = args.pop("task_id", None)
    return asyncio.run(api.invoke(ref, args))


def _create_workitem(principal: str | None, body: dict) -> dict:
    """Explicit Panel submission is the human confirmation for this command."""
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.workitem import WorkItemRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-workitem-create", roots=(WorkItemRole,), channels=channels).disclosure)
    allowed = {"request_id", "title", "objective", "project_ref", "goal_refs", "success_criteria",
               "constraints", "labels", "execution_policy"}
    return asyncio.run(api.invoke("workitem/create-workitem", {key: value for key, value in body.items() if key in allowed}))


def _create_project(principal: str | None, body: dict) -> dict:
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.project import ProjectRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-project-create", roots=(ProjectRole,), channels=channels).disclosure)
    allowed = {"slug", "description", "title", "category", "area", "division", "goals"}
    return asyncio.run(api.invoke("project/upsert-project", {key: value for key, value in body.items() if key in allowed}))


def _upsert_attention(principal: str | None, body: dict) -> dict:
    """Persist the two human-submitted attention declarations natively.

    A Panel POST is the confirmation boundary.  We intentionally expose only
    the two intent shapes that already have a native controller; generic
    intents remain on their existing path until each of their authorities is
    migrated independently.
    """
    target = str(body.get("target") or "")
    refs = {"goal": "goal/upsert-goal", "area": "goal/upsert-area"}
    allowed_by_target = {
        "goal": {"slug", "why", "area", "title", "horizon", "success", "expected_revision"},
        "area": {"slug", "why", "title", "standard", "objects", "expected_revision"},
    }
    ref = refs.get(target)
    if not ref:
        return {"ok": False, "error": "unsupported_attention_target"}
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.goal import GoalRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-attention-upsert", roots=(GoalRole,), channels=channels).disclosure)
    allowed = allowed_by_target[target]
    return asyncio.run(api.invoke(ref, {key: value for key, value in body.items() if key in allowed}))


def _append_receipt(principal: str | None, body: dict) -> dict:
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.audit import AuditRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-audit-append", roots=(AuditRole,), channels=channels).disclosure)
    allowed = {"receipt_id", "type", "timestamp", "actor", "target_refs", "outcome", "evidence_refs", "memory_ref"}
    return asyncio.run(api.invoke("audit/append", {key: value for key, value in body.items() if key in allowed}))


def _capture_notebook(principal: str | None, body: dict) -> dict:
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.notebook import NotebookRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-notebook-capture", roots=(NotebookRole,), channels=channels).disclosure)
    allowed = {"body", "note_kind", "title", "source_ref", "author", "inbox_scope", "origin", "context_view", "context_selection"}
    return asyncio.run(api.invoke("notebook/capture", {key: value for key, value in body.items() if key in allowed}))


def _team_draft(principal: str | None, body: dict, *, decision: bool = False) -> dict:
    from contexture.core.model.system_api import SystemAPI
    from contexture.server.application import compile_parts
    from oc_app.channels import OneCreatorChannels
    from oc_app.domains.team import TeamRole
    channels = OneCreatorChannels(principal=principal, founder=(principal == "founder"))
    api = SystemAPI(compile_parts(name="cockpit-team-draft", roots=(TeamRole,), channels=channels).disclosure)
    allowed = {"draft_id", "decision", "note"} if decision else {"kind", "title", "reason", "name", "target_scope", "body", "effect", "project"}
    return asyncio.run(api.invoke("team/decide-draft" if decision else "team/create-draft", {key: value for key, value in body.items() if key in allowed}))


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-cockpit-backend/1"
    def log_message(self, *_args): return
    def _send(self, status: int, body: object):
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        token = os.environ.get("OC_COCKPIT_BACKEND_TOKEN", "")
        if not token or self.headers.get("Authorization") != "Bearer " + token:
            return self._send(401, {"error": "unauthorized"})
        parsed = urlparse(self.path)
        if parsed.path == "/health": return self._send(200, {"ok": True})
        if parsed.path == "/v1/snapshot":
            return self._send(200, build(principal=self.headers.get("X-OC-Principal") or None))
        if parsed.path.startswith("/v1/board/card/"):
            card_id = parsed.path.rsplit("/", 1)[-1]
            board = (parse_qs(parsed.query).get("board") or [""])[0]
            if not card_id or not board: return self._send(400, {"error": "card_and_board_required"})
            value = card_detail(principal=self.headers.get("X-OC-Principal") or None, board=board, card_id=card_id)
            return self._send(200, value) if value is not None else self._send(404, {"error": "not_found"})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        token = os.environ.get("OC_COCKPIT_BACKEND_TOKEN", "")
        if not token or self.headers.get("Authorization") != "Bearer " + token:
            return self._send(401, {"error": "unauthorized"})
        path = self.path.split("?", 1)[0]
        try:
            length = int(self.headers.get("Content-Length", "0")); body = json.loads(self.rfile.read(length).decode())
            if length > 16 * 1024 or not isinstance(body, dict): raise ValueError
        except Exception: return self._send(400, {"error": "invalid_body"})
        principal = self.headers.get("X-OC-Principal") or None
        try:
            if path == "/v1/board/action": return self._send(200, _board_control(principal, body))
            if path == "/v1/workitems": return self._send(201, _create_workitem(principal, body))
            if path == "/v1/projects": return self._send(201, _create_project(principal, body))
            if path == "/v1/attention": return self._send(201, _upsert_attention(principal, body))
            if path == "/v1/receipts": return self._send(201, _append_receipt(principal, body))
            if path == "/v1/notebook/captures": return self._send(201, _capture_notebook(principal, body))
            if path == "/v1/team/drafts": return self._send(201, _team_draft(principal, body))
            if path == "/v1/team/draft-decision": return self._send(200, _team_draft(principal, body, decision=True))
            return self._send(404, {"error": "not_found"})
        except (KeyError, PermissionError): return self._send(404, {"error": "not_found"})
        except Exception as error: return self._send(422, {"ok": False, "error": type(error).__name__})


def main():
    if not os.environ.get("OC_COCKPIT_BACKEND_TOKEN"):
        raise RuntimeError("OC_COCKPIT_BACKEND_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_COCKPIT_BACKEND_HOST", "0.0.0.0"),
                         int(os.environ.get("OC_COCKPIT_BACKEND_PORT", "8942"))), Handler).serve_forever()


if __name__ == "__main__": main()
