#!/usr/bin/env python3
"""Execute the approved Resident write through OC's authenticated MCP edge."""

from __future__ import annotations

import argparse
import asyncio
import json

from oc_app.platform.connectors.oc_app_client import invoke


TITLE = "System E2E Resident 获批记录"
BODY = (
    "Resident Hermes 在 Founder 选择‘仅这次’后，经认证 OC MCP 写入这条 Notebook 记录。\n\n"
    "这份正文用于验证 Assistant 的批准动作、Provider 工具调用、Notebook Authority "
    "与 Cockpit Next 所有人页面形成同一条可追溯链路。"
)
SOURCE = "receipt://resident/run_resident_01/approval_resident_1"


async def run(app: str) -> dict:
    result = await invoke(
        "notebook/capture",
        {
            "note_kind": "deposit",
            "title": TITLE,
            "body": BODY,
            "source_ref": SOURCE,
            "author": "resident-hermes",
            "inbox_scope": "system-e2e",
            "origin": "assistant",
            "context_view": "assistant.resident",
            "context_selection": "run_resident_01",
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
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.app)), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
