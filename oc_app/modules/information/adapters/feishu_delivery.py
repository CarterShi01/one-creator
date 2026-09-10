"""Feishu delivery adapter used only by the Information Outbox worker."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Callable, Mapping
import urllib.parse
import urllib.request


_FEISHU_API = "https://open.feishu.cn/open-apis"
_MESSAGE_REF = re.compile(r"^feishu://chat/[^/]+/message/([^/?#]+)$")


def _request(url: str, *, payload: dict, token: str = "") -> dict:
    headers = {"content-type": "application/json; charset=utf-8"}
    if token:
        headers["authorization"] = "Bearer " + token
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers, method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise RuntimeError("Feishu response is too large")
    value = json.loads(raw or b"{}")
    if not isinstance(value, dict):
        raise RuntimeError("Feishu returned an invalid response")
    return value


class FeishuInformationDispatcher:
    def __init__(
        self,
        *,
        record_delivery: Callable[..., dict],
        app_id: str | None = None,
        app_secret: str | None = None,
        api_base_url: str | None = None,
        request: Callable[..., dict] = _request,
    ) -> None:
        self.app_id = str(app_id if app_id is not None else os.environ.get("LARK_APP_ID", "")).strip()
        self.app_secret = str(app_secret if app_secret is not None else os.environ.get("LARK_APP_SECRET", "")).strip()
        self.api_base_url = str(
            api_base_url if api_base_url is not None
            else os.environ.get("OC_FEISHU_API_BASE_URL", _FEISHU_API)
        ).rstrip("/")
        self.record_delivery = record_delivery
        self.request = request
        self._cached_token = ""
        self._token_expires_at = 0.0

    def _token(self) -> str:
        if self._cached_token and time.monotonic() < self._token_expires_at:
            return self._cached_token
        if not self.app_id or not self.app_secret:
            raise RuntimeError("Information delivery requires LARK_APP_ID and LARK_APP_SECRET")
        result = self.request(
            self.api_base_url + "/auth/v3/tenant_access_token/internal",
            payload={"app_id": self.app_id, "app_secret": self.app_secret},
        )
        if result.get("code") != 0 or not result.get("tenant_access_token"):
            raise RuntimeError("Feishu tenant token request failed")
        self._cached_token = str(result["tenant_access_token"])
        lifetime = max(60, int(result.get("expire") or 7200) - 300)
        self._token_expires_at = time.monotonic() + lifetime
        return self._cached_token

    def _deliver(self, message_id: str, payload: Mapping[str, object]) -> None:
        channel = str(payload.get("channel") or "").lower()
        if channel not in {"feishu", "lark"}:
            raise RuntimeError(f"unsupported Information delivery channel: {channel}")
        event_id = str(payload.get("event_id") or "")
        target = str(payload.get("target") or "")
        body = str(payload.get("body") or "")
        if not event_id or not target or not body:
            raise RuntimeError("Information delivery payload is incomplete")
        encoded_id = urllib.parse.quote(message_id, safe="")
        content = json.dumps({"text": body}, ensure_ascii=False)
        match = _MESSAGE_REF.fullmatch(str(payload.get("thread_ref") or ""))
        if match:
            source_message = urllib.parse.quote(match.group(1), safe="")
            url = f"{self.api_base_url}/im/v1/messages/{source_message}/reply?uuid={encoded_id}"
            request_payload = {"msg_type": "text", "content": content}
        else:
            url = f"{self.api_base_url}/im/v1/messages?receive_id_type=chat_id&uuid={encoded_id}"
            request_payload = {"receive_id": target, "msg_type": "text", "content": content}
        result = self.request(url, payload=request_payload, token=self._token())
        if result.get("code") != 0:
            raise RuntimeError(f"Feishu delivery failed: {result.get('msg', 'unknown error')}")
        platform_message_id = str((result.get("data") or {}).get("message_id") or "")
        self.record_delivery(
            event_id=event_id,
            delivery_id=message_id,
            outcome="delivered",
            receipt_ref=("feishu://message/" + platform_message_id) if platform_message_id else "",
        )

    async def publish(self, *, message_id: str, topic: str,
                      payload: Mapping[str, object]) -> None:
        if not topic.startswith("information.delivery."):
            raise RuntimeError("dispatcher received a non-Information topic")
        await asyncio.to_thread(self._deliver, message_id, payload)


__all__ = ["FeishuInformationDispatcher"]
