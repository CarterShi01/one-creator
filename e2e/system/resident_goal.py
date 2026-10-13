#!/usr/bin/env python3
"""Execute one Founder-approved Goal write through OC's authenticated MCP edge."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import uuid

from oc_app.platform.connectors.oc_app_client import invoke


SLUG = "founder-approved-goal"
TITLE = "Founder 批准的 Goal"
WHY = "验证 Agent 起草的 Goal 只有在 Founder 明确批准后才写入 Authority。"
HORIZON = "2099-Q4"
SUCCESS = ["批准回执与 Goal Authority 事实都能在 Cockpit 中复核。"]
_RUN_ID = re.compile(r"^run_resident_[0-9]+$")


async def run(app: str, run_id: str) -> dict:
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("invalid Resident run id")
    request_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"oc-e2e:{run_id}:goal"))
    arguments = {
        "slug": SLUG,
        "title": TITLE,
        "area": "quality",
        "why": WHY,
        "horizon": HORIZON,
        "success": SUCCESS,
        "request_id": request_id,
    }
    result = await invoke("goal/upsert-goal", arguments, url=app)
    replay = await invoke("goal/upsert-goal", arguments, url=app)
    if not result["created"] or not replay["deduped"] or replay["revision"] != result["revision"]:
        raise RuntimeError("Goal request-id retry did not resolve to the original revision")
    return {
        "ref": f"goal://{result['slug']}",
        "slug": result["slug"],
        "area": result["area"],
        "status": result["status"],
        "revision": result["revision"],
        "created": result["created"],
        "deduped_retry": replay["deduped"],
        "request_id": request_id,
        "approval_ref": f"receipt://resident/{run_id}/approval_goal_1",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.app, args.run_id)), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
