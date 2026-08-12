#!/usr/bin/env python3
"""idea_top3_to_lark —— 拉 idea-factory 当天 top-3 → 发到飞书群(零 token,纯 HTTP)。

复用现成件:发送走 brain-mcp/offline/housekeeping/lark_notify.py(bot=OrgBot-v1,凭证读 .env)。
数据源 = idea-factory top3 API(与北京 DMZ 代理同端点);本脚本只做展示用的轻量消毒(剥控制字符+截断)。

用法:
  python3 idea_top3_to_lark.py --dry-run          # 只渲染打印,不发送(核对文案用)
  python3 idea_top3_to_lark.py [chat_id]          # 发送;chat_id 默认取 IDEA_TOP3_CHAT_ID / LARK_NOTIFY_CHAT_ID
  python3 idea_top3_to_lark.py --list-chats        # 列出 bot 所在会话(拿目标群 chat_id)

Hermes cron(装好后):
  hermes cron create --schedule "0 9 * * *" --no-agent \
    --script "python3 /one-creator/workflows/scripts/idea_top3_to_lark.py"
"""
import json
import os
import re
import sys
import urllib.request

# 复用现成的飞书发送模块
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))  # workflows/scripts → repo 根
sys.path.insert(0, os.path.join(_REPO, "brain-mcp", "offline", "housekeeping"))
import lark_notify  # noqa: E402

IDEA_PAGE = "https://idea.enjoyapier.cloud"       # 人可点开看详情的页面
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _clean(s, n=200):
    """展示用轻量消毒:剥控制字符 → 折叠空白 → 截断。"""
    txt = _CTRL.sub(" ", str(s if s is not None else ""))
    return re.sub(r"\s+", " ", txt).strip()[:n]


def _dmz_env():
    """从 dmz-proxy 的 .env 读 TOP3_URL / TOP3_KEY(与北京代理共用同一 Bearer key)。"""
    env = {}
    p = os.path.join(_REPO, "external", "mcp", "dmz-proxy", ".env")
    if os.path.isfile(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    # os.environ 优先(cron/compose 注入)
    url = os.environ.get("TOP3_URL") or env.get("TOP3_URL")
    key = os.environ.get("TOP3_KEY") or env.get("TOP3_KEY")
    return url, key


def fetch_top3():
    url, key = _dmz_env()
    if not url or not key:
        raise RuntimeError("缺 TOP3_URL / TOP3_KEY(env 或 external/mcp/dmz-proxy/.env)")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data


def render(data):
    """把 top3 渲染成一条飞书文本消息(简述 + 可点开链接)。"""
    date = _clean(data.get("date"), 20)
    top3 = (data.get("top3") or [])[:3]
    lines = [f"💡 Idea Factory 今日 Top3 · {date}", ""]
    for t in top3:
        rank = t.get("rank", "?")
        title = _clean(t.get("title"), 60)
        one = _clean(t.get("one_liner"), 120)
        score = t.get("score", "")
        lines.append(f"{rank}. {title}(评分 {score})")
        if one:
            lines.append(f"   {one}")
    lines.append("")
    lines.append(f"👉 点开看全部详情:{IDEA_PAGE}")
    return "\n".join(lines)


def main(argv):
    if "--list-chats" in argv:
        for c in lark_notify.list_chats():
            print(f"  {c.get('chat_id')}  |  {c.get('name') or '(无名/单聊)'}")
        return 0

    data = fetch_top3()
    text = render(data)

    if "--dry-run" in argv:
        print("──────── DRY RUN(不发送)────────")
        print(text)
        print("─────────────────────────────────")
        return 0

    # 目标群:命令行位置参数 > IDEA_TOP3_CHAT_ID > LARK_NOTIFY_CHAT_ID(lark_notify 默认)
    chat_id = next((a for a in argv[1:] if not a.startswith("-")), None) \
        or os.environ.get("IDEA_TOP3_CHAT_ID") or lark_notify.cred("IDEA_TOP3_CHAT_ID") or None
    ok, detail = lark_notify.send_text(text, chat_id)
    print(("✅ " if ok else "❌ ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
