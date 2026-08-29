"""Human/operations CLI host for outbound Lark notifications."""

from __future__ import annotations

import sys

from substrate.tool_access.providers.lark.notification import list_chats, send_text


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "list-chats":
        for chat in list_chats():
            print("%s | %s" % (chat.get("chat_id"), chat.get("name") or "(无名/单聊)"))
        return 0
    if not args or args[0] not in {"send", "test"}:
        print('usage: lark-notification send "text" [chat_id] | list-chats | test',
              file=sys.stderr)
        return 2
    text = args[1] if args[0] == "send" and len(args) > 1 else "🔔 Lark 通知通道自检"
    target = args[2] if args[0] == "send" and len(args) > 2 else None
    ok, detail = send_text(text, target)
    print(("✅ " if ok else "❌ ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
