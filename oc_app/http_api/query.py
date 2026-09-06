"""Shared mechanics for authenticated, read-only Module API adapters."""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import parse_qs

from contexture.core.principal import bound

from oc_app.platform.http import BearerAuthenticator, send_json, web_request


def query_values(scope: dict) -> dict[str, str]:
    return {
        key: values[0]
        for key, values in parse_qs(
            bytes(scope.get("query_string") or b"").decode("utf-8"),
            keep_blank_values=True,
        ).items()
    }


@dataclass(slots=True)
class QueryController:
    authenticate: BearerAuthenticator

    async def invoke(self, scope: dict, send: Any, call: Callable[[], object]) -> None:
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return

        try:
            with bound(principal):
                value = await asyncio.to_thread(call)
                if inspect.isawaitable(value):
                    value = await value
        except (KeyError, PermissionError):
            await send_json(send, 404, {"error": "not_found"})
        except ValueError as error:
            await send_json(send, 422, {"error": str(error)})
        except Exception as error:
            await send_json(send, 503, {"error": "source_unavailable", "detail": type(error).__name__})
        else:
            await send_json(send, 200, value)


__all__ = ["QueryController", "query_values"]
