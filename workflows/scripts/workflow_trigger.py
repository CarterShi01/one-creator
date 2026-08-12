#!/usr/bin/env python3
"""Thin Workflow producer client: trigger Hermes -> Brain-owned WorkItem write."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys


def _endpoint(value=None):
    base = str(value or os.environ.get("OC_BRAIN") or
               "http://brain-mcp-orchestrator:8932").rstrip("/")
    return base if base.endswith("/mcp") else base + "/mcp"


def _payload(result):
    if bool(getattr(result, "isError", False) or getattr(result, "is_error", False)):
        text = "".join(str(getattr(item, "text", "")) for item in result.content)
        raise RuntimeError(text or "Brain MCP tool failed")
    structured = (getattr(result, "structuredContent", None) or
                  getattr(result, "structured_content", None))
    if isinstance(structured, dict):
        return structured
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                value = json.loads(text)
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict):
                return value
    return {}


async def call_brain(tool, arguments, url=None):
    """Call one Brain tool through the same internal MCP boundary."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(_endpoint(url)) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, dict(arguments or {}))
    return _payload(result)


async def trigger(name, run_id, inputs=None, url=None):
    payload = await call_brain("work_workflow_start", {
        "name": name, "run_id": run_id, "inputs": dict(inputs or {}),
    }, url)
    if not payload.get("ok"):
        raise RuntimeError(str(payload.get("error") or "Workflow producer rejected"))
    return payload


def _parse(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--set", action="append", default=[])
    parser.add_argument("--brain")
    args = parser.parse_args(argv)
    inputs = {}
    for item in args.set:
        key, sep, value = item.partition("=")
        if not sep or not key:
            parser.error("--set requires key=value")
        inputs[key] = value
    return args, inputs


def main(argv=None):
    args, inputs = _parse(list(argv or sys.argv[1:]))
    try:
        result = asyncio.run(trigger(args.name, args.run_id, inputs, args.brain))
    except Exception as error:  # noqa: BLE001 -- cron needs a non-zero, human-readable failure
        print("workflow trigger failed: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
