#!/usr/bin/env python3
"""Execute the approved Resident write through OC's authenticated MCP edge."""

from __future__ import annotations

import argparse
import asyncio
import json
import re

from oc_app.platform.connectors.oc_app_client import invoke


TITLE = "System E2E Resident 获批记录"
BODY = (
    "Resident Hermes 在 Founder 选择‘仅这次’后，经认证 OC MCP 写入这条 Notebook 记录。\n\n"
    "这份正文用于验证 Assistant 的批准动作、Provider 工具调用、Notebook Authority "
    "与 Cockpit Next 所有人页面形成同一条可追溯链路。"
)
_RUN_ID = re.compile(r"^run_resident_[0-9]+$")


async def run(app: str, run_id: str) -> dict:
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("invalid Resident run id")
    source = f"receipt://resident/{run_id}/approval_resident_1"
    result = await invoke(
        "notebook/capture",
        {
            "note_kind": "deposit",
            "title": TITLE,
            "body": BODY,
            "source_ref": source,
            "author": "resident-hermes",
            "inbox_scope": "system-e2e",
            "origin": "assistant",
            "context_view": "assistant.resident",
            "context_selection": run_id,
        },
        url=app,
    )
    return {
        "ref": result["ref"],
        "path": result["path"],
        "bytes": result["bytes"],
        "note_kind": result["note_kind"],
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
