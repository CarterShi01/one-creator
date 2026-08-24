#!/usr/bin/env python3
"""Gate-2: suspend, kill worker, resume, and complete without replay."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from prefect.client.orchestration import get_client
from prefect.deployments import run_deployment
from prefect.flow_runs import resume_flow_run
from prefect.settings import PREFECT_API_URL, temporary_settings


ROOT = Path(__file__).resolve().parents[3]
DEPLOYMENT = "oc-0119-durable-probe/oc-0119-poc"


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _wait_health(url: str, process: subprocess.Popen, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Prefect server exited before healthcheck")
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise TimeoutError("Prefect server did not become healthy")


async def _wait_deployment(timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            async with get_client() as client:
                await client.read_deployment_by_name(DEPLOYMENT)
            return
        except Exception:
            await asyncio.sleep(0.25)
    raise TimeoutError("Prefect deployment was not registered")


async def _wait_state(flow_run_id, wanted: str, timeout: float = 90):
    deadline = time.time() + timeout
    latest = None
    while time.time() < deadline:
        async with get_client() as client:
            latest = await client.read_flow_run(flow_run_id)
        if latest.state and latest.state.type.value == wanted:
            return latest
        await asyncio.sleep(0.5)
    raise TimeoutError("flow did not reach %s; latest=%s" % (wanted, latest.state if latest else None))


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-prefect-gate2-") as directory:
        root = Path(directory)
        port = _port()
        api = f"http://127.0.0.1:{port}/api"
        env = dict(os.environ)
        env.update({
            "PREFECT_HOME": str(root / "prefect"),
            "PREFECT_API_URL": api,
            "PREFECT_SERVER_ANALYTICS_ENABLED": "false",
            "DO_NOT_TRACK": "1",
            "PREFECT_LOGGING_LEVEL": "WARNING",
            "PYTHONPATH": str(ROOT),
        })
        server_log = (root / "server.log").open("w", encoding="utf-8")
        worker_log = (root / "worker.log").open("w", encoding="utf-8")
        server = worker = None
        try:
            prefect = str(Path(sys.executable).with_name("prefect"))
            server = subprocess.Popen(
                [prefect, "server", "start", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=env,
                stdout=server_log,
                stderr=subprocess.STDOUT,
            )
            _wait_health(api, server)
            worker = subprocess.Popen(
                [sys.executable, "-m", "runner.poc_prefect.serve"],
                cwd=ROOT,
                env=env,
                stdout=worker_log,
                stderr=subprocess.STDOUT,
            )
            with temporary_settings(updates={PREFECT_API_URL: api}):
                await _wait_deployment()
                journal = root / "journal.jsonl"
                flow_run = await run_deployment(
                    DEPLOYMENT,
                    parameters={"journal_path": str(journal)},
                    timeout=0,
                )
                await _wait_state(flow_run.id, "PAUSED")

                _stop(worker)
                worker = None
                await resume_flow_run(
                    flow_run.id,
                    run_input={"approved": True, "note": "durable-resume"},
                )
                worker = subprocess.Popen(
                    [sys.executable, "-m", "runner.poc_prefect.serve"],
                    cwd=ROOT,
                    env=env,
                    stdout=worker_log,
                    stderr=subprocess.STDOUT,
                )
                await _wait_state(flow_run.id, "COMPLETED")
            rows = [json.loads(line) for line in journal.read_text().splitlines()]
            assert [row["step"] for row in rows] == ["claim", "acp_run", "signal_done"]
            assert rows[-1]["answer"] == {"approved": True, "note": "durable-resume"}
            print("0119 Gate-2 Prefect: worker restart + durable HITL resume passed")
        except Exception:
            server_log.flush()
            worker_log.flush()
            print((root / "server.log").read_text()[-5000:], file=sys.stderr)
            print((root / "worker.log").read_text()[-5000:], file=sys.stderr)
            raise
        finally:
            _stop(worker)
            _stop(server)
            server_log.close()
            worker_log.close()


def main() -> int:
    asyncio.run(check())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
