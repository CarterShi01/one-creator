"""Schedule crosses a private HTTP seam; OC App never imports Hermes cron."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
import threading
from urllib.parse import urlsplit

from hermes.compat.oc_app.modules.schedule.adapters.hermes import HermesScheduleProvider
from hermes.api.schedule_client import HermesScheduleError


class FixtureHandler(BaseHTTPRequestHandler):
    job = {"id": "daily-1", "name": "Daily", "prompt": "Summarize",
           "schedule": "0 9 * * *", "enabled": True}

    def log_message(self, *_args): pass

    def body(self):
        size = int(self.headers.get("Content-Length", "0") or 0)
        return json.loads(self.rfile.read(size) or b"{}")

    def send_value(self, status, value):
        raw = json.dumps(value).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def dispatch(self, method):
        if self.headers.get("Authorization") != "Bearer test-key":
            return 401, {"ok": False, "error": {"code": "schedule-provider-unauthorized", "message": "unauthorized"}}
        parts = [part for part in urlsplit(self.path).path.split("/") if part]
        body = self.body() if method in {"POST", "PATCH"} else {}
        if parts == ["v1", "schedules"] and method == "GET": result = [dict(self.job)]
        elif parts == ["v1", "schedules"] and method == "POST": self.job.update(prompt=body["prompt"], schedule=body["schedule"], name=body.get("name", "")); result = dict(self.job)
        elif parts == ["v1", "schedules", "status"]: result = {"running_here": {}}
        elif len(parts) == 3 and method == "GET": result = dict(self.job)
        elif len(parts) == 3 and method == "PATCH": self.job.update(body["updates"]); result = dict(self.job)
        elif len(parts) == 3 and method == "DELETE": result = {"ok": True, "job_id": parts[2]}
        elif parts[-1] == "runs" and method == "GET": result = {"job_id": parts[2], "runs": [], "total": 0, "offset": 2, "limit": 5}
        elif "outputs" in parts and method == "GET": result = {"job_id": parts[2], "filename": parts[-1], "content": "done"}
        elif parts[-1] == "pause": self.job["enabled"] = False; result = dict(self.job)
        elif parts[-1] == "resume": self.job["enabled"] = True; result = dict(self.job)
        elif parts[-1] == "run": result = {"ok": True, "job_id": parts[2], "status": "running"}
        else: return 404, {"ok": False, "error": {"code": "not-found", "message": "not found"}}
        return 200, {"ok": True, "result": result}

    def handle_method(self, method):
        status, value = self.dispatch(method); self.send_value(status, value)

    def do_GET(self): self.handle_method("GET")
    def do_POST(self): self.handle_method("POST")
    def do_PATCH(self): self.handle_method("PATCH")
    def do_DELETE(self): self.handle_method("DELETE")


def check() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    prior_url, prior_key = os.environ.get("OC_HERMES_SCHEDULE_URL"), os.environ.get("OC_HERMES_SCHEDULE_KEY")
    os.environ["OC_HERMES_SCHEDULE_URL"] = f"http://127.0.0.1:{server.server_port}"
    os.environ["OC_HERMES_SCHEDULE_KEY"] = "test-key"
    try:
        provider = HermesScheduleProvider()
        assert provider.list_jobs()[0]["id"] == "daily-1"
        assert provider.detail("daily-1")["prompt"] == "Summarize"
        assert provider.runs("daily-1", 2, 5)["offset"] == 2
        assert provider.run_output("daily-1", "run.md")["content"] == "done"
        assert provider.create("New", "@daily", "Changed", None, [], None, None)["name"] == "Changed"
        assert provider.update("daily-1", {"name": "Updated"})["name"] == "Updated"
        assert provider.pause("daily-1", None)["enabled"] is False
        assert provider.resume("daily-1")["enabled"] is True
        assert provider.delete("daily-1")["ok"] is True
        assert provider.run_now("daily-1")["status"] == "running"
        assert provider.status()["running_here"] == {}
        os.environ["OC_HERMES_SCHEDULE_KEY"] = "wrong-key"
        try: provider.list_jobs()
        except HermesScheduleError as error: assert error.code == "schedule-provider-unauthorized"
        else: raise AssertionError("Schedule Provider accepted a wrong bearer key")
        assert "cron" not in sys.modules
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)
        if prior_url is None: os.environ.pop("OC_HERMES_SCHEDULE_URL", None)
        else: os.environ["OC_HERMES_SCHEDULE_URL"] = prior_url
        if prior_key is None: os.environ.pop("OC_HERMES_SCHEDULE_KEY", None)
        else: os.environ["OC_HERMES_SCHEDULE_KEY"] = prior_key


if __name__ == "__main__":
    check(); print("oc_app Schedule transport: remote provider/auth/no-local-cron checks pass")
