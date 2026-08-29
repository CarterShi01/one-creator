#!/usr/bin/env python3
"""One curl bootstrap; every later human-facing action stays inside the Agent."""

from __future__ import annotations

import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from unittest.mock import patch

from oc_app.modules.account.adapters import users


ROOT = Path(__file__).resolve().parents[2]
SECRET = "single-facade-bootstrap-secret-with-more-than-32-bytes"
PASSWORD = "correct horse battery staple"


def port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def private(path: Path) -> bool:
    return stat.S_IMODE(path.stat().st_mode) in {0o600, 0o700}


def main() -> int:
    selected = port()
    base = f"http://127.0.0.1:{selected}"
    with tempfile.TemporaryDirectory(prefix="oc-single-facade-bootstrap-") as directory:
        temp = Path(directory)
        home, project, binary = temp / "home", temp / "project", temp / "bin"
        platform, storage = temp / "platform", temp / "storage"
        home.mkdir(); project.mkdir(); binary.mkdir(); platform.mkdir(); storage.mkdir()
        fake = binary / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            "[ \"${1:-}\" = plugin ] && [ \"${2:-}\" = validate ] && exit 0\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        isolated_path = str(binary) + os.pathsep + "/usr/bin:/bin"

        with patch.dict(os.environ, {"OC_PLATFORM_ROOT": str(platform)}, clear=False):
            users.ensure_owner("owner-bootstrap", plain=PASSWORD)

        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(ROOT), str(ROOT.parent / "Contexture"))),
            "OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": str(selected),
            "OC_APP_PUBLIC_URL": base,
            "OC_APP_AUTH_ISSUER": base, "OC_APP_AUTH_RESOURCE": base + "/mcp",
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_PLATFORM_ROOT": str(platform), "OC_STORAGE_ROOT": str(storage),
            "OC_APP_ALLOWED_HOSTS": f"127.0.0.1:{selected}",
        }
        environment.pop("OC_APP_TOKEN_VERIFIER", None)
        server = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=ROOT,
            env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(160):
                try:
                    urllib.request.urlopen(base + "/health/live", timeout=1).read()
                    break
                except OSError:
                    if server.poll() is not None:
                        raise AssertionError(server.stderr.read())
                    time.sleep(0.1)
            else:
                raise AssertionError("OC App did not start")

            client_env = {
                **os.environ,
                "HOME": str(home),
                "PATH": isolated_path,
                "OC_USER": "owner-bootstrap", "OC_PASSWORD": PASSWORD,
                "OC_HAND": "cc", "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            }
            for name in ("OC_TOKEN", "OC_ACCOUNT_TOKEN", "OC_APP_BASE_URL", "OC_CLIENT_HOME"):
                client_env.pop(name, None)
            bootstrap = subprocess.run(
                ["bash", "-c", f"curl -fsSL {base}/v1/bootstrap/oc | bash"],
                cwd=project, env=client_env, text=True, capture_output=True, timeout=60,
            )
            assert bootstrap.returncode == 0, bootstrap.stderr + bootstrap.stdout
            assert "以后只需在 Agent 内使用" in bootstrap.stdout

            launcher = home / ".local" / "bin" / "oc"
            client = home / ".oc" / "client"
            plugin = home / ".claude" / "skills" / "one-creator"
            assert launcher.is_file() and (client / "lib" / "distribution" / "client").is_dir()
            assert (client / "app-base-url").read_text().strip() == base
            targets = json.loads((client / "targets.json").read_text())
            assert targets == ["claude-code"], targets
            assert json.loads((client / "desired.json").read_text())["components"] == {
                "activity": "present", "omnigent-host": "absent", "runner": "present",
            }
            assert (client / "machine-ref").read_text().startswith("machine://")
            for path in (
                client, client / "credentials", client / "credentials" / "client-device",
                client / "credentials" / "hands" / "claude-code",
                client / "credentials" / "activity", client / "credentials" / "index.json",
                client / "principal-ref", client / "machine-ref", client / "targets.json",
                client / "desired.json",
                client / "installations" / "client.json",
                client / "installations" / "claude-code" / "user.json",
                client / "installations" / "activity" / "user.json",
                client / "installations" / "runner" / "user.json",
            ):
                assert path.exists() and private(path), f"Client state is not private: {path}"
            assert (client / "principal-ref").read_text().strip() == "principal://owner-bootstrap"
            assert not (project / ".oc" / "project").exists(), "bootstrap must never invent a Project"
            assert not (project / ".oc" / "project.json").exists()
            assert not (client / "credentials" / "account-session").exists()
            assert not (client / "credentials" / "access-token").exists()
            assert json.loads((client / "components" / "activity" / "config.json").read_text())["presence_enabled"] is True
            runner_config = (home / ".oc" / "runner.yaml").read_text()
            assert "enabled: false" in runner_config

            config = json.loads((plugin / ".mcp.json").read_text())
            oc_mcp = config["mcpServers"]["oc-app"]
            assert oc_mcp == {"command": "oc", "args": [
                "mcp", "proxy", "--hand", "claude-code"]}

            # Simulate the Agent's MCP process after bootstrap. No endpoint,
            # token, account password, or OC CLI invocation is supplied.
            agent_env = {
                **os.environ, "HOME": str(home),
                "PATH": isolated_path,
                "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            }
            for name in (
                "OC_TOKEN", "OC_ACCOUNT_TOKEN", "OC_APP_BASE_URL", "OC_CLIENT_HOME",
                "OC_USER", "OC_PASSWORD", "OC_HAND",
            ):
                agent_env.pop(name, None)
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-03-26", "capabilities": {},
                    "clientInfo": {"name": "bootstrap-e2e", "version": "1"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "prompts/list", "params": {}},
            ]
            agent = subprocess.run(
                [str(launcher), *oc_mcp["args"]], cwd=project, env=agent_env,
                input="".join(json.dumps(row) + "\n" for row in messages),
                text=True, capture_output=True, timeout=30,
            )
            assert agent.returncode == 0, agent.stderr
            replies = [json.loads(line) for line in agent.stdout.splitlines()]
            assert [reply["id"] for reply in replies] == [1, 2]
            prompts = json.dumps(replies[1], ensure_ascii=False)
            assert all(f'"name": "{name}"' in prompts for name in ("oc", "runner", "project", "adopt"))

            # sync is an Agent-internal protocol primitive. Stored Client state
            # is sufficient; this test deliberately injects no OC environment.
            synced = subprocess.run(
                [str(launcher), "sync"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=60,
            )
            assert synced.returncode == 0 and "noop" in synced.stdout, synced.stderr + synced.stdout
            retired = subprocess.run(
                [str(launcher), "join", "forbidden"], cwd=project, env=agent_env,
                text=True, capture_output=True,
            )
            assert retired.returncode != 0 and not (project / ".oc").exists()
            diagnosed = subprocess.run(
                [str(launcher), "doctor"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=30,
            )
            assert diagnosed.returncode == 0
            assert "component activity:✓ present" in diagnosed.stdout
            assert "component runner:✓ present" in diagnosed.stdout
            preview = subprocess.run(
                [str(launcher), "leave", "--all"], cwd=project, env=agent_env,
                text=True, capture_output=True,
            )
            assert preview.returncode == 0 and "dry-run" in preview.stdout
            assert plugin.exists() and (home / ".oc" / "runner" / "oc_runner.py").exists()
            leave = subprocess.run(
                [str(launcher), "leave", "--all", "--yes"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=60,
            )
            assert leave.returncode == 0, leave.stderr + leave.stdout
            assert not plugin.exists()
            assert not (home / ".oc" / "runner" / "oc_runner.py").exists()
            assert not (home / ".oc" / "runner.yaml").exists()
            assert not (client / "components" / "activity").exists()
            assert not (client / "lib" / "distribution" / "client").exists()
            assert not (client / "credentials" / "client-device").exists()
            assert (client / "checkpoints" / "adoption").is_dir()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill(); server.wait(timeout=5)
            if server.stderr is not None:
                server.stderr.close()
    print("Distribution bootstrap: one curl, private Client state, Agent-only MCP journey pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
