#!/usr/bin/env python3
"""lark_notify: send a plain-text Lark notification over pure HTTP, no LLM
involved (Lark is the zero-token notification channel).

Purpose: zero-token Lark push. `send_text` is the channel itself --
`learning-heartbeat.sh`, the `feishu:` command in four workflows, and
`notify_awaiting.py` all go out through it.

Warning: `notify_card` **no longer has any callers**. It used to hang
off the moment a bridge spawned, but the bridge was removed and
external hands switched to a pull model -- there is no "spawn" moment
in a pull model. **The functionality wasn't lost, only the trigger
point moved**: it's now driven by
`offline/housekeeping/notify_awaiting.py`'s periodic scan (see
`docs/design/1-citizens/workitem.md` sec 2.b-1). This function remains as a
generic single-card renderer; the new path uses its `send_text` call.

Can also run standalone as a CLI (for manual testing / sending). Uses
only stdlib (no extra dependencies inside the container).

Dual credential source (works on both host and in the container):
  - Prefers os.environ's LARK_APP_ID / LARK_APP_SECRET /
    LARK_NOTIFY_CHAT_ID (injected via compose in the container);
  - Falls back to parsing a .env file if missing (when run on the host;
    checks ./.env and /one-creator/.env).

CLI:
  python3 lark_notify.py send "text" [chat_id]   send one message (chat_id defaults to LARK_NOTIFY_CHAT_ID)
  python3 lark_notify.py list-chats               list the chats the bot is in (to find a chat_id)
  python3 lark_notify.py test                      send a self-test message to the default chat
"""
import json
import os
import sys
import urllib.request

FEISHU = "https://open.feishu.cn/open-apis"
_ENV_CACHE = None


def _env_file():
    global _ENV_CACHE
    if _ENV_CACHE is not None:
        return _ENV_CACHE
    _ENV_CACHE = {}
    # restructure: this file now lives at brain-mcp/offline/housekeeping/ -> repo root is four levels up (host fallback; container uses /one-creator/.env)
    _repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    for p in ("/one-creator/.env", os.path.join(_repo, ".env")):
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, _, v = line.partition("=")
                        _ENV_CACHE.setdefault(k.strip(), v.strip())
            break
    return _ENV_CACHE


def cred(key):
    """Prefers os.environ, falls back to a .env file."""
    return os.environ.get(key) or _env_file().get(key, "")


def _post(url, payload, token=None):
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token}, method="GET")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def tenant_token():
    """The app identity's (bot's) tenant_access_token."""
    app_id, secret = cred("LARK_APP_ID"), cred("LARK_APP_SECRET")
    if not app_id or not secret:
        raise RuntimeError("缺 LARK_APP_ID / LARK_APP_SECRET(env 或 .env)")
    d = _post(f"{FEISHU}/auth/v3/tenant_access_token/internal", {"app_id": app_id, "app_secret": secret})
    if d.get("code") != 0:
        raise RuntimeError(f"取 tenant_token 失败:code={d.get('code')} msg={d.get('msg')}")
    return d["tenant_access_token"]


def send_text(text, chat_id=None, token=None):
    """Send one text message to chat_id. chat_id defaults to LARK_NOTIFY_CHAT_ID. Returns (ok, detail)."""
    chat_id = chat_id or cred("LARK_NOTIFY_CHAT_ID")
    if not chat_id:
        return False, "缺 LARK_NOTIFY_CHAT_ID(还没配目标会话;先 list-chats 拿 id)"
    token = token or tenant_token()
    d = _post(
        f"{FEISHU}/im/v1/messages?receive_id_type=chat_id",
        {"receive_id": chat_id, "msg_type": "text", "content": json.dumps({"text": text}, ensure_ascii=False)},
        token=token,
    )
    ok = d.get("code") == 0
    return ok, (f"sent msg_id={d.get('data', {}).get('message_id')}" if ok else f"code={d.get('code')} msg={d.get('msg')}")


def list_chats():
    """List the chats the bot is in (name + chat_id), for finding a LARK_NOTIFY_CHAT_ID."""
    d = _get(f"{FEISHU}/im/v1/chats?page_size=50", tenant_token())
    return d.get("data", {}).get("items", [])


def notify_card(card_id, title, assignee, board=None):
    """Used by the bridge: sends a reminder when a card is dispatched to the CC side. On failure it only returns False, never raises (must not be allowed to take down the bridge)."""
    bits = [f"@{assignee}" if assignee else "", f"〔{board}〕" if board else ""]
    text = f"🔔 有卡来了,去 CC 处理\n{' '.join(b for b in bits if b)}\n{title}\n(id {card_id})"
    try:
        ok, detail = send_text(text)
        return ok, detail
    except Exception as e:  # noqa: BLE001 -- a notification failure must never affect custody
        return False, f"notify error: {e}"


def _main(argv):
    if not argv:
        sys.exit(__doc__)
    cmd = argv[0]
    if cmd == "send":
        if len(argv) < 2:
            sys.exit('用法: lark_notify.py send "文本" [chat_id]')
        ok, detail = send_text(argv[1], argv[2] if len(argv) > 2 else None)
        print(("✅ " if ok else "❌ ") + detail)
        sys.exit(0 if ok else 1)
    elif cmd == "list-chats":
        chats = list_chats()
        if not chats:
            print("(bot 不在任何会话里;先把 bot 拉进一个群 / 与它发起单聊)")
        for c in chats:
            print(f"  {c.get('chat_id')}  |  {c.get('name') or '(无名/单聊)'}  |  {c.get('chat_mode')}")
    elif cmd == "test":
        ok, detail = send_text("🔔 lark_notify 自检:这条能收到,通知通道就通了。")
        print(("✅ " if ok else "❌ ") + detail)
        sys.exit(0 if ok else 1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    _main(sys.argv[1:])
