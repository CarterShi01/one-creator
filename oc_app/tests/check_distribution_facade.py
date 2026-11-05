"""Distribution is private behind OC App's permanent pre-MCP REST facade."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _request(url: str, *, token: str = "", body: dict | None = None):
    headers = {"Host": url.split("//", 1)[1].split("/", 1)[0]}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=5)


def main() -> int:
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    token = "distribution-test-token"
    release = ROOT / "distribution" / ".gen" / "releases" / "claude-code.tar.gz"
    before = release.stat().st_mtime_ns
    with tempfile.TemporaryDirectory() as storage:
        from storage.activation import OBJECT_DB_SCOPE, activate_scope
        from storage.api import StorageCatalog
        catalog = StorageCatalog(storage_root=storage)
        activate_scope(OBJECT_DB_SCOPE, mode="fresh", source_digest="distribution-facade-test",
                       value=catalog)
        from oc_app.bootstrap.storage import storage_runtime
        runtime = storage_runtime(catalog=catalog)
        runtime.initialize()
        from oc_app.bootstrap.owner_import import initialize_empty
        initialize_empty(dataset="account", factory=runtime.relational)
        environment = {
            **os.environ,
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(port),
            "OC_APP_PUBLIC_URL": base,
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
            "OC_APP_TOKENS_JSON": json.dumps({token: {
                "subject": "distribution-test",
                "scopes": ["distribution:read", "distribution:write-receipt"],
            }}),
            "OC_APP_AUTH_ISSUER": base,
            "OC_APP_AUTH_RESOURCE": base + "/mcp",
            "OC_APP_ALLOWED_HOSTS": f"127.0.0.1:{port}",
            "OC_STORAGE_ROOT": storage,
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": "http://127.0.0.1:1",
            "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
            "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
            "OC_OPENVIKING_COORDINATION_DIR": str(Path(storage) / "openviking-coordination"),
            "OC_AUTHORIZATION_ENFORCED": "0",
            "OC_DEVICE_VERIFICATION_URL": "https://oc.enjoyapier.cloud/link",
            "OC_RUNTIME_PUBLIC_URL": "https://studio.enjoyapier.cloud",
        }
        process = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=ROOT, env=environment,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        try:
            # A cold Contexture compilation takes about 15 seconds on the core
            # host and can cross 20 seconds after the preceding release gates.
            # Keep the wait bounded, but do not turn host load into a false red.
            startup_timeout = float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "40"))
            deadline = time.monotonic() + startup_timeout
            while time.monotonic() < deadline:
                try:
                    launcher = _request(base + "/v1/bootstrap/oc").read()
                    break
                except OSError:
                    if process.poll() is not None:
                        raise AssertionError(process.stderr.read())
                    time.sleep(0.1)
            else:
                raise AssertionError(f"OC App did not start within {startup_timeout:g} seconds")
            assert base.encode() in launcher and b"__OC_APP_BASE_URL__" not in launcher
            windows_launcher = _request(base + "/v1/bootstrap/oc.ps1").read()
            assert base.encode() in windows_launcher
            assert b"__OC_APP_BASE_URL__" not in windows_launcher
            assert b"wsl.exe" in windows_launcher
            assert b'$script:DefaultAgent = "mcp"' in windows_launcher
            windows_claude = _request(base + "/v1/bootstrap/oc.ps1?agent=claude").read()
            assert b'$script:DefaultAgent = "claude"' in windows_claude
            assert b"/v1/bootstrap/oc.ps1?agent=claude" in windows_claude
            assert _request(base + "/oc.ps1").read() == windows_launcher
            windows_codex = _request(base + "/v1/bootstrap/oc-codex.ps1").read()
            assert b'$script:DefaultAgent = "codex"' in windows_codex
            assert b'.codex\\config.toml' in windows_codex
            windows_mcp = _request(base + "/v1/bootstrap/oc-mcp.ps1").read()
            assert b'$script:DefaultAgent = "mcp"' in windows_mcp
            assert b'oc.host-mcp-registration/1' in windows_mcp
            setup = _request(base + "/setup").read()
            assert b"--agent pi" in setup and base.encode() in setup
            assert b"--agent codex" in setup and b"config.toml" in setup
            assert b"--agent mcp" in setup and b"mcp-registration.json" in setup
            assert b"oc.ps1" in setup and b"windows-vscode" not in setup
            assert b"https://studio.enjoyapier.cloud" in setup
            # An already admitted Machine must be able to gain resident
            # execution, and that section must pin the Machine it pairs.
            assert b'id="resident"' in setup and b"--machine" in setup
            redirect = _request(base + "/setup-redirect.js").read()
            assert b'"https://oc.enjoyapier.cloud"' in redirect
            assert b'new URL("/setup"' in redirect
            try:
                _request(base + "/v1/distribution/targets/claude-code/manifest")
            except urllib.error.HTTPError as error:
                assert error.code == 401
            else:
                raise AssertionError("manifest was public")
            manifest_bytes = _request(
                base + "/v1/distribution/targets/claude-code/manifest", token=token
            ).read()
            manifest = json.loads(manifest_bytes)
            digest = manifest["tar_digest"]
            artifact = _request(base + "/v1/distribution/artifacts/" + digest, token=token).read()
            assert artifact == release.read_bytes()
            assert "sha256:" + hashlib.sha256(artifact).hexdigest() == digest
            assert _request(base + "/bundle/cc/manifest", token=token).read() == manifest_bytes
            assert _request(base + "/bundle/cc", token=token).read() == artifact
            try:
                _request(base + "/v1/distribution/targets/../../etc/passwd/manifest", token=token)
            except urllib.error.HTTPError as error:
                assert error.code == 404
            else:
                raise AssertionError("path traversal was accepted")
            receipt = json.loads(_request(base + "/v1/distribution/receipts", token=token, body={
                "receipt_id": "facade-test", "target": "claude-code",
                "digest": digest, "outcome": "verified", "evidence_refs": [],
                "context_refs": ["team://construction/ta_123", "team://draft/trd_123"],
            }).read())
            assert receipt["ok"]
            assert receipt["record"]["target_refs"][-2:] == [
                "team://construction/ta_123", "team://draft/trd_123"]
            assert release.stat().st_mtime_ns == before, "request path rebuilt a release"
        finally:
            process.terminate()
            process.wait(timeout=5)
    print("OC App Distribution facade: setup, auth, digest, compatibility, receipt and no-build gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
