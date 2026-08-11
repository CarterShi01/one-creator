#!/usr/bin/env python3
"""Post idea-factory's daily top 3 to an IM group. Zero tokens, plain HTTP.

Sending reuses the existing lark_notify module, with credentials from .env. The
data source is the idea-factory top3 API, the same endpoint the DMZ proxy uses;
this script only sanitizes for display by stripping control characters and
truncating.

Usage:
  python3 idea_top3_to_lark.py --dry-run     render and print without sending
  python3 idea_top3_to_lark.py [chat_id]     send; chat_id defaults to
                                             IDEA_TOP3_CHAT_ID or LARK_NOTIFY_CHAT_ID
  python3 idea_top3_to_lark.py --list-chats  list the bot's conversations

Hermes cron:
  hermes cron create --schedule "0 9 * * *" --no-agent \
    --script "python3 /one-creator/workflows/scripts/idea_top3_to_lark.py"
"""
import json
import os
import re
import sys
import urllib.request

# Reuse the existing IM sender
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))  # workflows/scripts -> repo root
sys.path.insert(0, os.path.join(_REPO, "brain-mcp", "bridge", "housekeeping"))
import lark_notify  # noqa: E402

IDEA_PAGE = "https://idea.enjoyapier.cloud"       # page a person can open for detail
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _clean(s, n=200):
    """Display sanitizing: strip control characters, collapse whitespace, truncate."""
    txt = _CTRL.sub(" ", str(s if s is not None else ""))
    return re.sub(r"\s+", " ", txt).strip()[:n]


def _dmz_env():
    """Read TOP3_URL / TOP3_KEY from the dmz-proxy .env, sharing its bearer key."""
    env = {}
    p = os.path.join(_REPO, "external", "mcp", "dmz-proxy", ".env")
    if os.path.isfile(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    # os.environ wins, since cron and compose inject there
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
    """Render the top 3 as one text message: a summary plus a clickable link."""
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

    # Target chat: positional arg, then IDEA_TOP3_CHAT_ID, then LARK_NOTIFY_CHAT_ID
    chat_id = next((a for a in argv[1:] if not a.startswith("-")), None) \
        or os.environ.get("IDEA_TOP3_CHAT_ID") or lark_notify.cred("IDEA_TOP3_CHAT_ID") or None
    ok, detail = lark_notify.send_text(text, chat_id)
    print(("✅ " if ok else "❌ ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
