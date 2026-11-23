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


def _text(result) -> str:
    return "".join(block.text for block in result.content if getattr(block, "text", None))


def _entries(value) -> list[dict]:
    """Named entries with managed refs anywhere in a discover/open payload."""
    found: list[dict] = []
    if isinstance(value, dict):
        if isinstance(value.get("name"), str) and isinstance(value.get("ref"), str):
            found.append(value)
        for item in value.values():
            found.extend(_entries(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_entries(item))
    return found


# Loaded hosts can widen the per-request budget (default: httpx 5 s).
REQUEST_TIMEOUT = float(os.environ.get("OC_TEST_REQUEST_TIMEOUT", "5"))


async def _resolve(session, path: str) -> str:
    """Walk managed references by name from discover (never a path argument)."""
    names = path.split("/")
    current = json.loads(_text(await session.call_tool("contexture_discover", {})))
    ref = None
    for name in names:
        ref = next((row["ref"] for row in _entries(current) if row["name"] == name), None)
        if ref is None:
            raise AssertionError(f"{path}: {name} is not visible")
        if name != names[-1]:
            current = json.loads(_text(await session.call_tool("contexture_open", {"ref": ref})))
    assert ref is not None
    return ref


async def _who(url: str, token: str) -> dict:
    async with httpx2.AsyncClient(timeout=REQUEST_TIMEOUT, headers={"Authorization": f"Bearer {token}"}) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                ref = await _resolve(session, "account/get-my-account")
                result = await session.call_tool("contexture_invoke_read_only", {"ref": ref, "arguments": {}})
    return json.loads(_text(result))


async def _two_callers(url: str) -> tuple[dict, dict]:
    member, founder = await asyncio.gather(_who(url, "member-token"), _who(url, "founder-token"))
    return member, founder


async def _refs(url: str, token: str, *paths: str) -> list[str]:
    async with httpx2.AsyncClient(timeout=REQUEST_TIMEOUT, headers={"Authorization": f"Bearer {token}"}) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                return [await _resolve(session, path) for path in paths]


async def _selected(url: str, token: str, selection: str, outside_ref: str) -> tuple[list[str], bool]:
    """Roots visible under a Contexture-Select header, and whether an outside ref is refused."""
    headers = {"Authorization": f"Bearer {token}", "Contexture-Select": selection}
    async with httpx2.AsyncClient(timeout=REQUEST_TIMEOUT, headers=headers) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                discovered = json.loads(_text(await session.call_tool("contexture_discover", {})))
                refused = await session.call_tool("contexture_open", {"ref": outside_ref})
    roots = sorted({row["name"] for row in _entries(discovered)})
    return roots, bool(refused.is_error and "permission_denied" in _text(refused))


async def _surface(url: str, token: str, selection: str | None, outside_ref: str) -> tuple[set[str], bool]:
    """Names a caller's discover shows, and whether opening an outside ref is refused."""
    headers = {"Authorization": f"Bearer {token}",
               **({"Contexture-Select": selection} if selection else {})}
    async with httpx2.AsyncClient(timeout=REQUEST_TIMEOUT, headers=headers) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                discovered = json.loads(_text(await session.call_tool("contexture_discover", {})))
                refused = await session.call_tool("contexture_open", {"ref": outside_ref})
    return ({row["name"] for row in _entries(discovered)},
            bool(refused.is_error and "permission_denied" in _text(refused)))


async def _resource(url: str, token: str, uri: str) -> dict:
    async with httpx2.AsyncClient(timeout=REQUEST_TIMEOUT, headers={"Authorization": f"Bearer {token}"}) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.read_resource(uri)
    return json.loads("".join(getattr(block, "text", "") for block in result.contents))


def check() -> None:
    from oc_app.bootstrap.authentication import ROUTER_SURFACE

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
                "message-token": {
                    "subject": "external-message-agent", "scopes": ["oc:mcp"],
                    "claims": {
                        "credential_kind": "hand",
                        "contexture_select": ["automation"],
                    },
                },
                # The claim RouterCeilingVerifier adds to the connection holding the seat.
                "router-token": {
                    "subject": "founder", "scopes": ["oc:mcp"],
                    "claims": {"credential_kind": "hand",
                               "contexture_select": list(ROUTER_SURFACE)},
                },
                # Issued before the module consolidation: names the old roots.
                "legacy-token": {
                    "subject": "founder", "scopes": ["oc:mcp"],
                    "claims": {"credential_kind": "hand",
                               "contexture_select": ["information", "audit"]},
                },
            }),
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
            "OC_CONTENT_PROVIDER": "local",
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
            deadline = time.monotonic() + float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "60"))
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
            # Managed wire: references come from discover; Contexture-Select only
            # attenuates, and the token's contexture_select claim stays the ceiling.
            project_ref, architect_ref = asyncio.run(_refs(url, "founder-token", "project", "team/architect"))
            roots, refused = asyncio.run(_selected(url, "founder-token", "team", project_ref))
            assert "team" in roots and "project" not in roots, roots
            assert refused
            roots, sibling_refused = asyncio.run(_selected(url, "message-token", "automation,team", architect_ref))
            assert "automation" in roots and "team" not in roots, roots
            assert sibling_refused
            # The router sees exactly its three paths of `automation`, never the
            # outside events or Agent reports beside them (ADR 0169).
            sources_ref, reports_ref = asyncio.run(_refs(
                url, "founder-token", "automation/sources", "automation/reports"))
            names, sources_refused = asyncio.run(_surface(url, "router-token", None, sources_ref))
            assert {"inbox", "router", "review"} <= names, names
            assert not names & {"sources", "reports", "personal-assistant", "project", "team"}, names
            assert sources_refused
            # Old root names in an issued claim or a request header resolve to the new paths.
            names, reports_refused = asyncio.run(_surface(url, "legacy-token", None, reports_ref))
            assert "sources" in names and not names & {"reports", "inbox", "router", "project"}, names
            assert reports_refused
            names, sources_refused = asyncio.run(_surface(url, "founder-token", "resident", sources_ref))
            assert "reports" in names and "sources" not in names, names
            assert sources_refused
            manifest = asyncio.run(_resource(url, "founder-token", "resident://manifest"))
            assert "providers" in manifest, manifest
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
