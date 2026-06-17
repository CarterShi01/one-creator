#!/usr/bin/env python3
"""brain-mcp · MCP server — one-creator's brain, exposed to Claude Code over MCP.

三层纵切(docs/design/interaction-alignment.md §9):本文件 = **瘦装配器**,按 persona 条件注册
L2 意图模块;所有 `@mcp.tool()` 意图体住在能力模块(work_api/team_api/learn_api/recall_api/cockpit_api),
各模块薄包装 L3 原生适配层(kanban_tools/team_tools/routing/memory_tools/notebook_tools/reflux/
housekeeping/plan_tools)。**手永不经 MCP 改 board 控制态**(complete/block 归 bridge 原生,ADR 0010)。

PROJECT SCOPING (ADR 0004): "project" 是唯一作用域轴。每个卡工具从请求的 project 解析目标 board —
explicit project/board > MCP roots/list(CC 启动目录 → git 仓根 → slug)> error。

PERSONA (ADR 0011 失明):env `OC_MCP_PERSONA`(默认 hand)。
  hand        → 只注册执行意图(work_*/learn_deposit/recall_*,9 个);整板/team/原语连出现都不出现。
  orchestrator→ 上面 + team_*(规划)+ 降级原语(座舱手动)。第二实例 :8932 跑此 persona。

Transport (OC_MCP_TRANSPORT):
  stdio (default) — same-host / selftest.
  http            — streamable-HTTP for ROAMING CC, bound to Ubuntu Tailscale IP (zero public surface).
Run (service):  OC_MCP_TRANSPORT=http python /one-creator/brain-mcp/server.py
Wire (once):    claude mcp add --scope user brain-mcp --transport http http://<TS_IP>:8930/mcp
"""
import asyncio
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local import
import persona as PERSONA  # noqa: E402  (ADR 0011: persona 决定注册哪一层)
import work_api  # noqa: E402   (EXECUTE 纵切)
import learn_api  # noqa: E402  (LEARN 纵切)
import recall_api  # noqa: E402 (RECALL 横切只读)
import team_api  # noqa: E402   (ORCHESTRATE 纵切,cockpit-only)
import cockpit_api  # noqa: E402 (降级原语 + 家务,cockpit-only)

from mcp.server.fastmcp import FastMCP  # noqa: E402

_TRANSPORT = os.environ.get("OC_MCP_TRANSPORT", "stdio").lower()
_HOST = os.environ.get("OC_MCP_HOST", "127.0.0.1")
_PORT = int(os.environ.get("OC_MCP_PORT", "8930"))


# ── BUG-6 fix: offload blocking Zone-0 data ops off the single asyncio event loop ──
# FastMCP runs `async def` tools ON the event loop. A handler that blocks there
# (a SQLite write waiting on a board-db lock up to busy_timeout, slow file/HTTP I/O)
# head-of-line-blocks the WHOLE MCP server → unrelated concurrent calls hang too.
# `_io` runs the blocking sync call in a worker thread (loop stays responsive) and
# retries transient `database is locked` (pairs with a shorter busy_timeout, T1).
# 注入给各能力模块的 register(io=_io),意图体统一经它跑阻塞调用。
async def _io(fn, *args, **kwargs):
    last = None
    for attempt in range(3):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except sqlite3.OperationalError as e:  # noqa: PERF203
            last = e
            if "database is locked" in str(e).lower() and attempt < 2:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            raise
    raise last


mcp = FastMCP("brain-mcp", host=_HOST, port=_PORT)

# ── 条件注册(三层纵切的焊点)──────────────────────────────────────────────────
# 手 + 座舱共有:执行意图(work_*)、学习回流(learn_deposit)、只读召回(recall_*)。
_per = PERSONA.persona()
work_api.register(mcp, io=_io, persona=_per)
learn_api.register(mcp, io=_io, persona=_per)
recall_api.register(mcp, io=_io, persona=_per)
# 仅 founder 座舱(orchestrator):规划面(team_*)+ 降级原语/家务。手 persona 干脆不注册 →
# thin 手 `tools/list` = 恰好 9 个执行意图,降级工具连出现都不出现(ADR 0011 失明在 wire 上成立)。
if PERSONA.is_orchestrator():
    team_api.register(mcp, io=_io, persona=_per)
    cockpit_api.register(mcp, io=_io, persona=_per)


if __name__ == "__main__":
    if _TRANSPORT == "http":
        mcp.run(transport="streamable-http")   # 服务:漫游 CC 经 tailnet 连
    else:
        mcp.run()                              # stdio:同机 / selftest
