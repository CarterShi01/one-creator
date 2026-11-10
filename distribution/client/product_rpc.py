"""Structured WSL access to the existing OC Client enrollment and MCP registration authorities."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import sys

from desktop import runtime as facade


class ProductEffects(facade.Effects):
    def __init__(self, *, bridge_root: Path, **kwargs):
        super().__init__(**kwargs)
        self.bridge_root = bridge_root

    def connect_agent(self, endpoint, agent):
        from distribution.client import mcp_registration
        from distribution.client.state.layout import ClientLayout
        command = sys.executable
        arguments = ["-B", str(self.bridge_root / "bridge_main.py"), "--mcp-proxy"]
        previous_transport = None
        contract = self.client_root / "mcp-registration.json"
        if contract.exists():
            saved = facade._json(facade._private_read(contract))
            old = saved.get("transport", {}) if isinstance(saved, dict) else {}
            installed = str(Path.home() / ".local" / "bin" / "oc")
            if old.get("command") == installed and old.get("args") == ["mcp", "proxy", "--hand", "mcp"] and Path(installed).is_file():
                command, arguments = installed, old["args"]
            elif old.get("command") == sys.executable and isinstance(old.get("args"), list) and len(old["args"]) == 3:
                import re
                old_args = old["args"]
                if old_args[0] == "-B" and old_args[2] == "--mcp-proxy" and isinstance(old_args[1], str):
                    old_entry = facade.absolute_path(old_args[1], "Owned MCP bridge")
                    try:
                        relative = old_entry.relative_to(Path.home() / ".oc" / "product" / "bridges")
                    except ValueError:
                        relative = None
                    if relative is not None and len(relative.parts) == 2 and re.fullmatch(r"[a-f0-9]{64}", relative.parts[0]) and relative.parts[1] == "bridge_main.py" and old_entry.is_file():
                        previous_transport = old
        with self._client_transport(mcp_registration, endpoint):
            declaration = mcp_registration.register(
                layout=ClientLayout(self.client_root), command=command, arguments=arguments,
                previous_transport=previous_transport,
            )
        return {"agent": agent, "hand": "mcp", "registration": declaration,
                "registrationState": "host-action-required", "sessionsOwned": False,
                **self.machine_metadata(endpoint)}


def execute(request, *, effects):
    if not isinstance(request, dict) or set(request) != {"action", "input"}:
        facade.fail("invalid_request", "Expected one structured Client request.")
    action, inputs = request["action"], request["input"]
    if not isinstance(action, str) or not isinstance(inputs, dict):
        facade.fail("invalid_input", "Client input must be an object.")
    fields = {
        "check": {"endpoint"}, "authorized": {"endpoint"},
        "enroll": {"endpoint", "code"}, "pending": {"endpoint"},
        "register": {"endpoint", "agent"}, "metadata": {"endpoint"},
        "disconnect": {"endpoint"},
    }
    if action not in fields or set(inputs) - fields[action]:
        facade.fail("invalid_input", "Unknown structured Client operation or fields.")
    if action == "register" and inputs.get("agent") not in {"claude-code", "codex", "mcp"}:
        facade.fail("invalid_agent", "Agent must be claude-code, codex or mcp.")
    if action == "enroll" and inputs.get("code") is not None:
        import re
        if not isinstance(inputs["code"], str) or not re.fullmatch(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){2}", inputs["code"]):
            facade.fail("invalid_authorization_code", "Use the browser's one-time device authorization code.")
    endpoint = facade.endpoint_origin(inputs.get("endpoint")) if "endpoint" in inputs else None
    if action == "check":
        effects.check_connection(endpoint)
        return {}
    if action == "authorized":
        return {"authorized": effects.authorized(endpoint)}
    if action == "enroll":
        return {"authorization": effects.enroll(endpoint, inputs.get("code"))}
    if action == "pending":
        return {"authorization": effects.pending_authorization(endpoint)}
    if action == "register":
        return effects.connect_agent(endpoint, inputs["agent"])
    if action == "metadata":
        return effects.machine_metadata(endpoint)
    if action == "disconnect":
        effects.disconnect(endpoint)
        return {}
    facade.fail("unknown_action", "Unknown structured Client operation.")


def main(argv=None, *, bridge_root=None, effects=None, stdin=None, stdout=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--mcp-proxy"]:
        for key in ("OC_TOKEN", "OC_ACCOUNT_TOKEN", "OC_APP_BASE_URL", "OC_CLIENT_HOME",
                    "OC_ARCHITECTURE_BASE_URL", "OC_ARCHITECTURE_TOKEN"):
            os.environ.pop(key, None)
        from distribution.client.mcp_bridge import main as proxy
        return proxy(["--hand", "mcp"])
    output = stdout or sys.stdout
    try:
        if argv:
            facade.fail("invalid_request", "Client RPC accepts only bounded stdin JSON.")
        body = (stdin or sys.stdin.buffer).read(facade.MAX_REQUEST + 1)
        if len(body) > facade.MAX_REQUEST:
            facade.fail("request_too_large", "Client request exceeded its size limit.")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = execute(facade._json(body), effects=effects or ProductEffects(bridge_root=bridge_root))
        response = {"ok": True, "result": result}
    except Exception as error:
        response = {"ok": False, "error": facade._public_error(error)}
    output.write(json.dumps(response, separators=(",", ":")) + "\n")
    output.flush()
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    raise SystemExit(main(bridge_root=root))
