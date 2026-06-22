from __future__ import annotations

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
    """飞书群消息 → 写 OC inbox JSON → prevent_default(抑制 LLM 回复)。哑管,零 token。"""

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
                # 富链接/卡片等:抓 text/url 属性兜底(转发的视频号/抖音常是富消息)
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
    def _msg_id(event, text: str, chat_id: str) -> str:
        for attr in ("message_id", "msg_id", "id"):
            v = getattr(event, attr, None)
            if v:
                return str(v)
        mc = getattr(event, "message_chain", None)
        v = getattr(mc, "message_id", None)
        if v:
            return str(v)
        # 无 id 时用内容哈希兜底(去重稳定)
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

            # 仅限目标群(如 MongoAI 群);留空=不限
            want_group = (config.get("group_id") or os.environ.get("OC_LARK_GROUP") or "").strip()
            if is_group and want_group and chat_id != want_group:
                return

            text = self._extract_text(getattr(event, "message_chain", []) or [])
            links = self._links(text)
            min_len = int(config.get("min_text_length", 4) or 4)
            if not links and len(text) < min_len:
                return  # 空/过短且无链接 → 不值得喂

            msg_id = self._msg_id(event, text, chat_id)
            item = {
                "msg_id": msg_id,
                "text": text,
                "sender": str(getattr(event, "sender_id", "") or ""),
                "chat_id": chat_id,
                "is_group": is_group,
                "links": links,
                "ts": int(time.time()),
            }

            inbox = self._inbox_dir()
            os.makedirs(inbox, exist_ok=True)
            path = os.path.join(inbox, f"{msg_id}.json")
            if os.path.exists(path):
                logger.info("oc-forward: dup %s, skip", msg_id)
            else:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(item, f, ensure_ascii=False)
                os.replace(tmp, path)  # 原子写(tmp→rename):watcher 的 inotify 等 MOVED_TO,不会读到半截
                logger.info("oc-forward: inbox <- %s (%d links)", msg_id, len(links))

            # 抑制默认 LLM 回复:哑管不回话,真正分析交脑侧 workflow(ADR 0042,零 token)
            event_context.prevent_default()
        except Exception as e:
            logger.error("oc-forward error: %s\n%s", e, traceback.format_exc())
