#!/usr/bin/env python3
"""Zero-token outbound Lark notification adapter (stdlib only)."""
from __future__ import annotations

import json
import os
import sys
import urllib.request

FEISHU = "https://open.feishu.cn/open-apis"
_ENV_CACHE: dict[str, str] | None = None


def _env_file() -> dict[str, str]:
    global _ENV_CACHE
    if _ENV_CACHE is not None:
        return _ENV_CACHE
    _ENV_CACHE = {}
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for path in ("/one-creator/.env", os.path.join(repo, ".env")):
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    _ENV_CACHE.setdefault(key.strip(), value.strip())
        break
    return _ENV_CACHE


def cred(key: str) -> str:
    return os.environ.get(key) or _env_file().get(key, "")


def _request(url: str, *, payload: dict | None = None, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=body, headers=headers,
                                     method="POST" if body is not None else "GET")
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def tenant_token() -> str:
    app_id, secret = cred("LARK_APP_ID"), cred("LARK_APP_SECRET")
    if not app_id or not secret:
        raise RuntimeError("缺 LARK_APP_ID / LARK_APP_SECRET(env 或 .env)")
    result = _request(f"{FEISHU}/auth/v3/tenant_access_token/internal",
                      payload={"app_id": app_id, "app_secret": secret})
    if result.get("code") != 0:
        raise RuntimeError("取 tenant token 失败:code=%s msg=%s" %
                           (result.get("code"), result.get("msg")))
    return str(result["tenant_access_token"])


def send_text(text: str, chat_id: str | None = None, token: str | None = None) -> tuple[bool, str]:
    target = chat_id or cred("LARK_NOTIFY_CHAT_ID")
    if not target:
        return False, "缺 LARK_NOTIFY_CHAT_ID"
    result = _request(
        f"{FEISHU}/im/v1/messages?receive_id_type=chat_id",
        payload={"receive_id": target, "msg_type": "text",
                 "content": json.dumps({"text": text}, ensure_ascii=False)},
        token=token or tenant_token(),
    )
    ok = result.get("code") == 0
    detail = ("sent msg_id=%s" % (result.get("data") or {}).get("message_id") if ok
              else "code=%s msg=%s" % (result.get("code"), result.get("msg")))
    return ok, detail


def list_chats() -> list[dict]:
    result = _request(f"{FEISHU}/im/v1/chats?page_size=50", token=tenant_token())
    return list((result.get("data") or {}).get("items") or [])


def main(argv: list[str] | None = None) -> int:
    args = list(argv or sys.argv[1:])
    if args and args[0] == "list-chats":
        for chat in list_chats():
            print("%s | %s" % (chat.get("chat_id"), chat.get("name") or "(无名/单聊)"))
        return 0
    if not args or args[0] not in {"send", "test"}:
        print('usage: lark.py send "text" [chat_id] | list-chats | test', file=sys.stderr)
        return 2
    text = args[1] if args[0] == "send" and len(args) > 1 else "🔔 Lark 通知通道自检"
    target = args[2] if args[0] == "send" and len(args) > 2 else None
    ok, detail = send_text(text, target)
    print(("✅ " if ok else "❌ ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
