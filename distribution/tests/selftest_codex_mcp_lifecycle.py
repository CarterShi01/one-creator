#!/usr/bin/env python3
"""Exercise the OC CLI's reversible Codex MCP registry adapter."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
OC = ROOT / "distribution" / "cli" / "oc"


FAKE_CODEX = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

home = Path(os.environ["CODEX_HOME"])
home.mkdir(parents=True, exist_ok=True)
state_path = home / "fake-mcp.json"
log_path = home / "fake-codex.log"
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\n")
state = json.loads(state_path.read_text()) if state_path.exists() else {}
if args[:2] == ["mcp", "get"]:
    name = args[2]
    if name not in state:
        raise SystemExit(1)
    print(json.dumps(state[name]))
elif args[:2] == ["mcp", "add"]:
    name = args[2]
    split = args.index("--")
    command = args[split + 1]
    command_args = args[split + 2:]
    state[name] = {
        "enabled": True,
        "transport": {
            "type": "stdio", "command": command, "args": command_args,
            "env": None, "env_vars": [], "cwd": None,
        },
    }
    state_path.write_text(json.dumps(state), encoding="utf-8")
elif args[:2] == ["mcp", "remove"]:
    state.pop(args[2], None)
    state_path.write_text(json.dumps(state), encoding="utf-8")
elif args and args[0] == "plugin":
    pass
else:
    raise SystemExit("unexpected fake Codex arguments: " + repr(args))
'''


def run_library(library: Path, command: str, environment: dict[str, str], *, ok: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["bash", "-c", f'source "$1"; {command}', str(OC), str(library)],
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    if ok and result.returncode:
        raise AssertionError(result.stderr or result.stdout)
    if not ok and result.returncode == 0:
        raise AssertionError("command unexpectedly succeeded")
    return result


def state(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-codex-mcp-") as directory:
        temp = Path(directory)
        # Source the actual function definitions without running the CLI dispatcher.
        source = OC.read_text(encoding="utf-8")
        library = temp / "oc-library.sh"
        library.write_text(source.rsplit('\ncase "${1:-}" in\n', 1)[0], encoding="utf-8")

        bin_dir = temp / "bin"
        bin_dir.mkdir()
        fake_codex = bin_dir / "codex"
        fake_codex.write_text(FAKE_CODEX, encoding="utf-8")
        fake_codex.chmod(0o755)

        root = temp / "install"
        root.mkdir()
        (root / "mcp-registration.json").write_text(json.dumps({
            "schema": "oc.native-mcp-registration/1",
            "servers": {"oc-app": {
                "command": "oc", "args": ["mcp", "proxy", "--hand", "codex"],
            }},
        }), encoding="utf-8")
        durable_home = temp / "durable-codex-home"
        transient_home = temp / "transient-session-home"
        environment = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            "HOME": str(temp / "home"),
            "CODEX_HOME": str(transient_home),
            "OC_CODEX_HOME": str(durable_home),
        }

        run_library(library, f'_native_reconcile codex "{root}"', environment)
        desired = state(durable_home / "fake-mcp.json")["oc-app"]
        assert desired["transport"]["command"] == "oc"
        assert desired["transport"]["args"] == ["mcp", "proxy", "--hand", "codex"]
        assert not (transient_home / "fake-mcp.json").exists()

        # A matching registration is an idempotent no-op.
        run_library(library, f'_native_reconcile codex "{root}"', environment)
        calls = [json.loads(line) for line in (durable_home / "fake-codex.log").read_text().splitlines()]
        assert sum(call[:2] == ["mcp", "add"] for call in calls) == 1

        # A user-owned same-name registration is never overwritten or removed.
        custom = {"oc-app": {
            "enabled": True,
            "transport": {"type": "stdio", "command": "user-server", "args": [],
                          "env": None, "env_vars": [], "cwd": None},
        }}
        (durable_home / "fake-mcp.json").write_text(json.dumps(custom), encoding="utf-8")
        result = run_library(library, f'_native_reconcile codex "{root}"', environment, ok=False)
        assert "拒绝覆盖" in result.stderr
        run_library(library, f'_native_deregister codex "{root}" ""', environment)
        assert state(durable_home / "fake-mcp.json") == custom

        # Registrations added by this transaction roll back, and owned matching
        # registrations are removed when leave passes their exact name.
        (durable_home / "fake-mcp.json").write_text("{}", encoding="utf-8")
        run_library(
            library,
            f'_native_reconcile codex "{root}"; _native_rollback codex "{root}"',
            environment,
        )
        assert state(durable_home / "fake-mcp.json") == {}
        run_library(
            library,
            f'_native_reconcile codex "{root}"; _native_deregister codex "{root}" oc-app',
            environment,
        )
        assert state(durable_home / "fake-mcp.json") == {}

    print("OC Codex native MCP lifecycle: durable home, no-op, collision, rollback, leave pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
