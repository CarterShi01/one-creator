"""Small async client for invoking logical OC App operations through Contexture."""
from __future__ import annotations

import json
import os


def endpoint(value: str | None = None) -> str:
    base = str(value or os.environ.get("OC_APP_BASE_URL") or "http://oc-app:8932").rstrip("/")
    return base if base.endswith("/mcp") else base + "/mcp"


def _payload(result) -> dict:
    if bool(getattr(result, "isError", False) or getattr(result, "is_error", False)):
        detail = "".join(str(getattr(item, "text", "")) for item in result.content)
        raise RuntimeError(detail or "OC App operation failed")
    structured = (getattr(result, "structuredContent", None)
                  or getattr(result, "structured_content", None))
    if isinstance(structured, dict):
        return structured
    for item in getattr(result, "content", []) or []:
        try:
            value = json.loads(str(getattr(item, "text", "")))
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
    raise RuntimeError("OC App returned no structured result")


async def invoke(ref: str, arguments: dict | None = None, url: str | None = None,
                 *, read_only: bool = False) -> dict:
    """Invoke one stable Contexture ref through its fixed MCP gateway tool."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    import httpx2

    headers = {}
    token = os.environ.get("OC_TOKEN") or os.environ.get("OC_APP_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    async with httpx2.AsyncClient(headers=headers, timeout=120.0) as client:
        async with streamable_http_client(endpoint(url), http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.call_tool(
                    "contexture_invoke_read_only" if read_only else "contexture_invoke",
                    {"ref": ref, "arguments": dict(arguments or {})},
                )
    return _payload(result)
