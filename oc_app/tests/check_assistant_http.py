"""Exercise the dedicated authenticated JSON/SSE Assistant adapter."""

from __future__ import annotations

import asyncio
import json

from contexture import Principal

from oc_app.http_api.assistant import AssistantHttpApplication


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer owner-token":
            return None
        return Principal(
            subject="owner",
            scopes={"oc:founder"},
            claims={"founder": True, "credential_kind": "account-session"},
        )


class API:
    def __init__(self) -> None:
        self.turns: list[dict] = []

    async def capabilities(self):
        return {"ok": True}

    async def list_sessions(self):
        return {"ok": True, "sessions": []}

    async def get_session(self, session_id):
        return {"ok": True, "session": {"id": session_id}}

    async def start_turn(self, **body):
        self.turns.append(body)
        return {"ok": True, "run_id": "run-1", "session_id": "session-1"}

    async def get_run(self, run_id):
        return {"ok": True, "run_id": run_id, "status": "running"}

    async def events(self, run_id, cursor=None):
        assert run_id == "run-1" and cursor == "event-0"
        return iter((
            {"event": "message.delta", "payload": {"delta": "hello"}},
            {"event": "run.completed", "payload": {}},
        ))

    async def stop(self, run_id):
        return {"ok": True}

    async def approve(self, run_id, approval_id, choice):
        return {"ok": True}

    async def clarify(self, run_id, clarification_id, response):
        return {"ok": True}

    async def message(self, run_id, message, mode, context_ref=None):
        return {"ok": True}


async def _request(
    app: AssistantHttpApplication,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    token: str = "owner-token",
    query: bytes = b"",
) -> tuple[int, list[dict]]:
    incoming = iter(({
        "type": "http.request",
        "body": json.dumps(body or {}).encode(),
        "more_body": False,
    },))
    sent: list[dict] = []
    scope = {
        "type": "http", "method": method, "path": path,
        "headers": [(b"authorization", f"Bearer {token}".encode())],
        "query_string": query,
    }
    handled = await app.try_handle(
        scope,
        lambda: asyncio.sleep(0, result=next(incoming)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    assert handled
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    return status, sent


async def _checks() -> None:
    api = API()
    app = AssistantHttpApplication(Auth(), api)

    status, sent = await _request(
        app, "POST", "/v1/assistant/turns",
        body={"message": "hello", "context_ref": "project://one-creator"},
    )
    assert status == 201
    assert api.turns == [{
        "message": "hello", "session_id": None,
        "action_target_ref": None, "context_ref": "project://one-creator",
    }]
    payload = json.loads(next(item["body"] for item in sent if item["type"] == "http.response.body"))
    assert payload["session_id"] == "session-1"

    status, _ = await _request(
        app, "POST", "/v1/assistant/turns",
        body={"message": "hello", "profile": "oc-cockpit"},
    )
    assert status == 422 and len(api.turns) == 1

    status, sent = await _request(
        app, "GET", "/v1/assistant/runs/run-1/events",
        query=b"cursor=event-0",
    )
    assert status == 200
    frames = b"".join(
        item.get("body", b"") for item in sent if item["type"] == "http.response.body"
    )
    assert b"message.delta" in frames and b"run.completed" in frames

    status, _ = await _request(
        app, "GET", "/v1/assistant/sessions", token="bad-token",
    )
    assert status == 401

    notebook = AssistantHttpApplication(
        Auth(), api, route_prefix="/v1/notebook-assistant",
        display_name="Notebook Hermes",
    )
    status, _ = await _request(
        notebook, "POST", "/v1/notebook-assistant/turns",
        body={"message": "find a note"},
    )
    assert status == 201
    assert not await app.try_handle(
        {"type": "http", "path": "/v1/notebook-assistant/sessions"},
        lambda: None, lambda _message: None,
    )


def main() -> int:
    asyncio.run(_checks())
    print("resident assistant HTTP: authenticated native turns and SSE relay PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
