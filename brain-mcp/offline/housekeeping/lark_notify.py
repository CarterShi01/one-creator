#!/usr/bin/env python3
"""lark_notify —— 不经 LLM、纯 HTTP 给飞书发一条文本通知(ADR 0018:飞书=零 token 通知通道)。

用途:零 token 飞书推送。`send_text` 是通道本体 —— `learning-heartbeat.sh`、
四个 workflow 的 `feishu:` 命令、以及 `notify_awaiting.py` 都经它出去。

⚠️ 2026-08-11:`notify_card` **不再有调用方**。它原本挂在 bridge spawn 那一刻,
而 bridge 已随 ADR 0110/0111 删除、外部手改成拉模型 —— 拉模型里没有"spawn"这个时刻。
**功能没丢,触发点换了**:改由 `offline/housekeeping/notify_awaiting.py` 周期扫描
(见 `docs/design/execution-model.md` §2.b-1)。本函数保留为通用单卡渲染件,
新路径用的是它那条 `send_text`。
也可独立当 CLI 跑(联调 / 手动发)。只用 stdlib(容器里无额外依赖)。

凭证双源(host 与容器都能用):
  - 优先读 os.environ 的 LARK_APP_ID / LARK_APP_SECRET / LARK_NOTIFY_CHAT_ID(容器经 compose 注入);
  - 缺则回退解析 .env 文件(host 上跑时;查 ./.env 与 /one-creator/.env)。

CLI:
  python3 lark_notify.py send "文本" [chat_id]   发一条(chat_id 默认取 LARK_NOTIFY_CHAT_ID)
  python3 lark_notify.py list-chats               列出 bot 所在的会话(拿 chat_id 用)
  python3 lark_notify.py test                      发一条自检消息到默认 chat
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
    # restructure: 本文件现在 brain-mcp/offline/housekeeping/ → repo 根上溯四级(host 兜底;容器用 /one-creator/.env)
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
    """os.environ 优先,回退 .env 文件。"""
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
    """app 身份(bot)的 tenant_access_token。"""
    app_id, secret = cred("LARK_APP_ID"), cred("LARK_APP_SECRET")
    if not app_id or not secret:
        raise RuntimeError("缺 LARK_APP_ID / LARK_APP_SECRET(env 或 .env)")
    d = _post(f"{FEISHU}/auth/v3/tenant_access_token/internal", {"app_id": app_id, "app_secret": secret})
    if d.get("code") != 0:
        raise RuntimeError(f"取 tenant_token 失败:code={d.get('code')} msg={d.get('msg')}")
    return d["tenant_access_token"]


def send_text(text, chat_id=None, token=None):
    """给 chat_id 发一条文本。chat_id 默认取 LARK_NOTIFY_CHAT_ID。返回 (ok, detail)。"""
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
    """列出 bot 所在的会话(name + chat_id),用于拿 LARK_NOTIFY_CHAT_ID。"""
    d = _get(f"{FEISHU}/im/v1/chats?page_size=50", tenant_token())
    return d.get("data", {}).get("items", [])


def notify_card(card_id, title, assignee, board=None):
    """bridge 用:有卡派到 CC 侧时发的提醒。失败只返回 False,绝不抛(不许拖垮 bridge)。"""
    bits = [f"@{assignee}" if assignee else "", f"〔{board}〕" if board else ""]
    text = f"🔔 有卡来了,去 CC 处理\n{' '.join(b for b in bits if b)}\n{title}\n(id {card_id})"
    try:
        ok, detail = send_text(text)
        return ok, detail
    except Exception as e:  # noqa: BLE001 — 通知失败绝不能影响代持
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
