"""Private maintenance route: fixed operation and fail-closed machine key."""
from __future__ import annotations

import asyncio
import os
from unittest.mock import patch

from oc_app.http_api.maintenance import MaintenanceHttpApplication


async def _call(app, token=""):
    sent = []
    async def send(message):
        sent.append(message)
    scope = {"type": "http", "method": "POST",
             "path": "/v1/internal/maintenance/learning-report",
             "headers": [(b"authorization", ("Bearer " + token).encode())] if token else []}
    assert await app.try_handle(scope, send)
    return sent


def check() -> None:
    app = MaintenanceHttpApplication(lambda: {
        "ok": True, "delivery": {"notebook": "ok", "lark": "sent"},
        "receipt": "storage://ledger.usage/learning-report-state.json",
    })
    with patch.dict(os.environ, {"OC_MAINTENANCE_KEY": "machine-key"}, clear=False):
        denied = asyncio.run(_call(app, "wrong"))
        assert denied[0]["status"] == 401
        accepted = asyncio.run(_call(app, "machine-key"))
        assert accepted[0]["status"] == 200
        assert b'"ok":true' in accepted[1]["body"]
        assert b"/tmp" not in accepted[1]["body"]
    print("maintenance HTTP: fixed operation key and opaque receipt pass")


if __name__ == "__main__":
    check()
