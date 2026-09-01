"""Capability-gated application facade over the Resident Hermes Provider."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from ..domain import (
    AssistantActor,
    authorize_target,
    require_assistant,
    require_owned_run,
    require_pending_interaction,
    require_resident_capabilities,
    shape_run,
)
from .ports import ResidentAssistantProvider


@dataclass(slots=True)
class ResidentAssistantApplication:
    provider: ResidentAssistantProvider
    actor: Callable[[], AssistantActor]

    def _actor(self) -> AssistantActor:
        value = self.actor()
        require_assistant(value)
        return value

    async def _provider(self, operation, *args, **kwargs):
        return await asyncio.to_thread(operation, *args, **kwargs)

    async def capabilities(self) -> dict:
        self._actor()
        value = await self._provider(self.provider.capabilities)
        return {
            "ok": True,
            "resident": True,
            "capabilities": require_resident_capabilities(value),
        }

    async def list_sessions(self) -> dict:
        self._actor()
        value = await self._provider(self.provider.list_sessions)
        # Provider-native inventory remains the only session index; capability
        # authorization does not copy runtime truth into OC storage.
        return {"ok": True, "sessions": value}

    async def get_session(self, session_id: str) -> dict:
        self._actor()
        value = await self._provider(self.provider.get_session, session_id)
        return {"ok": True, "session": value}

    async def start_turn(
        self,
        message: str,
        session_id: str | None = None,
        action_target_ref: str | None = None,
    ) -> dict:
        actor = self._actor()
        target = authorize_target(action_target_ref)
        metadata = {
            "schema": "oc.resident-assistant-entry/1",
            "surface": "cockpit",
            "owner_ref": actor.ref,
        }
        if target is not None:
            metadata["action_target_ref"] = target
        value = await self._provider(
            self.provider.start_turn,
            message,
            session_id=session_id,
            metadata=metadata,
        )
        shaped = shape_run(value)
        if not shaped["run_id"] or not shaped["session_id"]:
            raise RuntimeError("Resident Hermes returned no native run/session id")
        return {"ok": True, **shaped}

    async def _owned_run(self, run_id: str) -> tuple[AssistantActor, dict]:
        actor = self._actor()
        value = await self._provider(self.provider.get_run, run_id)
        require_owned_run(value, actor)
        return actor, value

    async def get_run(self, run_id: str) -> dict:
        _, value = await self._owned_run(run_id)
        return {"ok": True, **shape_run(value)}

    async def events(
        self, run_id: str, cursor: str | None = None,
    ) -> Iterable[dict]:
        await self._owned_run(run_id)
        # The iterator reads directly from Hermes.  It is not a replay journal
        # and is deliberately never materialized in OC App.
        return self.provider.events(run_id, cursor=cursor)

    async def stop(self, run_id: str) -> dict:
        await self._owned_run(run_id)
        return await self._provider(self.provider.stop, run_id)

    async def approve(self, run_id: str, approval_id: str, choice: str) -> dict:
        _, run = await self._owned_run(run_id)
        require_pending_interaction(run, "pending_approval_id", approval_id)
        return await self._provider(
            self.provider.approve, run_id, approval_id, choice,
        )

    async def clarify(
        self, run_id: str, clarification_id: str, response: str,
    ) -> dict:
        _, run = await self._owned_run(run_id)
        pending_field = (
            "pending_clarification_id"
            if run.get("pending_clarification_id") is not None
            else "pending_clarify_id"
        )
        require_pending_interaction(run, pending_field, clarification_id)
        return await self._provider(
            self.provider.clarify, run_id, clarification_id, response,
        )

    async def message(self, run_id: str, message: str, mode: str) -> dict:
        await self._owned_run(run_id)
        return await self._provider(self.provider.message, run_id, message, mode)


__all__ = ["ResidentAssistantApplication"]
