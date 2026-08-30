#!/usr/bin/env python3
"""Shared isolation, black-box clients, assertions, and receipts.

Golden journeys intentionally speak only the same public MCP/REST/CLI surfaces
as users.  The one exception is contract mode, which may inspect source files
to prove that a required adapter is actually registered.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Iterator

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "e2e" / "lib"))
import mcp_call  # noqa: E402

SCHEMA = "oc.golden-journeys/1"
SECRET_NAMES = re.compile(r"(TOKEN|KEY|SECRET|PASSWORD|CREDENTIAL)", re.I)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def load_dotenv(path: Path) -> dict[str, str]:
    """Small dotenv reader that never evaluates shell and never logs values."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


def runtime_env() -> dict[str, str]:
    values = load_dotenv(REPO / ".env")
    env = {**values, **os.environ}
    founder = env.get("OC_APP_TOKEN") or env.get("OC_COCKPIT_TOKEN") or ""
    # e2e/lib/common.sh exports 127.0.0.1 as a legacy default before this
    # process starts. It is not an operator override and must not shadow the
    # deployment address declared in the repo's private .env.
    tailnet = (os.environ.get("OC_GOLDEN_TS_IP") or values.get("OC_TS_IP")
               or env.get("OC_TS_IP") or "127.0.0.1")
    explicit_base = os.environ.get("OC_GOLDEN_APP_BASE_URL") or values.get("OC_APP_BASE_URL")
    explicit_mcp = os.environ.get("OC_GOLDEN_MCP_URL") or values.get("OC_APP_MCP_URL")
    env.update({
        "OC_APP_TOKEN": founder,
        "OC_TOKEN": founder,
        "OC_APP_BASE_URL": explicit_base or f"http://{tailnet}:8932",
        "OC_APP_MCP_URL": explicit_mcp or f"http://{tailnet}:8932/mcp",
        "OC_E2E_EP_ORCH": explicit_mcp or f"http://{tailnet}:8932/mcp",
    })
    return env


def redact(value: str, env: dict[str, str]) -> str:
    text = str(value)
    secrets = sorted({v for k, v in env.items() if v and len(v) >= 8 and SECRET_NAMES.search(k)},
                     key=len, reverse=True)
    for secret in secrets:
        text = text.replace(secret, "<redacted>")
    return text


class JourneyFailure(AssertionError):
    pass


class JourneySkip(RuntimeError):
    pass


def deployed_omnigent_token(env: dict[str, str]) -> str:
    """Resolve a live bearer through the deployed official refresh implementation."""

    explicit = env.get("OC_GOLDEN_OMNIGENT_TOKEN", "").strip()
    if explicit:
        return explicit
    container = env.get("OC_GOLDEN_AUTOMATION_CONTAINER", "oc-work-automation").strip()
    server = env.get("OC_OMNIGENT_INTERNAL_URL", "http://omnigent-server:8000").rstrip("/")
    script = (
        "from hands.providers.omnigent.provider import _token_from_environment; "
        f"print(_token_from_environment({server!r}) or '')"
    )
    completed = subprocess.run(
        ["docker", "exec", container, "python", "-c", script],
        text=True, capture_output=True, timeout=30, check=False,
    )
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    token = lines[-1] if completed.returncode == 0 and lines else ""
    if not token or len(token) > 16_384:
        detail = redact(completed.stderr, env).strip()[-500:]
        raise JourneyFailure(
            f"deployed Omnigent credential refresh failed ({completed.returncode}): {detail}"
        )
    return token


