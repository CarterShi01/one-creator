#!/usr/bin/env python3
"""The closed Idea command authenticates one producer and fixes Message semantics."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from contexture import Principal

from oc_app.http_api.message_commands import MessageCommandHttpApplication
from oc_app.modules.automation.inbox.adapters import BoundMessageSink, ObjectDbMessageRepository
from oc_app.modules.automation.inbox.api import MessageActor
from oc_app.modules.automation.inbox.application import MessageApplication


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return {
            "producer": Principal(subject="idea", claims={
                "credential_kind": "producer", "producer_id": "idea_factory.daily",
            }),
            "human": Principal(subject="carter", claims={"principal_id": "carter"}),
        }.get(token)


async def request(app, token: str, body: dict) -> tuple[int, dict]:
    sent = []
    await app.try_handle({
        "type": "http", "method": "POST",
        "path": "/internal/v1/message-commands/idea-top3",
        "headers": [(b"authorization", f"Bearer {token}".encode())],
    }, lambda: asyncio.sleep(0, result={
        "type": "http.request", "body": json.dumps(body).encode(), "more_body": False,
    }), lambda message: asyncio.sleep(0, result=sent.append(message)))
    status = next(row["status"] for row in sent if row["type"] == "http.response.start")
    payload = json.loads(next(row["body"] for row in sent if row["type"] == "http.response.body"))
    return status, payload


def main() -> None:
    with TemporaryDirectory(prefix="oc-message-command-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        path = Path(directory) / "object.db"
        storage_runtime(path).initialize()
        application = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=lambda: "2026-09-21T03:00:01Z", principal_exists=lambda _: True,
        )
        http = MessageCommandHttpApplication(
            Auth(), BoundMessageSink(application, "idea_factory.daily", lambda: "principal://carter"),
        )
        command = {"date": "2026-09-21", "count": 3, "source_version": "abc",
                   "occurred_at": "2026-09-21T03:00:00Z"}
        status, body = asyncio.run(request(http, "producer", command))
        assert status == 201
        message = body["message"]
        assert message["producer_id"] == "idea_factory.daily"
        assert message["message_type"] == "idea_factory.daily_top3"
        assert message["recipient_ref"] == "principal://carter"
        assert message["kind"] == "update" and message["completion_policy"] == "acknowledge"
        assert "items" not in message and "title" not in json.dumps(message).lower()
        status, repeated = asyncio.run(request(http, "producer", command))
        assert status == 200 and repeated["message"]["message_id"] == message["message_id"]
        status, _ = asyncio.run(request(http, "producer", {**command, "count": 2}))
        assert status == 409
        status, _ = asyncio.run(request(http, "human", command))
        assert status == 403
        status, _ = asyncio.run(request(http, "producer", {**command, "summary": "important"}))
        assert status == 422
    print("typed Message command HTTP checks: PASS")


if __name__ == "__main__":
    main()
