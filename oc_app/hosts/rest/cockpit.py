"""Cockpit-specific read models that are intentionally not business Tools."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from contexture import bound

from oc_app.platform.invocation.principal import caller_from_principal
from oc_app.read_models.cockpit import CockpitActor, CockpitQueryAPI

from ..authentication import BearerAuthenticator
from ..http import send_json, web_request


@dataclass(slots=True)
class CockpitReadApplication:
    authenticate: BearerAuthenticator
    api: CockpitQueryAPI

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        if method == "GET" and path == "/v1/snapshot":
            principal = await self.authenticate(web_request(scope))
            if principal is None:
                await send_json(send, 401, {"error": "unauthorized"})
                return True
            caller = caller_from_principal(principal)
            actor = CockpitActor(caller.principal_id, caller.allowed_projects, caller.founder)
            value = await asyncio.to_thread(
                self._snapshot, principal, actor,
            )
            await send_json(send, 200, value)
            return True

        card_prefix = "/v1/board/card/"
        if method != "GET" or not path.startswith(card_prefix):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        card_id = path[len(card_prefix):]
        query = parse_qs(
            bytes(scope.get("query_string") or b"").decode("utf-8"),
            keep_blank_values=True,
        )
        board = (query.get("board") or [""])[0]
        if not card_id or not board:
            await send_json(send, 400, {"error": "card_and_board_required"})
            return True
        caller = caller_from_principal(principal)
        actor = CockpitActor(caller.principal_id, caller.allowed_projects, caller.founder)
        value = await asyncio.to_thread(
            self._card_detail, principal, actor, board, card_id,
        )
        await send_json(
            send,
            200 if value is not None else 404,
            value if value is not None else {"error": "not_found"},
        )
        return True

    def _snapshot(self, principal, actor: CockpitActor) -> dict:
        with bound(principal):
            return self.api.snapshot(actor)

    def _card_detail(self, principal, actor: CockpitActor,
                     board: str, card_id: str) -> dict | None:
        with bound(principal):
            return self.api.card_detail(board, card_id, actor)


__all__ = ["CockpitReadApplication"]
