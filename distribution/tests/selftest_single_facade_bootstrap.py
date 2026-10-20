#!/usr/bin/env python3
"""One curl bootstrap; every later human-facing action stays inside the Agent."""

from __future__ import annotations

import json
import os
import shutil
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
        from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
        from storage.api import StorageCatalog
        from oc_app.tests.account_sql_fixture import account_store, bind
        database = StorageCatalog(storage_root=storage).location('oc.object-db').path
        store = account_store(database)
        catalog, runtime = configure_storage(storage_root=storage)
        activate_sql_storage(
            catalog=catalog, runtime=runtime, mode="fresh",
            source_digest="single-facade-bootstrap-test",
        )
        writer = store.factory.connect()
        fake = binary / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            "[ \"${1:-}\" = plugin ] && [ \"${2:-}\" = validate ] && exit 0\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        curl = shutil.which("curl")
        assert curl is not None
        isolated_path = os.pathsep.join((str(binary), str(Path(curl).parent), "/usr/bin", "/bin"))

        with bind(store):
            users.ensure_owner("owner-bootstrap", plain=PASSWORD)
        from oc_app.bootstrap.authorization_cutover import execute_authorization_cutover
        cutover = execute_authorization_cutover(
            "plan", database=str(database), tenant_id="oc",
        )
        assert cutover["status"] == "planned", cutover
        applied = execute_authorization_cutover(
            "apply", database=str(database), tenant_id="oc",
            approved_digest=cutover["approved_digest"],
        )
        assert applied["status"] == "active", applied

        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(ROOT), os.environ.get("PYTHONPATH", ""))),
            "OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": str(selected),
            "OC_APP_PUBLIC_URL": base,
            "OC_APP_AUTH_ISSUER": base, "OC_APP_AUTH_RESOURCE": base + "/mcp",
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_TENANT_ID": "oc",
            "OC_PLATFORM_ROOT": str(platform), "OC_STORAGE_ROOT": str(storage),
            "OC_APP_ALLOWED_HOSTS": f"127.0.0.1:{selected}",
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": "http://127.0.0.1:1",
            "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
            "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
            "OC_OPENVIKING_COORDINATION_DIR": str(storage / "openviking-coordination"),
            "OC_DESK_OWNER": "founder",
        }
        environment.pop("OC_APP_TOKEN_VERIFIER", None)
        server = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=ROOT,
            env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        try:
            # Contexture cold compilation can cross 16 seconds when frontend
            # verification is active on the same workstation.
            deadline = time.monotonic() + float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "40"))
            while time.monotonic() < deadline:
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
                "CODEX_HOME": str(home / ".codex"),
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
            assert "当前机器已接入 OC" in bootstrap.stdout, bootstrap.stderr + bootstrap.stdout

            launcher = home / ".local" / "bin" / "oc"
            client = home / ".oc" / "client"
            plugin = home / ".claude" / "skills" / "one-creator"
            assert launcher.is_file() and (client / "lib" / "distribution" / "client").is_dir()
            assert (client / "app-base-url").read_text().strip() == base
            targets = json.loads((client / "targets.json").read_text())
            assert targets == ["claude-code"], targets
            desired_components = json.loads((client / "desired.json").read_text())["components"]
            assert desired_components == {"omnigent-host": "absent"}, desired_components
            assert (client / "machine-ref").read_text().startswith("machine://")
            for path in (
                client, client / "credentials", client / "credentials" / "client-device",
                client / "credentials" / "hands" / "claude-code",
                client / "credentials" / "index.json",
                client / "principal-ref", client / "machine-ref", client / "targets.json",
                client / "desired.json",
                client / "installations" / "client.json",
                client / "installations" / "claude-code" / "user.json",
            ):
                assert path.exists() and private(path), f"Client state is not private: {path}"
            assert (client / "principal-ref").read_text().strip() == "principal://owner-bootstrap"
            assert not (project / ".oc" / "project").exists(), "bootstrap must never invent a Project"
            assert not (project / ".oc" / "project.json").exists()
            assert not (client / "credentials" / "account-session").exists()
            assert not (client / "credentials" / "access-token").exists()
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
            assert all(f'"name": "{name}"' in prompts for name in ("oc", "project", "adopt"))

            # sync is an Agent-internal protocol primitive. Stored Client state
            # is sufficient; this test deliberately injects no OC environment.
            synced = subprocess.run(
                [str(launcher), "sync"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=60,
            )
            assert synced.returncode == 0 and "noop" in synced.stdout, synced.stderr + synced.stdout
            # An already-enrolled native Claude install can add Copilot's generic
            # Hand without a second bootstrap, token rotation, or mode switch.
            preserved = {name: (client / name).read_bytes() for name in (
                "credentials/client-device", "credentials/hands/claude-code",
                "hand-adapter-mode", "principal-ref", "machine-ref", "desired.json",
            )}
            prior_index = json.loads((client / "credentials/index.json").read_text())
            for _ in range(2):
                registered = subprocess.run(
                    [str(launcher), "mcp", "register"], cwd=project, env=agent_env,
                    text=True, capture_output=True, timeout=30,
                )
                assert registered.returncode == 0, registered.stderr
                declaration = json.loads(registered.stdout)
                assert declaration["transport"]["args"] == ["mcp", "proxy", "--hand", "mcp"]
            for name, original in preserved.items():
                assert (client / name).read_bytes() == original, name
            current_index = json.loads((client / "credentials/index.json").read_text())
            assert all(current_index["credentials"][key] == value
                       for key, value in prior_index["credentials"].items())
            assert json.loads((client / "targets.json").read_text()) == ["claude-code", "mcp"]
            generic_agent = subprocess.run(
                [str(launcher), *declaration["transport"]["args"]], cwd=project, env=agent_env,
                input="".join(json.dumps(row) + "\n" for row in messages),
                text=True, capture_output=True, timeout=30,
            )
            assert generic_agent.returncode == 0, generic_agent.stderr
            assert all("result" in json.loads(line) for line in generic_agent.stdout.splitlines())
            synced = subprocess.run(
                [str(launcher), "sync"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=60,
            )
            assert synced.returncode == 0, synced.stderr + synced.stdout
            assert "mcp Hand adapter 由宿主平台层完成" in synced.stdout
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
            preview = subprocess.run(
                [str(launcher), "leave", "--all"], cwd=project, env=agent_env,
                text=True, capture_output=True,
            )
            assert preview.returncode == 0 and "dry-run" in preview.stdout
            assert plugin.exists()
            leave = subprocess.run(
                [str(launcher), "leave", "--all", "--yes"], cwd=project, env=agent_env,
                text=True, capture_output=True, timeout=60,
            )
            assert leave.returncode == 0, leave.stderr + leave.stdout
            assert not plugin.exists()
            assert not (client / "lib" / "distribution" / "client").exists()
            assert not (client / "credentials" / "client-device").exists()
            assert (client / "checkpoints" / "adoption").is_dir()

            # Primitive no-Task machine: no Claude/Codex MCP target (e.g. Pi only).
            # Install still completes private Client state and can be repeated
            # without resetting an explicitly connected Host's desired state.
            native_home = temp / "native-home"
            native_home.mkdir()
            native_bin = temp / "native-bin"
            native_bin.mkdir()
            # CI may have a real /usr/bin/claude; isolate discovery without
            # modifying or executing any installed coding agent.
            for tool in Path("/usr/bin").iterdir():
                if tool.name not in {"claude", "codex", "pi"} and tool.is_file():
                    (native_bin / tool.name).symlink_to(tool)
            if not (native_bin / "curl").exists():
                (native_bin / "curl").symlink_to(curl)
            (native_bin / "pi").symlink_to("/usr/bin/true")
            native_env = {**client_env, "HOME": str(native_home), "PATH": str(native_bin),
                          "CODEX_HOME": str(native_home / ".codex"),
                          "CLAUDE_CONFIG_DIR": str(native_home / ".claude")}
            native = subprocess.run(
                ["bash", "-c", f"curl -fsSL {base}/v1/bootstrap/oc | bash"],
                cwd=project, env=native_env, text=True, capture_output=True, timeout=60,
            )
            assert native.returncode == 0, native.stderr + native.stdout
            native_client = native_home / ".oc" / "client"
            assert json.loads((native_client / "targets.json").read_text()) == []
            assert private(native_client / "credentials" / "index.json")
            assert not (project / ".oc").exists()
            desired_path = native_client / "desired.json"
            desired = json.loads(desired_path.read_text())
            desired["components"]["omnigent-host"] = "present"
            desired_path.write_text(json.dumps(desired))
            repeated = subprocess.run(
                [str(native_home / ".local" / "bin" / "oc"), "bootstrap"],
                cwd=project, env=native_env, text=True, capture_output=True, timeout=60,
            )
            assert repeated.returncode == 0, repeated.stderr + repeated.stdout
            assert json.loads(desired_path.read_text())["components"]["omnigent-host"] == "present"

            # Windows VS Code Claude keeps the Client and credential in WSL,
            # while its PowerShell facade owns the Windows-side MCP registry.
            # The WSL half therefore needs no Claude binary. The Windows host
            # adapter is deferred without narrowing the shared Client API.
            windows_home = temp / "windows-wsl-home"
            windows_home.mkdir()
            windows_env = {
                **native_env,
                "HOME": str(windows_home),
                "CLAUDE_CONFIG_DIR": str(windows_home / ".claude"),
            }
            windows = subprocess.run(
                ["bash", "-c", f"curl -fsSL {base}/v1/bootstrap/oc | "
                 "bash -s -- --agent claude --defer-hand-adapter"],
                cwd=project, env=windows_env, text=True, capture_output=True, timeout=60,
            )
            assert windows.returncode == 0, windows.stderr + windows.stdout
            windows_client = windows_home / ".oc" / "client"
            assert json.loads((windows_client / "targets.json").read_text()) == ["claude-code"]
            assert (windows_client / "lib" / "distribution" / "client" / "mcp_bridge.py").is_file()
            assert (windows_client / "credentials" / "hands" / "claude-code").is_file()
            assert not (windows_home / ".claude" / "skills" / "one-creator").exists()
            assert "平台 adapter" in windows.stdout
            assert (windows_client / "hand-adapter-mode").read_text().strip() == "external"
            windows_oc = windows_home / ".local" / "bin" / "oc"
            windows_sync = subprocess.run(
                [str(windows_oc), "sync"], cwd=project, env=windows_env,
                text=True, capture_output=True, timeout=60,
            )
            assert windows_sync.returncode == 0, windows_sync.stderr + windows_sync.stdout
            assert "Hand adapter 由宿主平台层完成" in windows_sync.stdout
            windows_doctor = subprocess.run(
                [str(windows_oc), "doctor"], cwd=project, env=windows_env,
                text=True, capture_output=True, timeout=30,
            )
            assert windows_doctor.returncode == 0, windows_doctor.stderr + windows_doctor.stdout
            assert "装备 release:宿主平台 adapter 管理" in windows_doctor.stdout
            windows_agent = subprocess.run(
                [str(windows_oc), "agent", "claude", "--help"], cwd=project,
                env=windows_env, text=True, capture_output=True,
            )
            assert windows_agent.returncode == 0
            assert "受 OC 管理的 claude Session" in windows_agent.stdout
            windows_leave = subprocess.run(
                [str(windows_oc), "leave", "--hand", "cc"], cwd=project,
                env=windows_env, text=True, capture_output=True,
            )
            assert windows_leave.returncode == 0
            assert "host-managed claude-code adapter" in windows_leave.stdout

            # Any other stdio MCP host follows the same core enrollment and
            # receives a neutral registration contract for its thin adapter.
            generic_home = temp / "generic-mcp-home"
            generic_home.mkdir()
            generic_env = {**native_env, "HOME": str(generic_home), "OC_HAND": ""}
            generic = subprocess.run(
                ["bash", "-c", f"curl -fsSL {base}/v1/bootstrap/oc | "
                 "bash -s -- --agent mcp --defer-hand-adapter"],
                cwd=project, env=generic_env, text=True, capture_output=True, timeout=60,
            )
            assert generic.returncode == 0, generic.stderr + generic.stdout
            generic_client = generic_home / ".oc" / "client"
            assert json.loads((generic_client / "targets.json").read_text()) == ["mcp"]
            assert (generic_client / "credentials" / "hands" / "mcp").is_file()
            registration = json.loads((generic_client / "mcp-registration.json").read_text())
            assert registration["schema"] == "oc.host-mcp-registration/1"
            assert registration["transport"] == {
                "type": "stdio",
                "command": str(generic_home / ".local" / "bin" / "oc"),
                "args": ["mcp", "proxy", "--hand", "mcp"],
            }
            generic_agent = subprocess.run(
                [registration["transport"]["command"], *registration["transport"]["args"]],
                cwd=project, env=generic_env,
                input="".join(json.dumps(row) + "\n" for row in messages),
                text=True, capture_output=True, timeout=30,
            )
            assert generic_agent.returncode == 0, generic_agent.stderr
            replies = [json.loads(line) for line in generic_agent.stdout.splitlines()]
            assert [reply["id"] for reply in replies] == [1, 2], replies
            assert all("result" in reply for reply in replies), replies
            generic_doctor = subprocess.run(
                [str(generic_home / ".local" / "bin" / "oc"), "doctor"],
                cwd=project, env=generic_env, text=True, capture_output=True, timeout=30,
            )
            assert generic_doctor.returncode == 0, generic_doctor.stderr + generic_doctor.stdout
            assert "Agent:mcp" in generic_doctor.stdout

            # Normal user path: the native Agent starts a device request and a
            # logged-in browser approves it. No Account password or long-lived
            # token is present in the Agent process.
            device_home = temp / "device-home"
            device_home.mkdir()
            device_env = {
                **native_env,
                "HOME": str(device_home),
                "OC_HAND": "",
            }
            for name in ("OC_USER", "OC_PASSWORD", "OC_ACCOUNT_TOKEN", "OC_TOKEN"):
                device_env.pop(name, None)
            device_start = subprocess.run(
                ["bash", "-c", f"curl -fsSL {base}/v1/bootstrap/oc | bash -s -- --agent pi --runtime https://runtime.example.test"],
                cwd=project, env=device_env, text=True, capture_output=True, timeout=60,
            )
            assert device_start.returncode == 0, device_start.stderr + device_start.stdout
            assert "oc join <验证码>" in device_start.stdout
            deadline = time.monotonic() + 15
            pending = None
            while time.monotonic() < deadline:
                candidates = [
                    row for row in store.rows("oc_account_device")
                    if not row.get("approved_by")
                ]
                if candidates:
                    pending = candidates[-1]
                    break
                time.sleep(0.1)
            assert pending is not None, "native Agent did not start a device authorization"
            login_request = urllib.request.Request(
                base + "/v1/account/authenticate",
                data=json.dumps({
                    "user_id": "owner-bootstrap", "password": PASSWORD,
                }).encode(),
                headers={"Content-Type": "application/json"},
            )
            account_token = json.loads(
                urllib.request.urlopen(login_request, timeout=5).read()
            )["session_token"]
            approve_request = urllib.request.Request(
                base + "/v1/account/device-authorizations/" + pending["user_code"],
                method="POST", data=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + account_token,
                },
            )
            approved = json.loads(urllib.request.urlopen(approve_request, timeout=5).read())
            assert approved["state"] == "approved"
            # A Runtime failure after the one-time exchange must be resumable:
            # users must never need a second browser authorization merely
            # because local setup was temporarily incomplete.
            runtime = device_home / ".local" / "bin" / "omnigent"
            runtime.write_text(
                "#!/usr/bin/env bash\n"
                "[ -f \"$HOME/runtime-ready\" ] || exit 42\n"
                "case \"$*\" in\n"
                "  *status*) printf '%s\\n' '{\"daemons\":[{\"server_url\":\"https://runtime.example.test\",\"host_id\":\"host_device_1\",\"process\":\"online\",\"host_status\":\"online\"}]}' ;;\n"
                "  --version) echo 'omnigent test' ;;\n"
                "esac\n",
                encoding="utf-8",
            )
            runtime.chmod(0o755)
            interrupted = subprocess.run(
                [str(device_home / ".local" / "bin" / "oc"), "join", approved["authorization_code"]],
                cwd=project, env=device_env, text=True, capture_output=True, timeout=60,
            )
            assert interrupted.returncode != 0
            pending_link = device_home / ".oc/client/pending-link.json"
            pending_value = json.loads(pending_link.read_text())
            assert pending_value["exchange_complete"] is True
            assert private(pending_link)
            # Resume the account/bootstrap half independently from the Runtime
            # fixture; Runtime linking has its own end-to-end contract test.
            pending_value["runtime_url"] = None
            pending_link.write_text(json.dumps(pending_value))
            pending_link.chmod(0o600)
            joined = subprocess.run(
                [str(device_home / ".local" / "bin" / "oc"), "join", approved["authorization_code"]],
                cwd=project, env=device_env, text=True, capture_output=True, timeout=60,
            )
            assert joined.returncode == 0, joined.stderr + joined.stdout
            assert "继续上次已授权" in joined.stdout
            assert "当前裸 pi 对话不会被扫描或接管" in joined.stdout
            assert (device_home / ".oc/client/credentials/client-device").is_file()
            assert json.loads((device_home / ".oc/client/agent.json").read_text()) == {
                "schema": "oc.client-agent/1", "name": "pi",
            }
            assert not (device_home / ".oc/client/pending-link.json").exists()
            assert not (device_home / ".oc/client/credentials/account-session").exists()
            device_doctor = subprocess.run(
                [str(device_home / ".local" / "bin" / "oc"), "doctor"],
                cwd=project, env=device_env, text=True, capture_output=True, timeout=30,
            )
            assert device_doctor.returncode == 0, device_doctor.stderr + device_doctor.stdout
            assert "Agent:pi" in device_doctor.stdout
            assert "Client 通道可达" in device_doctor.stdout
            assert "无需本机 MCP adapter" in device_doctor.stdout
            device_sync = subprocess.run(
                [str(device_home / ".local" / "bin" / "oc"), "sync"],
                cwd=project, env=device_env, text=True, capture_output=True, timeout=60,
            )
            assert device_sync.returncode == 0, device_sync.stderr + device_sync.stdout
            assert "不需要本机 MCP adapter" in device_sync.stdout
        finally:
            writer.close()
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
