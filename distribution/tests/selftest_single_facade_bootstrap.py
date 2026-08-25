#!/usr/bin/env python3
"""A repo-less machine joins through one OC App URL before MCP exists locally."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    selected = port()
    base = f"http://127.0.0.1:{selected}"
    token = "bootstrap-machine"
    with tempfile.TemporaryDirectory(prefix="oc-single-facade-bootstrap-") as directory:
        temp = Path(directory)
        home, project, binary = temp / "home", temp / "project", temp / "bin"
        home.mkdir(); project.mkdir(); binary.mkdir()
        fake = binary / "claude"
        fake.write_text("#!/usr/bin/env bash\n[ \"${1:-}\" = plugin ] && [ \"${2:-}\" = validate ] && exit 0\nexit 0\n")
        fake.chmod(0o755)
        environment = {
            **os.environ,
            "OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": str(selected),
            "OC_APP_PUBLIC_URL": base,
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
            "OC_APP_TOKENS_JSON": json.dumps({token: {
                "subject": "bootstrap-machine", "scopes": ["distribution:read"],
            }}),
            "OC_APP_AUTH_ISSUER": base, "OC_APP_AUTH_RESOURCE": base + "/mcp",
            "OC_APP_ALLOWED_HOSTS": f"127.0.0.1:{selected}",
        }
        server = subprocess.Popen([sys.executable, "-m", "oc_app.hosts.service.main"], cwd=ROOT,
                                  env=environment, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(80):
                try:
                    launcher = urllib.request.urlopen(base + "/v1/bootstrap/oc", timeout=1).read()
                    break
                except OSError:
                    if server.poll() is not None:
                        raise AssertionError(server.stderr.read())
                    time.sleep(0.1)
            else:
                raise AssertionError("OC App did not start")
            cli = binary / "oc"
            cli.write_bytes(launcher); cli.chmod(0o755)
            assert not (home / ".claude" / "skills" / "one-creator" / ".mcp.json").exists()
            client_env = {
                **os.environ, "HOME": str(home), "PATH": str(binary) + os.pathsep + os.environ["PATH"],
                "OC_HAND": "cc", "OC_TOKEN": token, "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            }
            joined = subprocess.run([str(cli), "join", "fresh-project"], cwd=project,
                                    env=client_env, text=True, capture_output=True)
            assert joined.returncode == 0, joined.stderr + joined.stdout
            assert (project / ".oc" / "project").read_text().strip() == "fresh-project"
            config = json.loads((home / ".claude" / "skills" / "one-creator" / ".mcp.json").read_text())
            assert config["mcpServers"]["oc-app"]["url"] == "${OC_APP_BASE_URL}/mcp"
            state = json.loads((home / ".oc" / "installations" / "claude-code" / "user.json").read_text())
            assert state["native_status"] == "validated"
            synced = subprocess.run([str(cli), "sync"], cwd=project, env=client_env,
                                    text=True, capture_output=True)
            assert synced.returncode == 0 and "noop" in synced.stdout, synced.stderr + synced.stdout
        finally:
            server.terminate(); server.wait(timeout=5)
    print("Distribution single-facade bootstrap: fresh pre-MCP join and sync no-op pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
