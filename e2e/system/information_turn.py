#!/usr/bin/env python3
"""Deterministic InfoInteractionOfficer turn through authenticated OC MCP."""

from __future__ import annotations

import argparse
import asyncio
import json
import time

from oc_app.platform.connectors.oc_app_client import invoke


async def run(*, app: str, event_id: str) -> dict:
    await invoke("information/enrich-event", {"event_id": event_id}, url=app)
    await invoke(
        "information/triage-event",
        {
            "event_id": event_id,
            "decision": "reply",
            "priority": "p1",
            "summary": "Officer 已核验：这是需要回复的系统 E2E 请求",
        },
        url=app,
    )
    await invoke(
        "information/queue-delivery",
        {
            "event_id": event_id,
            "channel": "feishu",
            "target": "oc_system_e2e",
            "thread_ref": "feishu://chat/oc_system_e2e/message/om_source_system_e2e",
            "body": "系统 E2E Officer 已核验并回复。",
            "delivery_id": "delivery_system_e2e_officer",
        },
        url=app,
    )

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = await invoke(
            "information/get-event", {"event_id": event_id}, url=app, read_only=True,
        )
        event = result.get("event") if isinstance(result, dict) else None
        if isinstance(event, dict) and event.get("stage") == "delivered":
            delivery = event.get("delivery") or {}
            return {
                "event_id": event_id,
                "stage": "delivered",
                "delivery_id": delivery.get("delivery_id"),
                "receipt_ref": delivery.get("receipt_ref"),
            }
        await asyncio.sleep(0.25)
    raise TimeoutError("Information delivery worker did not record a receipt")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--event-id", required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(app=args.app, event_id=args.event_id))), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