def golden_placement(env: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Choose an explicit placement, or the sole deployed test placement."""

    try:
        document = json.loads(env.get("OC_AUTOMATION_PLACEMENTS_JSON", "{}") or "{}")
    except json.JSONDecodeError as error:
        raise JourneyFailure("OC_AUTOMATION_PLACEMENTS_JSON is invalid") from error
    placements = document if isinstance(document, dict) else {}
    selector = env.get("OC_GOLDEN_AUTOMATION_PLACEMENT", "").strip()
    if not selector and len(placements) == 1:
        selector = str(next(iter(placements)))
    selected = placements.get(selector)
    if not selector or not isinstance(selected, dict):
        raise JourneyFailure("golden automation placement is not configured")
    host_ref = str(selected.get("provider_host_ref") or "").strip()
    workspace = str(selected.get("workspace") or "").strip()
    if not host_ref or not workspace.startswith("/"):
        raise JourneyFailure(f"golden automation placement is incomplete: {selector}")
    return selector, {"provider_host_ref": host_ref, "workspace": workspace}


def select_ready_omnigent_agent(
    agents: list[dict[str, Any]], hosts: list[dict[str, Any]], *,
    host_ref: str, requested_name: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Select one registered Agent whose harness is ready on the chosen Host."""

    host = next((row for row in hosts
                 if str(row.get("host_id") or row.get("id") or "") == host_ref), None)
    if not isinstance(host, dict) or not (
        host.get("online") is True or str(host.get("status") or "").lower() == "online"
    ):
        raise JourneyFailure(f"configured Omnigent Host is not online: {host_ref}")
    readiness = host.get("configured_harnesses") or {}

    def ready(agent: dict[str, Any]) -> bool:
        value = readiness.get(str(agent.get("harness") or "")) if isinstance(readiness, dict) else None
        return value is True or str(value or "").lower() in {"ready", "available", "configured"}

    if requested_name:
        agent = next((row for row in agents if row.get("name") == requested_name), None)
        if not isinstance(agent, dict) or not ready(agent):
            raise JourneyFailure(
                f"requested Omnigent Agent is absent or not ready on Host: {requested_name}"
            )
        return agent, host
    candidates = [row for row in agents if isinstance(row, dict) and row.get("id") and ready(row)]
    priority = {"oc_pi_hy3_operator": 0, "codex-native-ui": 1, "claude-native-ui": 2}
    candidates.sort(key=lambda row: (priority.get(str(row.get("name") or ""), 50),
                                     str(row.get("name") or "")))
    if not candidates:
        raise JourneyFailure("no registered Omnigent Agent has a ready harness on the Host")
    return candidates[0], host


class Harness:
    def __init__(self, *, mode: str, report_dir: Path | None = None,
                 keep: bool = False) -> None:
        self.mode = mode
        self.keep = keep
        self.env = runtime_env()
        self.run_id = os.environ.get("OC_GOLDEN_RUN_ID") or (
            dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        )
        self.report_dir = (report_dir or REPO / ".oc" / "verification" /
                           f"{self.run_id}-golden").resolve()
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.sandbox = Path(tempfile.mkdtemp(prefix=f"oc-golden-{self.run_id}-"))
        self.receipt: dict[str, Any] = {
            "schema": SCHEMA, "run_id": self.run_id, "mode": mode,
            "started_at": now(), "status": "running", "journeys": [],
            "report_dir": str(self.report_dir),
        }
        self._journey: dict[str, Any] | None = None
        self._atomic_receipt()

    @property
    def full(self) -> bool:
        return self.mode == "full"

    @property
    def endpoint(self) -> str:
        return self.env["OC_E2E_EP_ORCH"]

    @property
    def app_base(self) -> str:
        return self.env["OC_APP_BASE_URL"].rstrip("/")

    def _atomic_receipt(self) -> None:
        target = self.report_dir / "receipt.json"
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self.receipt, ensure_ascii=False, indent=2,
                                        sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, target)

    @contextlib.contextmanager
    def journey(self, journey_id: str, name: str) -> Iterator[dict[str, Any]]:
        item: dict[str, Any] = {"id": journey_id, "name": name, "started_at": now(),
                               "status": "running", "checks": [], "artifacts": []}
        self.receipt["journeys"].append(item)
        self._journey = item
        self._atomic_receipt()
        print(f"\n══ {journey_id} {name} ══", flush=True)
        try:
            yield item
        except BaseException as exc:
            item["status"] = "fail"
            item["error"] = redact(f"{type(exc).__name__}: {exc}", self.env)[:2000]
            raise
        finally:
            if item["status"] == "running":
                statuses = {row["status"] for row in item["checks"]}
                item["status"] = "fail" if "fail" in statuses else (
                    "skip" if statuses == {"skip"} else "pass")
            item["finished_at"] = now()
            self._journey = None
            self._atomic_receipt()

    def check(self, name: str, fn: Callable[[], Any], *, required: bool = True) -> Any:
        assert self._journey is not None
        started = time.monotonic()
        row: dict[str, Any] = {"name": name, "started_at": now(), "required": required}
        try:
            value = fn()
            if value is False:
                raise JourneyFailure("assertion returned false")
            row["status"] = "pass"
            if isinstance(value, str):
                row["detail"] = redact(value, self.env)[:1200]
            elif isinstance(value, (dict, list, int, float, bool)):
                row["detail"] = value
            print(f"  ✓ {name}", flush=True)
            return value
        except JourneySkip as exc:
            row["status"] = "fail" if required and self.full else "skip"
            row["detail"] = redact(str(exc), self.env)[:1200]
            marker = "✗" if row["status"] == "fail" else "○"
            print(f"  {marker} {name}: {row['detail']}", flush=True)
            if row["status"] == "fail":
                raise JourneyFailure(f"{name}: {exc}") from exc
            return None
        except BaseException as exc:
            row["status"] = "fail" if required else "skip"
            row["detail"] = redact(f"{type(exc).__name__}: {exc}", self.env)[:1200]
            marker = "✗" if row["status"] == "fail" else "○"
            print(f"  {marker} {name}: {row['detail']}", flush=True)
            if required:
                raise
            return None
        finally:
            row["duration_seconds"] = round(time.monotonic() - started, 3)
            row["finished_at"] = now()
            self._journey["checks"].append(row)
            self._atomic_receipt()

    def require(self, condition: Any, detail: str) -> str:
        if not condition:
            raise JourneyFailure(detail)
        return detail

    def command(self, label: str, command: list[str], *, cwd: Path | None = None,
                env: dict[str, str] | None = None, timeout: int = 600,
                ok_codes: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
        run_env = {**self.env, **(env or {})}
        completed = subprocess.run(command, cwd=cwd or REPO, env=run_env, text=True,
                                   capture_output=True, timeout=timeout, check=False)
        output = redact((completed.stdout or "") + (completed.stderr or ""), run_env)
        log = self.report_dir / f"{label}.log"
        log.write_text(output, encoding="utf-8")
        if self._journey is not None:
            self._journey["artifacts"].append(log.name)
        if completed.returncode not in ok_codes:
            raise JourneyFailure(
                f"command {label} exited {completed.returncode}: {output[-1000:]}"
            )
        return completed

    def mcp(self, ref: str, args: dict[str, Any] | None = None, *, write: bool = False,
            token: str | None = None) -> Any:
        previous = os.environ.get("OC_APP_TOKEN")
        os.environ["OC_APP_TOKEN"] = token if token is not None else self.env["OC_APP_TOKEN"]
        try:
            is_error, payload = mcp_call.invoke(self.endpoint, ref, args or {}, write=write)
        finally:
            if previous is None:
                os.environ.pop("OC_APP_TOKEN", None)
            else:
                os.environ["OC_APP_TOKEN"] = previous
        if is_error:
            raise JourneyFailure(f"MCP {ref} rejected: {json.dumps(payload, ensure_ascii=False)[:800]}")
        return payload

    def mcp_direct(self, tool: str, args: dict[str, Any] | None = None) -> Any:
        previous = os.environ.get("OC_APP_TOKEN")
        os.environ["OC_APP_TOKEN"] = self.env["OC_APP_TOKEN"]
        try:
            is_error, payload = mcp_call.call(self.endpoint, tool, args or {})
        finally:
            if previous is None:
                os.environ.pop("OC_APP_TOKEN", None)
            else:
                os.environ["OC_APP_TOKEN"] = previous
        if is_error:
            raise JourneyFailure(f"MCP {tool} rejected: {payload}")
        return payload

    def http(self, method: str, url: str, body: dict[str, Any] | None = None, *,
             token: str | None = None, headers: dict[str, str] | None = None,
             timeout: int = 60, expected: tuple[int, ...] = (200,)) -> tuple[int, Any, dict[str, str]]:
        raw = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        request_headers = {"Accept": "application/json", **(headers or {})}
        bearer = self.env["OC_APP_TOKEN"] if token is None else token
        if bearer:
            request_headers.setdefault("Authorization", "Bearer " + bearer)
        if raw is not None:
            request_headers.setdefault("Content-Type", "application/json")
        request = urllib.request.Request(url, data=raw, method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = response.status
                payload_raw = response.read()
                response_headers = dict(response.headers.items())
        except urllib.error.HTTPError as exc:
            status, payload_raw = exc.code, exc.read()
            response_headers = dict(exc.headers.items()) if exc.headers else {}
        try:
            payload: Any = json.loads(payload_raw or b"{}")
        except json.JSONDecodeError:
            payload = payload_raw.decode("utf-8", errors="replace")
        if status not in expected:
            raise JourneyFailure(f"HTTP {method} {url} -> {status}: {str(payload)[:600]}")
        return status, payload, response_headers

    def add_artifact(self, path: Path) -> None:
        assert self._journey is not None
        try:
            name = str(path.resolve().relative_to(self.report_dir))
        except ValueError:
            name = str(path.resolve())
        self._journey["artifacts"].append(name)
        self._atomic_receipt()

    def finish(self) -> int:
        failed = [j for j in self.receipt["journeys"] if j["status"] == "fail"]
        skipped = [j for j in self.receipt["journeys"] if j["status"] == "skip"]
        self.receipt["status"] = "fail" if failed or (self.full and skipped) else "pass"
        self.receipt["finished_at"] = now()
        self.receipt["summary"] = {
            "total": len(self.receipt["journeys"]),
            "pass": sum(j["status"] == "pass" for j in self.receipt["journeys"]),
            "fail": len(failed), "skip": len(skipped),
        }
        self._atomic_receipt()
        lines = [f"# OC golden journeys — {self.run_id}", "",
                 f"Mode: `{self.mode}` · Status: **{self.receipt['status']}**", "",
                 "| journey | status | checks |", "|---|---:|---:|"]
        for item in self.receipt["journeys"]:
            lines.append(f"| {item['id']} {item['name']} | {item['status']} | {len(item['checks'])} |")
        lines.extend(["", f"Receipt: `{self.report_dir / 'receipt.json'}`", ""])
        (self.report_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
        if not self.keep:
            shutil.rmtree(self.sandbox, ignore_errors=True)
        else:
            self.receipt["sandbox"] = str(self.sandbox)
            self._atomic_receipt()
        print(f"\nGolden journeys: {self.receipt['status']} — {self.report_dir}", flush=True)
        return 0 if self.receipt["status"] == "pass" else 1


def json_tail(text: str) -> dict[str, Any]:
    for line in reversed(text.splitlines()):
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise JourneyFailure("command did not emit a JSON summary")


def wait_until(fn: Callable[[], Any], *, timeout: float, interval: float = 1.0,
               description: str = "condition") -> Any:
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    raise JourneyFailure(f"timed out waiting for {description}; last={last!r}")
