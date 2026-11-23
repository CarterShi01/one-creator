#!/usr/bin/env python3
"""Check the Information Outbox's Feishu delivery boundary."""

from __future__ import annotations

import asyncio

from oc_app.modules.automation.sources.adapters import FeishuInformationDispatcher


async def check() -> None:
    requests = []
    receipts = []

    def request(url, *, payload, token=""):
        requests.append((url, payload, token))
        if url.endswith("/auth/v3/tenant_access_token/internal"):
            return {"code": 0, "tenant_access_token": "tenant-token", "expire": 7200}
        return {"code": 0, "data": {"message_id": "om_reply"}}

    dispatcher = FeishuInformationDispatcher(
        app_id="cli_a", app_secret="secret", request=request,
        api_base_url="http://127.0.0.1:49152/open-apis",
        record_delivery=lambda **receipt: receipts.append(receipt) or {"ok": True},
    )
    await dispatcher.publish(
        message_id="delivery_123",
        topic="information.delivery.feishu",
        payload={
            "event_id": "info_123", "channel": "feishu", "target": "oc_chat",
            "thread_ref": "feishu://chat/oc_chat/message/om_source",
            "body": "已收到，我会继续处理。",
        },
    )
    await dispatcher.publish(
        message_id="delivery_456",
        topic="information.delivery.lark",
        payload={
            "event_id": "info_456", "channel": "lark", "target": "oc_chat",
            "body": "主动信息摘要。",
        },
    )

    assert len([url for url, _, _ in requests if "/auth/" in url]) == 1
    assert all(url.startswith("http://127.0.0.1:49152/open-apis/") for url, _, _ in requests)
    reply_url, reply_body, reply_token = requests[1]
    assert "/messages/om_source/reply?uuid=delivery_123" in reply_url
    assert reply_token == "tenant-token" and reply_body["msg_type"] == "text"
    send_url, send_body, _ = requests[2]
    assert "receive_id_type=chat_id&uuid=delivery_456" in send_url
    assert send_body["receive_id"] == "oc_chat"
    assert receipts == [
        {"event_id": "info_123", "delivery_id": "delivery_123", "outcome": "delivered", "receipt_ref": "feishu://message/om_reply"},
        {"event_id": "info_456", "delivery_id": "delivery_456", "outcome": "delivered", "receipt_ref": "feishu://message/om_reply"},
    ]


def main() -> None:
    asyncio.run(check())
    print("Information delivery: Feishu thread reply, idempotency and receipt PASS")


if __name__ == "__main__":
    main()
