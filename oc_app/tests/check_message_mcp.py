#!/usr/bin/env python3
"""Contexture Message Role disclosure and invoke contract."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.message import MessageRole
from oc_app.modules.message import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)


async def check() -> None:
    with TemporaryDirectory(prefix="oc-message-mcp-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        app = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=lambda: "2026-09-21T10:00:00Z",
            principal_exists=lambda ref: ref == "principal://carter",
        )
        message = BoundMessageSink(
            app, "idea_factory.daily", lambda: "principal://carter",
        ).publish(
            source_event_key="top3:2026-09-21:v1", message_type="idea_factory.daily_top3",
            summary="Top 3 已生成", occurred_at="2026-09-21T09:00:00Z",
        )["message"]
        compiled = compile_parts(
            name="message-test", roots=(MessageRole,),
            channels=SimpleNamespace(message_api=app),
        )
        api = SystemAPI(compiled.disclosure)
        discovered = await api.discover()
        assert [row["ref"] for row in discovered["roles"]] == ["message"]
        opened = await api.open("message")
        names = {row["ref"] for row in opened["tools"]}
        assert names == {
            "message/list-messages", "message/get-message", "message/mark-message-read",
            "message/snooze-message", "message/acknowledge-message",
        }
        serialized = json.dumps(opened, sort_keys=True)
        assert not any(field in serialized for field in (
            "session_id", "run_id", "agent_ref", "handler_ref", "claimed_by",
        ))
        page = await api.invoke_read_only("message/list-messages")
        assert page["messages"][0]["message"]["message_id"] == message["message_id"]
        detail = await api.invoke_read_only(
            "message/get-message", {"message_ref": message["ref"]},
        )
        assert detail["message"]["ref"] == message["ref"]
        changed = await api.invoke("message/mark-message-read", {
            "message_ref": message["ref"], "expected_revision": 0,
            "idempotency_key": "mcp-read",
        })
        assert changed["effective_disposition"] == "read"
    print("Message MCP checks: PASS")


if __name__ == "__main__":
    asyncio.run(check())
