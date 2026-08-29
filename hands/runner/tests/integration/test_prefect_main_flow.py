#!/usr/bin/env python3
"""Gate-3: the production card_flow survives worker death at HITL."""
from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
import urllib.request

from prefect.client.orchestration import get_client
from prefect.deployments import run_deployment
from prefect.flow_runs import resume_flow_run
from prefect.settings import PREFECT_API_URL, temporary_settings


ROOT = Path(__file__).resolve().parents[3]
DEPLOYMENT = "oc-runner-card/oc-0119-gate3-main"


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class FakeHandler(BaseHTTPRequestHandler):
    starts = 0
    answers = 0
    fail_starts = False
    signals = []

    def log_message(self, *_args):
        pass

    def send(self, value, status=200):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self.send({"ok": True, "status": "healthy"})
        if self.path == "/v1/runs/gw-main":
            if self.answers >= 2:
                return self.send({"status": "completed", "events": [
                    {"type": "run.completed", "seq": 3,
                     "payload": {"result": "GATE3_MAIN_OK", "summary": "durable"}}]})
            request_id = "q1" if self.answers == 0 else "q2"
            return self.send({"status": "awaiting_clarify", "events": [
                {"type": "clarify.requested", "seq": self.answers + 1,
                     "payload": {"request_id": request_id,
                                 "question": "continue stage %s?" % (self.answers + 1)}}]})
        if self.path.startswith("/v1/runner/context?"):
            return self.send({"ok": True, "id": "1", "title": "Gate 3", "context": "prove recovery"})
        return self.send({"error": "not-found"}, 404)

    def do_POST(self):
        size = int(self.headers.get("content-length", 0))
        payload = json.loads(self.rfile.read(size) or b"{}")
        if self.path == "/v1/runs":
            self.__class__.starts += 1
            if self.__class__.fail_starts:
                return self.send({"error": "gateway-down"}, 503)
            return self.send({"run_id": "gw-main"})
        if self.path in {
            "/v1/runs/gw-main/clarifications/q1/respond",
            "/v1/runs/gw-main/clarifications/q2/respond",
        }:
            expected = "q1" if self.__class__.answers == 0 else "q2"
            if not self.path.endswith("/%s/respond" % expected):
                return self.send({"error": "stale-answer"}, 409)
            self.__class__.answers += 1
            return self.send({"ok": True})
        if self.path == "/v1/runner/claims":
            return self.send({"principal": "runner", "awaiting": [{
                    "id": "1", "board": "demo/unit", "title": "Gate 3",
                    "assignee": "hermes", "project": "demo", "run_id": "ignored"}]})
        if self.path == "/v1/runner/heartbeat":
            return self.send({"ok": True})
        if self.path in {"/v1/runner/block", "/v1/runner/complete"}:
            ref = "work-execution/block-card" if self.path.endswith("block") else "work-execution/complete-card"
            self.__class__.signals.append({"ref": ref, "args": payload})
            return self.send({"ok": True})
        return self.send({"error": "not-found"}, 404)


