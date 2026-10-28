#!/usr/bin/env python3
"""Create one Founder-approved, goal-typed Project through authenticated MCP."""

from __future__ import annotations

import argparse
import asyncio
import json
import re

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
    project = await invoke("project/create-project", {
        "slug": SLUG,
        "title": TITLE,
        "parent": "quality",
        "description": WHY,
        "types": ["goal"],
        "tags": ["state:active"],
    }, url=app)
    resource_ref = f"project://{SLUG}/context/resources/goal.md"
    resource = await invoke("project/resource/write", {
        "project": SLUG,
        "ref": resource_ref,
        "body": (
            f"# {TITLE}\n\n## Why\n\n{WHY}\n\n"
            f"## Horizon\n\n{HORIZON}\n\n## Success\n\n"
            + "\n".join(f"- {item}" for item in SUCCESS) + "\n"
        ),
    }, url=app)
    observed = await invoke(
        "project/get-project", {"slug": SLUG}, url=app, read_only=True,
    )
    if observed.get("types") != ["goal"] or observed.get("tags") != ["state:active"] \
            or observed.get("parent") != "quality":
        raise RuntimeError("goal-typed Project did not round-trip through Authority")
    return {
        "ref": f"project://{observed['slug']}",
        "resource_ref": resource["ref"],
        "slug": observed["slug"],
        "parent": observed["parent"],
        "types": observed["types"],
        "tags": observed["tags"],
        "status": observed["status"],
        "revision": observed["revision"],
        "created": project["created"],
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
