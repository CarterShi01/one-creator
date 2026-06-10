#!/usr/bin/env python3
"""Cron heartbeat for the OUTER loop (ADR 0008 发条 · idle 兜底).

活跃态的发条已由 report / kanban_complete 的 piggyback(RECON.pulse)覆盖;本入口只为
"没有 CC 活动时"也有一次重导——reclaim 崩溃/超时的 running 卡 + 周期 promote + 消费 outbox。
**零 spawn**(外环本性)。OC 单写者:只此进程跑 reconcile 心跳。

Usage (crontab / systemd timer,例:每 5 分钟):
    */5 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                 /one-creator/brain-mcp/reconcile_tick.py [board]
不传 board = 当前 board。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reconcile_tools as RECON  # noqa: E402


def main():
    board = sys.argv[1] if len(sys.argv) > 1 else None
    r = RECON.reconcile(board=board)   # real cfg → dispatcher guard reads live config
    print(json.dumps(
        {"board": r["board"], "reclaimed": r["reclaimed"], "promoted": r["promoted"],
         "staged": len(r["staged"]), "needs_routing": len(r["needs_routing"]),
         "surfaced": len(r["surfaced"]), "cursor": r["cursor"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
