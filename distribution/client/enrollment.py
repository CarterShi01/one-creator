"""Agent-executed enrollment: connect this Agent to the selected OC over MCP.

Enrollment ends when the Agent's MCP connection initializes and lists Tools.
OC never installs or controls an Agent runtime on this machine; how the Agent
learns of waiting work (its wake level) is set up by the Agent itself from the
``dispatch`` section of ``/api/setup``.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import subprocess

from hands.adapters.catalog import adapter
from .mcp_registration import register
from .connection import ConnectionRegistry
from .state.layout import ClientLayout, atomic_private_write

SCHEMA = "oc.agent-enrollment/1"
BOUND = 256 * 1024
#: What the Agent does after enrolling, so OC can hand it work.
NEXT_STEP = {
    "role": "work/claim",
    "guide": "/api/setup#dispatch",
    "instruction": (
        "Read the dispatch section of /api/setup, set up the strongest wake level this "
        "Agent supports, call work/claim/register-agent, then have a new session call "
        "work/claim/next-task once."
    ),
}


class EnrollmentError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def read_private(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise EnrollmentError("private-state-invalid")
    if path.stat().st_size > BOUND:
        raise EnrollmentError("private-state-too-large")
    return path.read_text(encoding="utf-8").strip()


@contextmanager
def request_lock(path: Path):
    """Serialize one local enrollment; do not hold the credential lock."""
    import fcntl
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


class CliEffects:
    """Effect boundary: no human credential is inherited by Client commands."""
    def __init__(self, cli: Path, layout: ClientLayout, *, defer_adapter=False, external_verified=False):
        self.cli, self.layout = cli.resolve(), layout
        self.defer_adapter, self.external_verified = defer_adapter, external_verified
        self.environment = dict(os.environ)
        for key in ("OC_ACCOUNT_TOKEN", "OC_TOKEN", "OC_APP_BASE_URL", "OC_ARCHITECTURE_TOKEN"):
            self.environment.pop(key, None)
        self.environment["OC_CLIENT_HOME"] = str(layout.root)

    def _run(self, arguments: list[str], *, capture=False, input=None) -> str:
        command = ["bash", str(self.cli), *arguments]
        result = subprocess.run(command, env=self.environment, text=True, input=input,
                                capture_output=capture, timeout=600)
        if result.returncode == 75:
            raise EnrollmentError("browser-approval-required")
        if result.returncode:
            raise EnrollmentError("client-command-failed")
        output = result.stdout or ""
        if len(output.encode()) > 2 * 1024 * 1024:
            raise EnrollmentError("client-output-too-large")
        return output

    def bootstrap(self, agent: str, code: str | None) -> None:
        arguments = ["bootstrap", "--reuse-enrollment", "--agent", agent]
        if self.defer_adapter:
            arguments.append("--defer-hand-adapter")
        if code:
            arguments += ["--code", code]
        self._run(arguments)

    def mcp(self, agent: str) -> dict:
        # Retain the shared revocable MCP workload for generic use, while
        # Claude and Codex keep their own independent Hand credentials.
        register(layout=self.layout)
        hand = {"claude": "claude-code", "codex": "codex", "pi": "pi", "copilot": "copilot"}.get(agent, "mcp")
        ConnectionRegistry(self.layout).token(hand, allow_legacy=False, allow_environment=False)
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "oc-enroll", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        output = self._run(["mcp", "proxy", "--hand", hand], capture=True,
                           input="".join(json.dumps(row) + "\n" for row in messages))
        replies = [json.loads(line) for line in output.splitlines() if line.strip()]
        by_id = {row.get("id"): row for row in replies if isinstance(row, dict)}
        if (not isinstance(by_id.get(1, {}).get("result"), dict)
                or not isinstance(by_id.get(2, {}).get("result", {}).get("tools"), list)
                or any("error" in row for row in replies)):
            raise EnrollmentError("mcp-initialize-or-tools-failed")
        native = agent in {"claude", "codex"} and (not self.defer_adapter or self.external_verified)
        declaration = self.layout.root / "registrations" / (agent + ".json")
        atomic_private_write(declaration, (json.dumps({
            "schema": "oc.host-mcp-registration/1", "name": "oc-app",
            "transport": {"type": "stdio", "command": str(self.cli),
                          "args": ["mcp", "proxy", "--hand", hand]},
        }, sort_keys=True) + "\n").encode())
        return {"state": "connected" if native else "transport-verified",
                "initialize": True, "tools_list": True,
                "native_registration": "installed" if native else "external-registration-required",
                "registration_path": str(declaration)}


def enroll(agent: str, *, layout: ClientLayout, effects, code: str | None = None,
           emit=lambda value: None, lock=True) -> dict:
    name = "mcp" if agent == "mcp" else adapter(agent).name
    retry = f"oc enroll --agent {name}"
    result = {"schema": SCHEMA, "agent": name, "status": "in-progress", "stage": "bootstrap",
              "mcp": {"state": "not-connected"}, "next": dict(NEXT_STEP),
              "retry_command": retry, "retryable": True}
    receipt = layout.root / "receipts/enrollment" / (name + ".json")

    def stage(value):
        result["stage"] = value
        atomic_private_write(receipt, (json.dumps(result, sort_keys=True) + "\n").encode())
        emit({"schema": SCHEMA, "event": "stage", "stage": value, "agent": name})

    guard = request_lock(layout.root / "enrollment.lock") if lock else nullcontext()
    with guard:
        try:
            stage("bootstrap")
            effects.bootstrap(name, code)
            stage("mcp")
            result["mcp"] = effects.mcp(name)
            connected = result["mcp"].get("state") == "connected"
            result.update(status="ready" if connected else "partial", stage="complete",
                          retryable=False)
            if not connected:
                result["mcp"]["reason"] = "external-mcp-registration-required"
        except Exception as error:
            code_value = error.code if isinstance(error, EnrollmentError) else "enrollment-stage-failed"
            waiting = code_value == "browser-approval-required"
            result.update(status="waiting-approval" if waiting else
                          "partial" if result["mcp"].get("state") in {"connected", "transport-verified"} else "error",
                          error={"code": code_value})
            if waiting:
                pending = layout.root / "pending-link.json"
                try:
                    value = json.loads(read_private(pending))
                    result["approval"] = {"verification_uri": value["verification_uri"],
                                          "expires_at": value["expires_at"]}
                    result["continue_command"] = retry + " --code <browser-code>"
                except (OSError, ValueError, KeyError, EnrollmentError):
                    pass
        atomic_private_write(receipt, (json.dumps(result, sort_keys=True) + "\n").encode())
        emit(result)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="oc enroll")
    parser.add_argument("--agent", required=True)
    # Accepted for instructions written before managed execution was retired.
    parser.add_argument("--mcp-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--code")
    parser.add_argument("--cli", required=True, type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--defer-hand-adapter", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--external-adapter-verified", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    layout = ClientLayout.resolve()
    try:
        result = enroll(args.agent, code=args.code, layout=layout,
                        effects=CliEffects(args.cli, layout, defer_adapter=args.defer_hand_adapter,
                                           external_verified=args.external_adapter_verified),
                        emit=lambda value: print(json.dumps(value), flush=True))
    except (OSError, ValueError, RuntimeError):
        print(json.dumps({"schema": SCHEMA, "status": "error", "stage": "input",
                          "error": {"code": "invalid-agent-or-private-state"}}))
        return 64
    return 0 if result["status"] == "ready" else 75 if result["status"] == "waiting-approval" else 1


if __name__ == "__main__":
    raise SystemExit(main())