def stop(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill(); process.wait(timeout=5)


async def wait_deployment():
    for _ in range(120):
        try:
            async with get_client() as client:
                await client.read_deployment_by_name(DEPLOYMENT)
            return
        except Exception:
            await asyncio.sleep(.25)
    raise TimeoutError("deployment not registered")


async def wait_state(run_id, state):
    latest = None
    for _ in range(240):
        async with get_client() as client:
            latest = await client.read_flow_run(run_id)
        if latest.state and latest.state.type.value == state:
            return
        await asyncio.sleep(.5)
    raise TimeoutError(f"wanted {state}, got {latest.state if latest else None}")


async def wait_signal_count(count: int) -> None:
    for _ in range(240):
        if len(FakeHandler.signals) >= count:
            return
        await asyncio.sleep(.25)
    raise TimeoutError(f"wanted {count} OC signals, got {len(FakeHandler.signals)}")


async def check():
    FakeHandler.starts = 0; FakeHandler.answers = 0
    FakeHandler.fail_starts = False; FakeHandler.signals = []
    fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
    Thread(target=fake.serve_forever, daemon=True).start()
    fake_url = f"http://127.0.0.1:{fake.server_port}"
    with tempfile.TemporaryDirectory(prefix="oc-gate3-") as directory:
        root = Path(directory); api_port = port(); api = f"http://127.0.0.1:{api_port}/api"
        config = root / "runner.yaml"
        config.write_text("\n".join([
            "version: 3", "enabled: true", "runner_id: gate3-runner",
            "hand_ref: hand://gate3-runner", "driver: hermes-acp",
            "projects:", f"  demo: {root}", "workspace:", "  isolation: shared",
            "  allow_shared: true", "gateway:", f"  url: {fake_url}", "  toolsets: []",
            "drivers:", "  hermes-acp:", "    enabled: true", "    transport: acp",
            "    gateway:", f"      url: {fake_url}", "runlog:", f"  dir: {root / 'logs'}",
        ]) + "\n")
        env = dict(os.environ, PREFECT_HOME=str(root / "prefect"), PREFECT_API_URL=api,
                   PREFECT_SERVER_ANALYTICS_ENABLED="false", PREFECT_LOGGING_LEVEL="WARNING",
                   PYTHONPATH=str(ROOT), OC_RUNNER_CONFIG=str(config),
                   OC_APP_BASE_URL=fake_url, OC_HERMES_GATEWAY_URL=fake_url,
                   OC_CLIENT_HOME=str(root / "client"), OC_TOKEN="oc1.gate3-runner-test")
        prefect = str(Path(sys.executable).with_name("prefect"))
        log = (root / "process.log").open("w")
        server = subprocess.Popen([prefect, "server", "start", "--host", "127.0.0.1",
                                   "--port", str(api_port)], cwd=ROOT, env=env,
                                  stdout=log, stderr=subprocess.STDOUT)
        worker = None
        try:
            for _ in range(120):
                try:
                    urllib.request.urlopen(api + "/health", timeout=1); break
                except Exception: await asyncio.sleep(.25)
            worker = subprocess.Popen([sys.executable, "-m", "hands.runner.tests.integration.serve_prefect_main"],
                                      cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            with temporary_settings(updates={PREFECT_API_URL: api}):
                await wait_deployment()
                run = await run_deployment(DEPLOYMENT,
                    parameters={"config_path": str(config), "project": "demo"}, timeout=0)
                await wait_state(run.id, "PAUSED")
                stop(worker); worker = None
                await resume_flow_run(run.id, run_input={"request_id": "q1", "kind": "input",
                    "text": "yes", "by": "gate3"})
                worker = subprocess.Popen([sys.executable, "-m", "hands.runner.tests.integration.serve_prefect_main"],
                                          cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                await wait_signal_count(2)
                await wait_state(run.id, "PAUSED")
                await resume_flow_run(run.id, run_input={"request_id": "q2", "kind": "input",
                    "text": "yes again", "by": "gate3"})
                await wait_state(run.id, "COMPLETED")
                FakeHandler.fail_starts = True
                failed = await run_deployment(DEPLOYMENT,
                    parameters={"config_path": str(config), "project": "demo"}, timeout=0)
                await wait_state(failed.id, "COMPLETED")
            assert FakeHandler.starts >= 2
            assert [row["ref"] for row in FakeHandler.signals] == [
                "work-execution/block-card", "work-execution/block-card",
                "work-execution/complete-card",
                "work-execution/block-card"]
            assert FakeHandler.signals[-2]["args"]["result"] == "GATE3_MAIN_OK"
            assert FakeHandler.signals[-1]["args"]["reason"].startswith("runner.execute:")
            print("0119 Gate-3 Prefect main flow: HITL restart + failure convergence passed")
        except Exception:
            log.flush(); print((root / "process.log").read_text()[-8000:], file=sys.stderr); raise
        finally:
            stop(worker); stop(server); log.close(); fake.shutdown(); fake.server_close()


if __name__ == "__main__":
    asyncio.run(check())
