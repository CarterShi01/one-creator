"""Agent-executed enrollment glue over the existing Client and Host transactions."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

from hands.adapters.catalog import adapter, entry_capabilities
from .connection import ConnectionRegistry
from .mcp_registration import register
from .omnigent_host import (
    HostLifecycle, RECEIPT_SCHEMA, normalize_machine_ref, normalize_server_url,
)
from .state.layout import ClientLayout, atomic_private_write

SCHEMA = "oc.agent-enrollment/1"
METADATA_SCHEMA = "oc.agent-enrollment-metadata/1"
METADATA_PATH = "/v1/account/enrollment-metadata"
BOUND = 256 * 1024


class EnrollmentError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_private(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise EnrollmentError("private-state-invalid")
    if path.stat().st_size > BOUND:
        raise EnrollmentError("private-state-too-large")
    return path.read_text(encoding="utf-8").strip()


def authenticated_metadata(layout: ClientLayout, *, opener=None) -> dict:
    registry = ConnectionRegistry(layout)
    endpoint = normalize_server_url(registry.endpoint(allow_environment=False))
    token = registry.token("client-device", allow_legacy=False, allow_environment=False)
    request = urllib.request.Request(endpoint + METADATA_PATH, headers={
        "Authorization": "Bearer " + token, "Accept": "application/json",
    })
    try:
        with (opener or urllib.request.build_opener(NoRedirect())).open(request, timeout=20) as response:
            raw = response.read(BOUND + 1)
    except urllib.error.HTTPError as error:
        raise EnrollmentError("oc-authorization-rejected" if error.code in {401, 403}
                              else "oc-metadata-unavailable") from None
    except (OSError, urllib.error.URLError):
        raise EnrollmentError("oc-metadata-unavailable") from None
    if len(raw) > BOUND:
        raise EnrollmentError("oc-metadata-too-large")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, ValueError):
        raise EnrollmentError("oc-metadata-invalid") from None
    metadata = value if isinstance(value, dict) else None
    if not isinstance(metadata, dict) or metadata.get("schema") != METADATA_SCHEMA:
        raise EnrollmentError("oc-enrollment-metadata-unsupported")
    return metadata


def admitted_identity(metadata: dict, layout: ClientLayout) -> dict:
    identity = metadata.get("identity")
    machine = normalize_machine_ref(read_private(layout.root / "machine-ref"))
    principal = read_private(layout.root / "principal-ref")
    if (not isinstance(identity, dict) or identity.get("admitted") is not True
            or identity.get("machine_ref") != machine
            or identity.get("principal_ref") != principal or not principal.startswith("principal://")):
        raise EnrollmentError("machine-admission-mismatch")
    return {"machine_ref": machine, "principal_ref": principal, "admitted": True}


class CliEffects:
    """Effect boundary: no human credential is inherited by Provider commands."""
    def __init__(self, cli: Path, layout: ClientLayout, *, defer_adapter=False, external_verified=False):
        self.cli, self.layout = cli.resolve(), layout
        self.defer_adapter, self.external_verified = defer_adapter, external_verified
        self.environment = dict(os.environ)
        for key in ("OC_ACCOUNT_TOKEN", "OC_TOKEN", "OC_APP_BASE_URL",
                    "OC_OMNIGENT_SERVER_URL", "OC_ARCHITECTURE_TOKEN"):
            self.environment.pop(key, None)
        self.environment["OC_CLIENT_HOME"] = str(layout.root)
        self.host = HostLifecycle(
            layout.root / "installations/omnigent-host/user.json",
            layout.root / "components/omnigent-host/config.json",
        )

    def _run(self, arguments: list[str], *, capture=False, input=None) -> str:
        command = ["bash", str(self.cli), *arguments]
        result = subprocess.run(command, env=self.environment, text=True, input=input,
                                capture_output=capture, timeout=600)
        if result.returncode == 75:
            raise EnrollmentError("browser-approval-required")
        if result.returncode:
            # Inspect only stable diagnostics, never emit upstream bodies,
            # headers or authentication output in the public result.
            if capture and "Provider login required" in (result.stderr or ""):
                raise EnrollmentError("provider-auth-required")
            if capture and any(value in (result.stderr or "") for value in ("HTTP 401", "HTTP 403")):
                raise EnrollmentError("provider-authorization-rejected")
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

    def metadata(self) -> dict:
        return authenticated_metadata(self.layout)

    def mcp(self, agent: str) -> dict:
        # Retain the shared revocable MCP workload for generic/Provider use,
        # while Claude and Codex keep their own independent Hand credentials.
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

    def ensure_runtime(self, server: str) -> dict:
        binary = self.host._binary(required=False)
        if binary is None:
            self._run(["omnigent", "install"])
            return {"ownership": "owned-installation"}
        if self.host.state_path.exists():
            receipt = json.loads(read_private(self.host.state_path))
            if (receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("component") != "omnigent-host"
                    or Path(str(receipt.get("binary", ""))).resolve() != Path(binary).resolve()):
                raise EnrollmentError("provider-installation-ownership-mismatch")
            return {"ownership": "owned-installation"}
        status = json.loads(self._run(["omnigent", "status", "--json"], capture=True))
        rows = status.get("daemons")
        if not isinstance(rows, list) or any(row.get("process") not in {"online", "offline"} for row in rows):
            raise EnrollmentError("unowned-provider-status-unknown")
        live = [row for row in rows if row.get("process") == "online"]
        if (len(live) != 1 or live[0].get("server_url") != server
                or live[0].get("host_status") != "online" or live[0].get("error")):
            raise EnrollmentError("unowned-provider-installation-not-adopted")
        return {"ownership": "live-service-reuse-only"}

    def prepare(self, agent: str) -> None:
        if not self.host.state_path.exists() and adapter(agent).extras:
            raise EnrollmentError("unowned-provider-dependencies-not-modified")
        self._run(["agent", "prepare", agent])

    def connect(self, server: str, machine: str) -> None:
        self._run(["connect", "--server", server, "--machine", machine])

    def check(self, agent: str) -> dict:
        return json.loads(self._run(["agent", "check", agent], capture=True))


def enroll(agent: str, *, managed: bool, confirmed: bool, layout: ClientLayout,
           effects, code: str | None = None, emit=lambda value: None,
           lock=True) -> dict:
    name = "mcp" if agent == "mcp" else adapter(agent).name
    retry = f"oc enroll --agent {name} " + ("--managed --confirmed" if managed else "--mcp-only")
    result = {"schema": SCHEMA, "agent": name, "status": "in-progress", "stage": "consent",
              "mcp": {"state": "not-connected"},
              "managed": {"state": "not-requested" if not managed else "not-verified"},
              "capabilities": entry_capabilities(name), "checks": [],
              "retry_command": retry, "retryable": True}
    # Consent is checked before even creating private state or contacting OC.
    if managed and not confirmed:
        result.update(status="error", error={"code": "managed-consent-required"}, retryable=False)
        emit(result)
        return result
    receipt = layout.root / "receipts/enrollment" / (name + ".json")

    def stage(value):
        result["stage"] = value
        atomic_private_write(receipt, (json.dumps(result, sort_keys=True) + "\n").encode())
        emit({"schema": SCHEMA, "event": "stage", "stage": value, "agent": name})

    from .agent_runtime import request_lock
    guard = request_lock(layout.root / "enrollment.lock") if lock else nullcontext()
    with guard:
        try:
            stage("bootstrap")
            effects.bootstrap(name, code)
            stage("mcp")
            result["mcp"] = effects.mcp(name)
            if not managed:
                result.update(status="ready" if result["mcp"].get("state") == "connected" else "partial",
                              stage="complete", retryable=False)
            elif name == "mcp":
                result.update(status="partial", stage="capability",
                              managed={"state": "unsupported", "reason": "no-execution-adapter"},
                              retryable=False)
            else:
                stage("admission")
                metadata = effects.metadata()
                identity = admitted_identity(metadata, layout)
                result["identity"] = identity
                provider = metadata.get("provider")
                if (not isinstance(provider, dict) or provider.get("name") != "omnigent"
                        or provider.get("state") != "available" or not provider.get("server_url")):
                    raise EnrollmentError("provider-address-unavailable")
                try:
                    server = normalize_server_url(provider["server_url"])
                except (TypeError, ValueError):
                    raise EnrollmentError("provider-address-invalid") from None
                result["provider"] = {"name": "omnigent", "server_url": server}
                stage("runtime-install")
                result["runtime"] = effects.ensure_runtime(server)
                stage("adapter-prepare")
                effects.prepare(name)
                stage("host-connect")
                effects.connect(server, identity["machine_ref"])
                # connect acknowledges the exact Host/Machine link via OC. A
                # subsequent Provider-authenticated probe, not exit zero,
                # attests online status and the selected harness.
                stage("agent-check")
                facts = effects.check(name)
                keys = ("dependencies_available", "sandbox_dependencies_available",
                        "managed_terminal_dependencies_available", "host_online",
                        "provider_reported_readiness", "preflight_available")
                result["checks"] = [{"id": key, "state": "pass" if facts.get(key) is True
                                     else "fail" if facts.get(key) is False else "unknown"} for key in keys]
                verified = all(facts.get(key) is True for key in keys)
                native = result["mcp"].get("state") == "connected"
                result["managed"] = {
                    "state": "preflight-ready" if verified and native else "partial",
                    "host_link": "acknowledged", "host_online": facts.get("host_online") is True,
                    "agent_preflight": verified,
                    "execution_unverified": facts.get("execution_unverified") or [
                        "model-turn-and-entitlement", "session-control-and-recovery"],
                }
                result["capabilities"]["managed_launch"]["state"] = "available" if verified else "not-verified"
                result.update(status="ready" if verified and native else "partial", stage="complete")
                if not native:
                    result["managed"]["reason"] = "external-mcp-registration-required"
        except Exception as error:
            code = error.code if isinstance(error, EnrollmentError) else "enrollment-stage-failed"
            waiting = code == "browser-approval-required"
            result.update(status="waiting-approval" if waiting else
                          "partial" if result["mcp"].get("state") in {"connected", "transport-verified"} else "error",
                          error={"code": code})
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
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--managed", action="store_true")
    scope.add_argument("--mcp-only", action="store_true")
    parser.add_argument("--confirmed", action="store_true",
                        help="explicit user consent for installing and activating this machine's managed Host")
    parser.add_argument("--code")
    parser.add_argument("--cli", required=True, type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--defer-hand-adapter", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--external-adapter-verified", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    layout = ClientLayout.resolve()
    try:
        result = enroll(args.agent, managed=args.managed, confirmed=args.confirmed, code=args.code,
                        layout=layout, effects=CliEffects(args.cli, layout, defer_adapter=args.defer_hand_adapter,
                                                       external_verified=args.external_adapter_verified),
                        emit=lambda value: print(json.dumps(value), flush=True))
    except (OSError, ValueError, RuntimeError):
        print(json.dumps({"schema": SCHEMA, "status": "error", "stage": "input",
                          "error": {"code": "invalid-agent-or-private-state"}}))
        return 64
    return 0 if result["status"] == "ready" else 75 if result["status"] == "waiting-approval" else 1


if __name__ == "__main__":
    raise SystemExit(main())
