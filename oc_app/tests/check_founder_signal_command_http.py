#!/usr/bin/env python3
"""Typed Idea command authenticates one producer and fixes Signal semantics."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from contexture import Principal

from oc_app.http_api.founder_signal_commands import FounderSignalCommandHttpApplication
from oc_app.modules.founder_communication.adapters import ObjectDbFounderSignalRepository
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return {
            "producer": Principal(subject="idea", claims={
                "credential_kind": "producer", "producer_id": "idea_factory.daily",
            }),
            "founder": Principal(subject="founder", scopes={"oc:founder"},
                                 claims={"founder": True}),
        }.get(token)


async def request(app, token: str, body: dict) -> tuple[int, dict]:
    sent = []
    await app.try_handle({
        "type": "http", "method": "POST",
        "path": "/internal/v1/founder-signal-commands/idea-top3",
        "headers": [(b"authorization", f"Bearer {token}".encode())],
    }, lambda: asyncio.sleep(0, result={
        "type": "http.request", "body": json.dumps(body).encode(), "more_body": False,
    }), lambda message: asyncio.sleep(0, result=sent.append(message)))
    status = next(row["status"] for row in sent if row["type"] == "http.response.start")
    payload = json.loads(next(row["body"] for row in sent if row["type"] == "http.response.body"))
    return status, payload


def main() -> None:
    with TemporaryDirectory() as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "object.db").initialize()
        app = FounderCommunicationApplication(
            ObjectDbFounderSignalRepository(Path(directory) / "object.db"),
            actor=lambda: FounderCommunicationActor("machine", False),
            clock=lambda: "2026-09-06T03:00:01Z",
        )
        http = FounderSignalCommandHttpApplication(Auth(), app)
        command = {"date": "2026-09-06", "count": 3, "source_version": "abc",
                   "occurred_at": "2026-09-06T03:00:00Z"}
        status, body = asyncio.run(request(http, "producer", command))
        assert status == 201
        signal = body["signal"]
        assert signal["producer_id"] == "idea_factory.daily"
        assert signal["signal_type"] == "idea_factory.daily_top3"
        assert "items" not in signal and "title" not in json.dumps(signal).lower()
        status, repeated = asyncio.run(request(http, "producer", command))
        assert status == 200 and repeated["signal"]["signal_id"] == signal["signal_id"]
        status, _ = asyncio.run(request(http, "producer", {**command, "count": 2}))
        assert status == 409
        status, _ = asyncio.run(request(http, "founder", command))
        assert status == 403
        status, _ = asyncio.run(request(http, "producer", {**command, "summary": "important"}))
        assert status == 422
    print("typed FounderSignal command HTTP checks: PASS")


if __name__ == "__main__":
    main()
