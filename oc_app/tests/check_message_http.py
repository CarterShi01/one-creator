#!/usr/bin/env python3
"""Human HTTP parity and principal isolation for Message."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from contexture import Principal

from oc_app.http_api.message import MessageHttpApplication
from oc_app.modules.automation.inbox import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from oc_app.platform.invocation import caller_from_current_principal


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return Principal(subject=token) if token in {"carter", "member"} else None


async def request(http, method: str, path: str, token: str, *, body=None, query=""):
    sent: list[dict] = []
    raw = json.dumps(body or {}).encode()
    await http.try_handle(
        {"type": "http", "method": method, "path": path,
         "headers": [(b"authorization", f"Bearer {token}".encode())],
         "query_string": query.encode()},
        lambda: asyncio.sleep(0, result={"type": "http.request", "body": raw}),
        lambda event: asyncio.sleep(0, result=sent.append(event)),
    )
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    payload = json.loads(next(item["body"] for item in sent if item["type"] == "http.response.body"))
    return status, payload


def main() -> None:
    with TemporaryDirectory(prefix="oc-message-http-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        clock = lambda: "2026-09-21T10:00:00Z"
        app = MessageApplication(
            ObjectDbMessageRepository(path),
            actor=lambda: MessageActor(caller_from_current_principal().principal_id),
            clock=clock, principal_exists=lambda ref: ref in {
                "principal://carter", "principal://member",
            },
        )
        message = BoundMessageSink(
            app, "idea_factory.daily", lambda: "principal://carter",
        ).publish(
            source_event_key="top3:2026-09-21:v1", message_type="idea_factory.daily_top3",
            summary="Top 3 已生成", occurred_at=clock(),
        )["message"]
        http = MessageHttpApplication(Auth(), app)
        status, page = asyncio.run(request(http, "GET", "/v1/messages", "carter"))
        assert status == 200 and page["messages"][0]["message"]["message_id"] == message["message_id"]
        status, hidden = asyncio.run(request(
            http, "GET", f"/v1/messages/{message['message_id']}", "member",
        ))
        assert status == 404 and hidden["error"] == "not_found"
        status, changed = asyncio.run(request(
            http, "POST", f"/v1/messages/{message['message_id']}/read", "carter",
            body={"expected_revision": 0, "idempotency_key": "http-read"},
        ))
        assert status == 200 and changed["effective_disposition"] == "read"
        status, invalid = asyncio.run(request(
            http, "POST", f"/v1/messages/{message['message_id']}/read", "carter",
            body={"expected_revision": 1, "idempotency_key": "x", "recipient_ref": "principal://member"},
        ))
        assert status == 422 and "invalid" in invalid["error"]
    print("Message HTTP checks: PASS")


if __name__ == "__main__":
    main()
