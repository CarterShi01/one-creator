"""Worker host that turns sanitized Idea Factory top-3 into one WorkItem."""

import asyncio
import os
import sys
import uuid

from oc_app.bootstrap.operations import build_idea_top3_draft

async def fetch_top3(url=None):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    endpoint = url or os.environ.get("OC_GW_URL") or "http://oc-agentgateway:3000/cto"
    async with streamable_http_client(endpoint) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("idea_factory_top3", {})
    text = "".join(getattr(part, "text", "") for part in result.content).strip()
    if not text:
        raise RuntimeError("idea_factory_top3 returned no content")
    return text


def create(payload, *, workitems=None):
    """In-process seam for deterministic tests; production uses ``create_remote``."""
    if workitems is None:
        raise ValueError("the in-process test seam requires a WorkItem repository")
    trigger_id, draft = build_idea_top3_draft()(payload)
    request_id = str(uuid.uuid5(uuid.NAMESPACE_URL, trigger_id))
    result = workitems.create_with_root(draft, "principal://founder", request_id)
    root = result["workitem"]["runtime"]["root_card_ref"].rsplit("/", 1)[1]
    return {"workitem": result["workitem"], "root": root, "deduped": result["deduped"],
            "request_id": request_id}


async def create_remote(payload, url=None):
    """Hermes trigger path: OC App remains the WorkItem/Storage writer."""
    from oc_app.platform.connectors.oc_app_client import invoke

    trigger_id, draft = build_idea_top3_draft()(payload)
    request_id = str(uuid.uuid5(uuid.NAMESPACE_URL, trigger_id))
    result = await invoke(
        "workitem/create-workitem", {"request_id": request_id, **draft}, url)
    manifest = result.get("workitem") or result.get("entry") or {}
    if not manifest:
        raise RuntimeError(str(result.get("error") or "create-workitem returned no WorkItem"))
    root_ref = str((manifest.get("runtime") or {}).get("root_card_ref") or "")
    return {"workitem": manifest, "root": root_ref.rsplit("/", 1)[-1],
            "deduped": bool(result.get("deduped")), "request_id": request_id}


def main(argv=None):
    argv = list(argv or sys.argv[1:])
    payload = asyncio.run(fetch_top3())
    if "--dry" in argv:
        print(payload)
        return 0
    result = asyncio.run(create_remote(payload))
    print("created WorkItem %s root %s" % (result["workitem"]["id"], result["root"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
