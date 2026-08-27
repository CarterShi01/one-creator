"""Private fixed-operation maintenance routes for Resident Hermes."""
from __future__ import annotations

import asyncio
import hmac
import os
from dataclasses import dataclass
from typing import Any, Callable

from oc_app.platform.http import headers, send_json


@dataclass(slots=True)
class MaintenanceHttpApplication:
    operation: Callable[[], dict]

    def _authorized(self, scope: dict) -> bool:
        expected = os.environ.get("OC_MAINTENANCE_KEY", "")
        supplied = headers(scope).get("authorization", "")
        prefix = "Bearer "
        return bool(expected and supplied.startswith(prefix) and hmac.compare_digest(
            supplied[len(prefix):], expected
        ))

    async def try_handle(self, scope: dict, send: Any) -> bool:
        path = str(scope.get("path") or "")
        if not path.startswith("/v1/internal/maintenance/"):
            return False
        if str(scope.get("method") or "GET").upper() != "POST":
            await send_json(send, 405, {"ok": False, "error": "method_not_allowed"})
            return True
        if not self._authorized(scope):
            await send_json(send, 401, {"ok": False, "error": "unauthorized"})
            return True
        if path != "/v1/internal/maintenance/learning-report":
            await send_json(send, 404, {"ok": False, "error": "not_found"})
            return True

        result = await asyncio.to_thread(self.operation)
        await send_json(send, 200 if result["ok"] else 502, result)
        return True


__all__ = ["MaintenanceHttpApplication"]
