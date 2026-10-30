"""Capability-gated application facade over the Resident Hermes Provider."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass
import json

from ..domain import (
    AssistantActor,
    authorize_target,
    require_assistant,
    require_owned_run,
    require_pending_interaction,
    require_resident_capabilities,
    shape_run,
)
from .ports import AssistantSessionBindings, ResidentAssistantProvider


@dataclass(slots=True)
class ResidentAssistantApplication:
    provider: ResidentAssistantProvider
    actor: Callable[[], AssistantActor]
    bindings: AssistantSessionBindings | None = None
    provider_id: str = "resident-hermes"
    clock: Callable[[], str] = lambda: ""

    def _actor(self) -> AssistantActor:
        value = self.actor()
        require_assistant(value)
        return value

    async def _provider(self, operation, *args, **kwargs):
        return await asyncio.to_thread(operation, *args, **kwargs)

    async def capabilities(self) -> dict:
        self._actor()
        value = await self._provider(self.provider.capabilities)
        if isinstance(value, dict) and value.get("availability") == "unavailable":
            return {"ok": True, "resident": False, "capabilities": value}
        return {
            "ok": True,
            "resident": True,
            "capabilities": require_resident_capabilities(value),
        }

    async def list_sessions(self) -> dict:
        actor = self._actor()
        value = await self._provider(self.provider.list_sessions)
        if self.bindings is not None:
            allowed = self.bindings.session_ids(
                self.provider_id, actor.tenant_id, actor.ref,
            )
            sessions = value.get("sessions") if isinstance(value, dict) else None
            data = value.get("data") if isinstance(value, dict) else None
            key = "sessions" if isinstance(sessions, list) else "data" if isinstance(data, list) else None
            if key is None:
                raise RuntimeError("Resident Hermes returned an invalid Session inventory")
            rows = sessions if key == "sessions" else data
            value = {**value, key: [
                row for row in rows if isinstance(row, dict)
                and str(row.get("id") or row.get("session_id") or "") in allowed
            ]}
        return {"ok": True, "sessions": value}

    async def get_session(self, session_id: str) -> dict:
        actor = self._actor()
        self._require_session(actor, session_id)
        value = await self._provider(self.provider.get_session, session_id)
        return {"ok": True, "session": value}

    async def start_turn(
        self,
        message: str,
        session_id: str | None = None,
        context_ref: str | None = None,
    ) -> dict:
        actor = self._actor()
        if session_id is not None:
            self._require_session(actor, session_id)
        target = authorize_target(context_ref)
        metadata = {
            "schema": "oc.resident-assistant-entry/1",
            "surface": "cockpit",
            "owner_ref": actor.ref,
        }
        envelope = None
        if target is not None:
            envelope = await self._context_envelope(actor, target)
            metadata["context"] = envelope
            metadata["context_ref"] = target
        value = await self._provider(
            self.provider.start_turn,
            self._message_with_context(message, envelope),
            session_id=session_id,
            metadata=metadata,
        )
        shaped = shape_run(value)
        if not shaped["run_id"] or not shaped["session_id"]:
            raise RuntimeError("Resident Hermes returned no native run/session id")
        if self.bindings is not None:
            self.bindings.claim(
                self.provider_id, shaped["session_id"], actor.tenant_id,
                actor.ref, self.clock(),
            )
        return {"ok": True, **shaped}

    def _require_session(self, actor: AssistantActor, session_id: str) -> None:
        if self.bindings is not None and not self.bindings.owned(
            self.provider_id, str(session_id), actor.tenant_id, actor.ref,
        ):
            raise KeyError("assistant Session not found")

    async def _context_envelope(self, actor: AssistantActor, context_ref: str) -> dict:
        return {
            "schema": "oc.resident-chat-context/1",
            "context_ref": context_ref,
            "principal_ref": actor.ref,
        }

    @staticmethod
    def _message_with_context(message: str, envelope: dict | None) -> str:
        body = str(message or "").strip()
        if not body:
            raise ValueError("assistant message is required")
        if envelope is None:
            return body
        context = json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return f"<oc-control-context>{context}</oc-control-context>\n{body}"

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
        # and is deliberately never materialized in OC App. Re-resolve the
        # actor before every emitted event so a capability or membership
        # revocation closes the stream instead of retaining admission from
        # connection establishment.
        source = self.provider.events(run_id, cursor=cursor)

        def guarded():
            for event in source:
                self._actor()
                yield event

        return guarded()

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

    async def message(self, run_id: str, message: str, mode: str,
                      context_ref: str | None = None) -> dict:
        actor, _run = await self._owned_run(run_id)
        target = authorize_target(context_ref)
        envelope = await self._context_envelope(actor, target) if target else None
        return await self._provider(
            self.provider.message, run_id,
            self._message_with_context(message, envelope), mode,
        )


__all__ = ["ResidentAssistantApplication"]
