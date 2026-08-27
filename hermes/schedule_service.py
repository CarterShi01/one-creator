#!/usr/bin/env python3
"""Internal HTTP host for Hermes' native cron store and scheduler.

This process runs in the Hermes image with Provider Home mounted.  It exposes
only the physical schedule contract required by OC App; it owns no OC business
semantics, principal authorization, WorkItem state, or application storage.
"""

from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from oc_app.modules.agent_run.adapters import scheduled
from oc_app.modules.agent_run.domain import AgentRunError
from oc_app.modules.schedule.adapters import jobs
from oc_app.modules.schedule.domain import CronError
from oc_app.platform.connectors import hermes_cron


class NativeScheduleBackend:
    """Anti-corruption surface over Hermes' public cron modules."""

    def __init__(self) -> None:
        jobs.register_cron_jobs(hermes_cron.cron_jobs)

    @staticmethod
    def ready() -> dict:
        module = hermes_cron.cron_jobs()
        return {"provider": "hermes", "cron_store": bool(module)}

    @staticmethod
    def list_jobs() -> list[dict]:
        return [
            jobs.shape_detail(row)
            for raw in (jobs._jobs().list_jobs(include_disabled=True) or [])
            if (row := jobs._as_dict(raw)) is not None
        ]

    detail = staticmethod(jobs.detail)
    runs = staticmethod(jobs.runs)
    run_output = staticmethod(jobs.run_output)
    create = staticmethod(jobs.create)
    update = staticmethod(jobs.update)
    delete = staticmethod(jobs.delete)
    pause = staticmethod(jobs.pause)
    resume = staticmethod(jobs.resume)
    run_now = staticmethod(scheduled.dispatch)
    status = staticmethod(scheduled.status)


class RouteNotFound(LookupError):
    pass


class ScheduleServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, backend, key: str = "") -> None:
        super().__init__(address, ScheduleHandler)
        self.backend = backend
        self.schedule_key = str(key or "")


class ScheduleHandler(BaseHTTPRequestHandler):
    server: ScheduleServer
    protocol_version = "HTTP/1.1"
    max_body_bytes = 1024 * 1024

    def log_message(self, fmt, *args) -> None:
        print("[hermes-schedule] " + (fmt % args), flush=True)

    def _send(self, status: int, body: dict) -> None:
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _authorised(self) -> bool:
        expected = self.server.schedule_key
        if not expected:
            return True
        supplied = self.headers.get("Authorization", "")
        return hmac.compare_digest(supplied, "Bearer " + expected)

    def _body(self) -> dict:
        try:
            size = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError as error:
            raise ValueError("invalid Content-Length") from error
        if size < 0 or size > self.max_body_bytes:
            raise ValueError("request body is too large")
        if size == 0:
            return {}
        value = json.loads(self.rfile.read(size).decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("request body must be a JSON object")
        return value

    def _parts(self) -> tuple[list[str], dict[str, list[str]]]:
        parsed = urlsplit(self.path)
        return [unquote(part) for part in parsed.path.split("/") if part], parse_qs(parsed.query)

    @staticmethod
    def _error_status(error: Exception) -> int:
        code = str(getattr(error, "code", ""))
        if code.endswith("not-found"):
            return 404
        if code.endswith("already-running"):
            return 409
        if code.endswith("invalid"):
            return 400
        return 503

    def _dispatch(self, method: str):
        parts, query = self._parts()
        backend = self.server.backend
        if parts == ["health"] and method == "GET":
            return backend.ready()
        if parts[:2] != ["v1", "schedules"]:
            raise RouteNotFound
        tail = parts[2:]
        body = self._body() if method in {"POST", "PATCH"} else {}

        if method == "GET" and not tail:
            return backend.list_jobs()
        if method == "POST" and not tail:
            return backend.create(
                body.get("prompt"), body.get("schedule"), body.get("name"),
                body.get("deliver"), body.get("skills"), body.get("model"),
                body.get("provider"),
            )
        if method == "GET" and tail == ["status"]:
            return backend.status((query.get("job_id") or [None])[0])
        if not tail:
            raise RouteNotFound

        job_id = tail[0]
        if method == "GET" and len(tail) == 1:
            return backend.detail(job_id)
        if method == "PATCH" and len(tail) == 1:
            return backend.update(job_id, body.get("updates") or {})
        if method == "DELETE" and len(tail) == 1:
            return backend.delete(job_id)
        if method == "GET" and tail[1:] == ["runs"]:
            return backend.runs(
                job_id,
                (query.get("offset") or [0])[0],
                (query.get("limit") or [50])[0],
            )
        if method == "GET" and len(tail) == 3 and tail[1] == "outputs":
            return backend.run_output(job_id, tail[2])
        if method == "POST" and tail[1:] == ["pause"]:
            return backend.pause(job_id, body.get("reason"))
        if method == "POST" and tail[1:] == ["resume"]:
            return backend.resume(job_id)
        if method == "POST" and tail[1:] == ["run"]:
            return backend.run_now(job_id)
        raise RouteNotFound

    def _handle(self, method: str) -> None:
        if self.path != "/health" and not self._authorised():
            self._send(401, {"ok": False, "error": {
                "code": "schedule-provider-unauthorized", "message": "unauthorized",
            }})
            return
        try:
            result = self._dispatch(method)
        except RouteNotFound:
            self._send(404, {"ok": False, "error": {
                "code": "schedule-provider-route-not-found", "message": "route not found",
            }})
        except (CronError, AgentRunError) as error:
            self._send(self._error_status(error), {"ok": False, "error": {
                "code": getattr(error, "code", "schedule-provider-error"),
                "message": str(error),
            }})
        except (ValueError, json.JSONDecodeError) as error:
            self._send(400, {"ok": False, "error": {
                "code": "cron-invalid", "message": str(error),
            }})
        except Exception as error:
            self._send(503, {"ok": False, "error": {
                "code": "schedule-provider-unavailable",
                "message": f"provider failed: {type(error).__name__}",
            }})
        else:
            self._send(200, {"ok": True, "result": result})

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PATCH(self) -> None:
        self._handle("PATCH")

    def do_DELETE(self) -> None:
        self._handle("DELETE")


def create_server(address=("127.0.0.1", 8650), *, backend=None, key: str = "") -> ScheduleServer:
    return ScheduleServer(address, backend or NativeScheduleBackend(), key=key)


def main() -> int:
    host = os.environ.get("OC_HERMES_SCHEDULE_HOST", "0.0.0.0")
    port = int(os.environ.get("OC_HERMES_SCHEDULE_PORT", "8650"))
    key = os.environ.get("OC_HERMES_SCHEDULE_KEY", "")
    server = create_server((host, port), key=key)
    print(f"[hermes-schedule] listening on {host}:{port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
