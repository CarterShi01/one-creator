#!/usr/bin/env python3
"""Exercise the OC CLI's reversible Codex MCP registry adapter."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib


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
plugin_state_path = home / "fake-plugins.json"
log_path = home / "fake-codex.log"
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\n")
state = json.loads(state_path.read_text()) if state_path.exists() else {}
plugins = json.loads(plugin_state_path.read_text()) if plugin_state_path.exists() else {
    "marketplace": False, "plugin": False,
}
marketplace_root = Path(os.environ.get("FAKE_MARKETPLACE_ROOT", "/missing"))
if (args[:1] == ["mcp"] and plugins["marketplace"]
        and not (marketplace_root / ".agents/plugins/marketplace.json").is_file()):
    raise SystemExit("configured marketplace manifest is missing")
if args[:3] == ["plugin", "marketplace", "list"]:
    rows = [{"name": "one-creator-local"}] if plugins["marketplace"] else []
    print(json.dumps({"marketplaces": rows}))
elif args[:2] == ["plugin", "list"]:
    rows = ([{"pluginId": "one-creator@one-creator-local"}]
            if plugins["plugin"] else [])
    print(json.dumps({"installed": rows}))
elif args[:3] == ["plugin", "marketplace", "add"]:
    plugins["marketplace"] = True
    plugin_state_path.write_text(json.dumps(plugins), encoding="utf-8")
elif args[:3] == ["plugin", "marketplace", "remove"]:
    plugins["marketplace"] = False
    plugin_state_path.write_text(json.dumps(plugins), encoding="utf-8")
elif args[:2] == ["plugin", "add"]:
    plugins["plugin"] = True
    plugin_state_path.write_text(json.dumps(plugins), encoding="utf-8")
elif args[:2] == ["plugin", "remove"]:
    plugins["plugin"] = False
    plugin_state_path.write_text(json.dumps(plugins), encoding="utf-8")
elif args[:2] == ["mcp", "get"]:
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
            "FAKE_MARKETPLACE_ROOT": str(root),
        }

        # During migration, detach the old marketplace while its manifest is
        # still valid. Codex MCP commands must then remain usable after the
        # installer replaces that tree.
        legacy_manifest = root / ".agents" / "plugins" / "marketplace.json"
        legacy_manifest.parent.mkdir(parents=True)
        legacy_manifest.write_text("{}", encoding="utf-8")
        plugin_state = durable_home / "fake-plugins.json"
        durable_home.mkdir(parents=True)
        plugin_state.write_text(json.dumps({
            "marketplace": True, "plugin": True,
        }), encoding="utf-8")
        moved_manifest = root / "legacy-marketplace.json"
        run_library(
            library,
            f'_native_prepare codex "{root}"; '
            f'mv "{legacy_manifest}" "{moved_manifest}"; '
            f'_native_reconcile codex "{root}"; _native_finalize codex',
            environment,
        )
        assert state(plugin_state) == {"marketplace": False, "plugin": False}
        assert "oc-app" in state(durable_home / "fake-mcp.json")

        # A failed migration can restore the legacy registration after its
        # files are rolled back.
        run_library(library, '_native_deregister codex "ignored" oc-app', environment)
        moved_manifest.replace(legacy_manifest)
        plugin_state.write_text(json.dumps({
            "marketplace": True, "plugin": True,
        }), encoding="utf-8")
        run_library(
            library,
            f'_native_prepare codex "{root}"; '
            f'mv "{legacy_manifest}" "{moved_manifest}"; '
            f'mv "{moved_manifest}" "{legacy_manifest}"; '
            f'_native_restore_legacy codex "{root}"',
            environment,
        )
        assert state(plugin_state) == {"marketplace": True, "plugin": True}

        run_library(library, f'_native_reconcile codex "{root}"', environment)
        desired = state(durable_home / "fake-mcp.json")["oc-app"]
        assert desired["transport"]["command"] == "oc"
        assert desired["transport"]["args"] == ["mcp", "proxy", "--hand", "codex"]
        assert not (transient_home / "fake-mcp.json").exists()

        # A matching registration is an idempotent no-op.
        calls = [json.loads(line) for line in (durable_home / "fake-codex.log").read_text().splitlines()]
        adds_before = sum(call[:2] == ["mcp", "add"] for call in calls)
        run_library(library, f'_native_reconcile codex "{root}"', environment)
        calls = [json.loads(line) for line in (durable_home / "fake-codex.log").read_text().splitlines()]
        assert sum(call[:2] == ["mcp", "add"] for call in calls) == adds_before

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

        # The macOS desktop app can exist without a separately installed Codex
        # CLI. In that case the same adapter updates the shared user config
        # directly, while preserving unrelated settings and retaining the same
        # collision, rollback, and leave semantics.
        direct_home = temp / "desktop-only-codex-home"
        direct_home.mkdir()
        config_path = direct_home / "config.toml"
        config_path.write_text('model = "gpt-test"\n', encoding="utf-8")
        direct_environment = {
            **environment,
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "OC_CODEX_HOME": str(direct_home),
        }
        # Keep the test interpreter (tomllib requires 3.11+) while excluding
        # the fake Codex binary; system python3 may still be Ubuntu's 3.10.
        fake_codex.unlink()
        (bin_dir / "python3").symlink_to(sys.executable)
        run_library(library, f'_native_reconcile codex "{root}"', direct_environment)
        parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
        direct = parsed["mcp_servers"]["oc-app"]
        assert direct["command"] == str(Path(direct_environment["HOME"]) / ".local/bin/oc")
        assert direct["args"] == ["mcp", "proxy", "--hand", "codex"]
        assert parsed["model"] == "gpt-test"
        original = config_path.read_text(encoding="utf-8")
        run_library(library, f'_native_reconcile codex "{root}"', direct_environment)
        assert config_path.read_text(encoding="utf-8") == original

        run_library(
            library,
            f'_native_reconcile codex "{root}"; _native_rollback codex "{root}"',
            {**direct_environment, "OC_CODEX_HOME": str(temp / "desktop-rollback")},
        )
        rollback_config = temp / "desktop-rollback" / "config.toml"
        assert not tomllib.loads(rollback_config.read_text(encoding="utf-8")).get("mcp_servers")

        run_library(
            library,
            f'_native_deregister codex "{root}" oc-app',
            direct_environment,
        )
        parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
        assert parsed["model"] == "gpt-test"
        assert not parsed.get("mcp_servers")

        config_path.write_text(
            '[mcp_servers."oc-app"]\ncommand = "user-server"\nargs = []\n',
            encoding="utf-8",
        )
        result = run_library(
            library, f'_native_reconcile codex "{root}"', direct_environment, ok=False,
        )
        assert "拒绝覆盖" in result.stderr
        assert tomllib.loads(config_path.read_text(encoding="utf-8"))["mcp_servers"]["oc-app"]["command"] == "user-server"

    print("OC Codex MCP lifecycle: CLI + desktop config, migration, no-op, collision, rollback, leave pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
