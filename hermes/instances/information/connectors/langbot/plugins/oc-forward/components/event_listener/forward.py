from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import traceback
import urllib.request

from langbot_plugin.api.definition.components.common.event_listener import EventListener
from langbot_plugin.api.entities import events, context
from langbot_plugin.api.entities.builtin.platform import message as platform_message

logger = logging.getLogger("oc-forward.forward")

_URL_RE = re.compile(r"https?://[^\s<>\"'，。、]+")


class Forwarder(EventListener):
    """Forward a platform envelope to Information Hermes; never call OC App."""

    def __init__(self):
        super().__init__()

        @self.handler(events.GroupMessageReceived)
        async def on_group(event_context: context.EventContext):
            await self._forward(event_context, is_group=True)

        @self.handler(events.PersonMessageReceived)
        async def on_person(event_context: context.EventContext):
            await self._forward(event_context, is_group=False)

    # --- helpers (pure, unit-testable) ------------------------------------
    @staticmethod
    def _extract_text(message_chain) -> str:
        parts = []
        for comp in message_chain:
            if isinstance(comp, platform_message.Plain):
                parts.append(comp.text)
            else:
                # Rich links and cards: fall back to text/url attributes, since
                # forwarded video posts usually arrive as rich messages
                for attr in ("text", "url", "display"):
                    v = getattr(comp, attr, None)
                    if isinstance(v, str) and v:
                        parts.append(v)
                        break
        return "".join(parts).strip()

    @staticmethod
    def _links(text: str) -> list[str]:
        return _URL_RE.findall(text or "")

    @staticmethod
    def _has_image(message_chain) -> bool:
        return any(type(c).__name__ == "Image" for c in (message_chain or []))

    @staticmethod
    def _image_refs(message_chain):
        """Keep transport references; source-specific retrieval stays with Hermes."""
        refs = []
        for comp in (message_chain or []):
            if type(comp).__name__ != "Image":
                continue
            ref = {a: getattr(comp, a) for a in ("image_id", "url")
                   if getattr(comp, a, None)}
            if ref:
                refs.append(ref)
        return refs

    @staticmethod
    def _msg_id(event, text: str, chat_id: str) -> str:
        for attr in ("message_id", "msg_id", "id"):
            v = getattr(event, attr, None)
            if v:
                return str(v)
        mc = getattr(event, "message_chain", None)
        v = getattr(mc, "message_id", None)
        if v:
            return str(v)
        # No id: hash the content, which dedupes stably
        import hashlib
        return "h" + hashlib.sha1(f"{chat_id}|{text}".encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def _post(endpoint: str, key: str, envelope: dict) -> dict:
        request = urllib.request.Request(
            endpoint.rstrip("/") + "/information/inbound",
            method="POST",
            data=json.dumps(envelope, ensure_ascii=False).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read(64 * 1024 + 1)
            status = getattr(response, "status", 202)
        if len(raw) > 64 * 1024:
            raise RuntimeError("Information Hermes response is too large")
        value = json.loads(raw)
        if status != 202 or not isinstance(value, dict) or value.get("accepted") is not True:
            raise RuntimeError("Information Hermes did not accept the envelope")
        return value

    @staticmethod
    def _runtime_setting(
        config: dict,
        config_name: str,
        env_name: str,
        secret_name: str,
        default: str = "",
    ) -> str:
        """Resolve settings even when the plugin subprocess has no environment."""
        configured = config.get(config_name)
        if configured not in (None, ""):
            return str(configured).strip()

        inherited = os.environ.get(env_name)
        if inherited:
            return inherited.strip()

        try:
            mounted = Path("/run/secrets", secret_name).read_text(encoding="utf-8").strip()
        except (FileNotFoundError, PermissionError, OSError):
            mounted = ""
        return mounted or default

    # --- handler ----------------------------------------------------------
    async def _forward(self, event_context: context.EventContext, is_group: bool):
        try:
            config = {}
            try:
                config = self.plugin.get_config() or {}
            except Exception:
                pass

            if not is_group and not config.get("enable_private", False):
                return

            event = event_context.event
            chat_id = str(getattr(event, "launcher_id", "") or "")

            # Restrict to target groups; empty means no restriction
            want_group = self._runtime_setting(
                config,
                "group_id",
                "OC_LARK_GROUP",
                "oc_lark_group",
            )
            if is_group and want_group and chat_id != want_group:
                return

            message_chain = getattr(event, "message_chain", []) or []
            text = self._extract_text(message_chain)
            links = self._links(text)
            has_image = self._has_image(message_chain)
            min_len = int(config.get("min_text_length", 4) or 4)
            if not links and not has_image and len(text) < min_len:
                return  # empty or too short with no link and no image

            # This connector owns the event transport path even while Hermes is
            # temporarily unavailable. Never fall through to LangBot's Agent.
            event_context.prevent_default()

            msg_id = self._msg_id(event, text, chat_id)
            envelope = {
                "transport": "feishu",
                "transport_event_id": msg_id,
                "event_type": "group_message" if is_group else "direct_message",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
                "reply_ref": f"feishu://chat/{chat_id}/message/{msg_id}",
                "payload": {
                    "message_id": msg_id,
                    "text": text,
                    "sender_id": str(getattr(event, "sender_id", "") or ""),
                    "chat_id": chat_id,
                    "is_group": is_group,
                    "links": links,
                    "image_refs": self._image_refs(message_chain),
                },
            }
            endpoint = self._runtime_setting(
                config,
                "information_url",
                "OC_INFORMATION_HERMES_URL",
                "oc_information_hermes_url",
                "http://information-hermes:8646",
            )
            key = self._runtime_setting(
                config,
                "information_key",
                "OC_INFORMATION_HERMES_KEY",
                "oc_information_hermes_key",
            )
            if not key:
                raise RuntimeError("Information Hermes connector key is missing")
            accepted = await asyncio.to_thread(self._post, endpoint, key, envelope)
            logger.info("oc-forward: Information Hermes <- %s (%s)",
                        msg_id, accepted.get("envelope_id"))

        except Exception as e:
            logger.error("oc-forward error: %s\n%s", e, traceback.format_exc())
