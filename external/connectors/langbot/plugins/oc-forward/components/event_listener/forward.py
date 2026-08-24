from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
import traceback

from langbot_plugin.api.definition.components.common.event_listener import EventListener
from langbot_plugin.api.entities import events, context
from langbot_plugin.api.entities.builtin.platform import message as platform_message

logger = logging.getLogger("oc-forward.forward")

_URL_RE = re.compile(r"https?://[^\s<>\"'，。、]+")


class Forwarder(EventListener):
    """Group message to OC inbox JSON, then prevent_default to suppress the LLM reply.
    A dumb pipe: zero tokens."""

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
    def _save_images(message_chain, inbox: str, msg_id: str):
        """Write the message's images into the inbox, returning (image_files, image_refs).

        An Image carries base64, path, url, or image_id. Bytes are preferred and
        written on receipt, which is the most reliable moment; otherwise
        {image_id, url} is recorded so the brain side can download it later."""
        files, refs = [], []
        idx = 0
        for comp in (message_chain or []):
            if type(comp).__name__ != "Image":
                continue
            idx += 1
            data = None
            b64 = getattr(comp, "base64", None)
            p = getattr(comp, "path", None)
            if b64:
                try:
                    data = base64.b64decode(b64.split(",", 1)[-1])
                except Exception:
                    data = None
            elif p and os.path.isfile(p):
                try:
                    with open(p, "rb") as f:
                        data = f.read()
                except Exception:
                    data = None
            if data:
                fn = f"{msg_id}-{idx}.png"
                try:
                    tmp = os.path.join(inbox, fn + ".tmp")
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, os.path.join(inbox, fn))  # atomic
                    files.append(fn)
                    continue
                except Exception as e:
                    logger.error("oc-forward: save image fail %s: %s", fn, e)
            ref = {a: getattr(comp, a) for a in ("image_id", "url") if getattr(comp, a, None)}
            if ref:
                refs.append(ref)
        return files, refs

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

    def _inbox_dir(self) -> str:
        cfg = ""
        try:
            cfg = (self.plugin.get_config() or {}).get("inbox_dir") or ""
        except Exception:
            pass
        return cfg or os.environ.get("OC_LARK_INBOX", "/one-creator-inbox")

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
            want_group = (config.get("group_id") or os.environ.get("OC_LARK_GROUP") or "").strip()
            if is_group and want_group and chat_id != want_group:
                return

            message_chain = getattr(event, "message_chain", []) or []
            text = self._extract_text(message_chain)
            links = self._links(text)
            has_image = self._has_image(message_chain)
            min_len = int(config.get("min_text_length", 4) or 4)
            if not links and not has_image and len(text) < min_len:
                return  # empty or too short with no link and no image

            msg_id = self._msg_id(event, text, chat_id)
            inbox = self._inbox_dir()
            os.makedirs(inbox, exist_ok=True)

            # Write screenshots to disk; the brain side reads them for VLM OCR
            image_files, image_refs = self._save_images(message_chain, inbox, msg_id)

            item = {
                "msg_id": msg_id,
                "text": text,
                "sender": str(getattr(event, "sender_id", "") or ""),
                "chat_id": chat_id,
                "is_group": is_group,
                "links": links,
                "image_files": image_files,   # filenames written, relative to the inbox
                "image_refs": image_refs,     # fallback {image_id, url} for later download
                "ts": int(time.time()),
            }

            path = os.path.join(inbox, f"{msg_id}.json")
            if os.path.exists(path):
                logger.info("oc-forward: dup %s, skip", msg_id)
            else:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(item, f, ensure_ascii=False)
                os.replace(tmp, path)  # the watcher waits for MOVED_TO, never reads a partial file
                logger.info("oc-forward: inbox <- %s (%d links, %d imgs)", msg_id, len(links), len(image_files))

            # Suppress the default LLM reply: a dumb pipe does not talk back,
            # and real analysis happens in a brain-side workflow
            event_context.prevent_default()
        except Exception as e:
            logger.error("oc-forward error: %s\n%s", e, traceback.format_exc())
