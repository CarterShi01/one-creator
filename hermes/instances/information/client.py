"""OC App client for the isolated Information Hermes instance."""

from __future__ import annotations

import os
from pathlib import Path
import re
import json

from hermes.api.resource_agent_client import ResourceAgentClient


_EVENT = re.compile(r"info_[a-f0-9]{24}")
_INBOUND = re.compile(r"inbound_[a-f0-9]{24}")
_TOOLS = ["oc-app", "web"]
_PROFILE = Path(__file__).parents[2] / "profiles" / "info-interaction-officer.md"
_RUNTIME = """

You are running inside the isolated Information Hermes instance. For an
existing Information Event, start by opening automation/sources/get-event. For a
raw transport envelope, invoke automation/sources/ingest-event first and then use
its returned event ID. Persist every later pipeline transition through the
automation/sources tools. The enrichment stage may collect evidence but may not
decide. Record the Officer decision before calling any other OC domain. Only a
reply decision may call automation/sources/queue-delivery. Never send through a native platform tool or
put the response only in this Session. Finish with a short internal processing
receipt; external delivery is owned by the Information Outbox.
"""


def officer_prompt() -> str:
    return _PROFILE.read_text(encoding="utf-8").strip() + _RUNTIME


class InformationHermesClient(ResourceAgentClient):
    def __init__(self, base_url: str | None = None, api_key: str | None = None, *, opener=None):
        information_url = base_url if base_url is not None else os.environ.get("OC_INFORMATION_HERMES_URL", "")
        super().__init__(
            base_url=information_url,
            api_key=api_key if api_key is not None else os.environ.get("OC_INFORMATION_HERMES_KEY", ""),
            user_agent="oc-app-information",
            unavailable_detail="尚未配置独立 Information Hermes 环境",
            opener=opener,
        )
        conversation = os.environ.get("OC_HERMES_ASSISTANT_URL", "").rstrip("/")
        if conversation and self.base_url == conversation:
            raise ValueError("Information Hermes must not use the conversation endpoint")

    def descriptor(self) -> dict:
        return {
            "status": "configured" if self.configured else "unavailable",
            "detail": "独立 Information Hermes 环境" if self.configured else self.unavailable_detail,
            "engine": "hermes", "instance_id": "information",
            "resource_kind": "information", "lifecycle": "persistent",
            "api_only": True, "resident": True, "role": "info-interaction-officer",
        }

    @staticmethod
    def _event(value: str) -> str:
        if not _EVENT.fullmatch(str(value)):
            raise ValueError("invalid Information event id")
        return str(value)

    @classmethod
    def _session_id(cls, event_id: str) -> str:
        return "oc_information_" + cls._event(event_id)

    def identity(self) -> dict:
        value = self.json("GET", "/information/identity", timeout=3) or {}
        if (value.get("engine") != "hermes" or value.get("instance_id") != "information"
                or value.get("resource_kind") != "information" or value.get("api_only") is not True
                or value.get("role") != "info-interaction-officer"):
            raise RuntimeError("配置端点不是独立 Information Hermes")
        return value

    def start_event(self, event: dict) -> dict:
        event_id = self._event(str(event.get("event_id") or ""))
        identity = self.identity()
        if ((identity.get("tool_plane") or {}).get("oc-app") or {}).get("status") != "ready":
            raise RuntimeError("Information Hermes 的 OC App 工具面尚未就绪")
        session_id = self._session_id(event_id)
        prompt = officer_prompt()
        self.ensure_session(session_id=session_id, title=f"Information · {event['source']}", system_prompt=prompt)
        value = self.start_run({
            "input": f"Process Information event {event_id} through its next valid pipeline stages.",
            "source": "oc-information-pipeline",
            "session_id": session_id,
            "workspace": "/state/workspaces/" + event_id,
            "toolsets": _TOOLS,
            "instructions": prompt + f"\nThe only event for this run is {event_id}.\n",
            "metadata": {"schema": "oc.information-turn/1", "information_event_id": event_id},
        })
        return {**value, "session_id": session_id, "information_event_id": event_id}

    def start_inbound(self, envelope: dict) -> dict:
        """Start an Officer turn from a transport envelope, before OC state exists."""
        inbound_id = str(envelope.get("envelope_id") or "")
        if not _INBOUND.fullmatch(inbound_id):
            raise ValueError("invalid Information inbound id")
        identity = self.identity()
        if ((identity.get("tool_plane") or {}).get("oc-app") or {}).get("status") != "ready":
            raise RuntimeError("Information Hermes 的 OC App 工具面尚未就绪")
        session_id = "oc_information_" + inbound_id
        prompt = officer_prompt()
        encoded = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
        instructions = prompt + """

This run begins with a raw transport envelope and no OC Information event.
You, acting as InfoInteractionOfficer, must first invoke
automation/sources/ingest-event. Map transport to source, transport_event_id to
source_event_id, event_type to kind, reply_ref to thread_ref, and pass payload
unchanged. Use the returned event_id for every later Information tool call.
The connector must never be asked to call OC App itself.
"""
        self.ensure_session(
            session_id=session_id,
            title=f"Information · {envelope.get('transport', 'inbound')}",
            system_prompt=prompt,
        )
        value = self.start_run({
            "input": "Process this transport envelope through InfoInteractionOfficer:\n" + encoded,
            "source": "information-inbound",
            "session_id": session_id,
            "workspace": "/state/workspaces/" + inbound_id,
            "toolsets": _TOOLS,
            "instructions": instructions,
            "metadata": {
                "schema": "oc.information-inbound-turn/1",
                "information_inbound_id": inbound_id,
                "transport": str(envelope.get("transport") or ""),
            },
        }, idempotency_key=inbound_id)
        return {**value, "session_id": session_id, "information_inbound_id": inbound_id}


__all__ = ["InformationHermesClient", "officer_prompt"]
