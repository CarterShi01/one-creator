#!/usr/bin/env python3
"""Thin no-agent cron trigger for the native OC App reflux producer."""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys



def _endpoint(value=None):
    base = str(value or __import__("os").environ.get("OC_APP_BASE_URL") or
               "http://oc-app:8932").rstrip("/")
    return base if base.endswith("/mcp") else base + "/mcp"


async def call_oc_app(run_id, url=None):
    """Invoke the fixed native producer through Contexture's write door."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    import httpx2

    headers = {}
    token = __import__("os").environ.get("OC_TOKEN") or __import__("os").environ.get("OC_APP_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    async with httpx2.AsyncClient(headers=headers) as client:
        async with streamable_http_client(_endpoint(url), http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.discover()
                result = await session.call_tool("contexture_invoke", {
                    "ref": "workitem/start-weekly-reflux", "arguments": {"run_id": run_id},
                })
    for item in result.content or []:
        try:
            value = json.loads(getattr(item, "text", ""))
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
    raise RuntimeError("OC App returned no structured reflux result")


def default_run_id(now=None):
    stamp = (now or dt.datetime.now(dt.timezone.utc)).isocalendar()
    return "oc-reflux-reflect-weekly:%04d-W%02d" % (stamp.year, stamp.week)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--oc-app")
    args = parser.parse_args(list(argv or sys.argv[1:]))
    run_id = args.run_id or default_run_id()
    try:
        result = asyncio.run(call_oc_app(run_id, args.oc_app))
        if not result.get("ok"):
            raise RuntimeError(str(result.get("error") or "reflux producer rejected"))
    except Exception as error:  # noqa: BLE001 -- cron needs a visible non-zero failure
        print("reflux trigger failed: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
