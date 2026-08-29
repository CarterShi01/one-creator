"""Exercise the OC App's native authenticated MCP listener as a real process."""
from __future__ import annotations

import asyncio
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

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


REPO = Path(__file__).resolve().parents[2]


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _status(url: str, token: str | None) -> int | None:
    request = urllib.request.Request(
        url, data=b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                 **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return int(response.status)
    except urllib.error.HTTPError as error:
        return int(error.code)
    except urllib.error.URLError:
        return None


async def _who(url: str, token: str) -> dict:
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.discover()
                result = await session.call_tool(
                    "contexture_invoke_read_only", {"ref": "account/get-my-account"}
                )
    text = "".join(block.text for block in result.content if getattr(block, "text", None))
    return json.loads(text)


async def _two_callers(url: str) -> tuple[dict, dict]:
    member, founder = await asyncio.gather(_who(url, "member-token"), _who(url, "founder-token"))
    return member, founder


def check() -> None:
    port = _port()
    url = f"http://127.0.0.1:{port}/mcp"
    with tempfile.TemporaryDirectory(prefix="oc-app-http-") as directory:
        environment = dict(os.environ)
        environment.update({
            "PYTHONPATH": os.pathsep.join((str(REPO), str(REPO.parent / "Contexture"), environment.get("PYTHONPATH", ""))),
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(port),
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
            "OC_APP_AUTH_ISSUER": "https://issuer.test",
            "OC_APP_AUTH_RESOURCE": url,
            "OC_APP_TOKENS_JSON": json.dumps({
                "member-token": {
                    "subject": "member", "scopes": ["oc:mcp"],
                    "claims": {"projects": ["alpha"], "credential_kind": "hand"},
                },
                "founder-token": {
                    "subject": "founder", "scopes": ["oc:founder", "oc:mcp"],
                    "claims": {"credential_kind": "hand"},
                },
            }),
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
        })
        process = subprocess.Popen([sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=environment,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(f"OC App exited during startup: {process.stderr.read()}")
                if _status(url, None) == 401:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("OC App did not expose an authenticated MCP listener")
            assert _status(url, None) == 401
            assert _status(url, "forged") == 401
            member, founder = asyncio.run(_two_callers(url))
            assert member["principal"] == "member" and not member["ok"]
            assert founder["principal"] == "founder" and not founder["ok"]
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
            if process.stderr is not None:
                process.stderr.close()


def main() -> int:
    check()
    print("oc_app runtime HTTP: authentication and concurrent request principals pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
