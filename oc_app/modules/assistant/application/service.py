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
from .ports import ResidentAssistantProvider


@dataclass(slots=True)
class ResidentAssistantApplication:
    provider: ResidentAssistantProvider
    actor: Callable[[], AssistantActor]
    context_resolver: Callable[[str], dict] | None = None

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
        context_ref: str | None = None,
    ) -> dict:
        actor = self._actor()
        if context_ref and action_target_ref and context_ref != action_target_ref:
            raise ValueError("context_ref conflicts with legacy action_target_ref")
        target = authorize_target(context_ref or action_target_ref)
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
            # Keep the old metadata key during the Provider migration; it is
            # the same server-authorized reference, never a second context.
            metadata["action_target_ref"] = target
        value = await self._provider(
            self.provider.start_turn,
            self._message_with_context(message, envelope),
            session_id=session_id,
            metadata=metadata,
        )
        shaped = shape_run(value)
        if not shaped["run_id"] or not shaped["session_id"]:
            raise RuntimeError("Resident Hermes returned no native run/session id")
        return {"ok": True, **shaped}

    async def _context_envelope(self, actor: AssistantActor, context_ref: str) -> dict:
        if self.context_resolver is None:
            resolved = {"resolved_refs": [context_ref], "sites": []}
        else:
            resolved = await self._provider(self.context_resolver, context_ref)
        refs = [str(item)[:512] for item in resolved.get("resolved_refs", [])
                if isinstance(item, str)][:16]
        if context_ref not in refs:
            refs.insert(0, context_ref)
        sites = [str(row.get("site_ref"))[:512]
                 for row in resolved.get("sites", [])
                 if isinstance(row, dict) and row.get("site_ref")][:16]
        return {
            "schema": "oc.assistant-context/1",
            "context_ref": context_ref,
            "resolved_refs": list(dict.fromkeys(refs)),
            "site_refs": list(dict.fromkeys(sites)),
            "principal_ref": actor.ref,
            "resolved_at": str(resolved.get("observed_at") or "")[:64] or None,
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
