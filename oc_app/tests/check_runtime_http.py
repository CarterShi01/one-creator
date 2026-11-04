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


async def _selected_roots(url: str) -> tuple[str, str, bool]:
    headers = {
        "Authorization": "Bearer founder-token",
        "Contexture-Select": "team",
    }
    async with httpx2.AsyncClient(headers=headers) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                discovered_server = await session.discover()
                discovered = await session.call_tool("contexture_discover", {})
                refused = await session.call_tool(
                    "contexture_open", {"ref": "project"}
                )
    payload = "".join(
        block.text for block in discovered.content if getattr(block, "text", None)
    )
    refusal = "".join(
        block.text for block in refused.content if getattr(block, "text", None)
    )
    return str(discovered_server.instructions), payload, bool(
        refused.is_error and "outside this request's selected surface" in refusal
    )


async def _notebook_ceiling(url: str) -> tuple[bool, bool, bool]:
    """A broad client request is attenuated by the verified Notebook claim."""
    headers = {
        "Authorization": "Bearer notebook-token",
        "Contexture-Select": "notebook,team",
    }
    async with httpx2.AsyncClient(headers=headers) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.discover()
                notebook = await session.call_tool("contexture_open", {"ref": "notebook"})
                editor = await session.call_tool(
                    "contexture_open", {"ref": "team/notebook-editor"}
                )
                architect = await session.call_tool(
                    "contexture_open", {"ref": "team/architect"}
                )
    refusal = "".join(
        block.text for block in architect.content if getattr(block, "text", None)
    )
    return not notebook.is_error, not editor.is_error, bool(
        architect.is_error and "outside this request's selected surface" in refusal
    )


def check() -> None:
    port = _port()
    url = f"http://127.0.0.1:{port}/mcp"
    with tempfile.TemporaryDirectory(prefix="oc-app-http-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        from storage.api import StorageCatalog
        from storage.activation import OBJECT_DB_SCOPE, activate_scope
        catalog = StorageCatalog(storage_root=directory)
        activate_scope(
            OBJECT_DB_SCOPE, mode="fresh", source_digest="runtime-http-test",
            value=catalog,
        )
        runtime = storage_runtime(catalog=catalog)
        runtime.initialize()
        from oc_app.bootstrap.owner_import import initialize_empty
        initialize_empty(dataset="account", factory=runtime.relational)
        environment = dict(os.environ)
        environment.update({
            "PYTHONPATH": os.pathsep.join((
                str(REPO),
                environment.get("PYTHONPATH", ""),
            )),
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
                "notebook-token": {
                    "subject": "notebook-hermes", "scopes": ["oc:mcp"],
                    "claims": {
                        "credential_kind": "hand",
                        "contexture_select": ["notebook", "team/notebook-editor"],
                    },
                },
            }),
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": "http://127.0.0.1:1",
            "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
            "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
            "OC_OPENVIKING_COORDINATION_DIR": str(Path(directory) / "openviking-coordination"),
            # This fixture verifies the generic environment-token transport
            # and its legacy surface-ceiling claims, not Account/AuthZ cutover.
            "OC_AUTHORIZATION_ENFORCED": "0",
            "OC_MCP_LOCALE": "zh-CN",
        })
        process = subprocess.Popen([sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=environment,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            # Compiling the full Role/Publication graph can exceed 20 seconds on
            # cold or mounted WSL workspaces; this remains a bounded startup check.
            deadline = time.monotonic() + 60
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
            instructions, roots, refused = asyncio.run(_selected_roots(url))
            assert "\n- 团队 (team):" in instructions
            assert "(project):" not in instructions
            assert '"name": "team"' in roots and '"name": "project"' not in roots
            assert refused
            notebook, editor, sibling_refused = asyncio.run(_notebook_ceiling(url))
            assert notebook and editor and sibling_refused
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
    print("oc_app runtime HTTP: authentication, principals and token surface ceiling pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
