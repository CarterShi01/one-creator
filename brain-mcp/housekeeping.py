"""brain-mcp · housekeeping — the deterministic remnant of the RETIRED reconcile outer loop.

ADR 0009 退役了 headless 自动 reconcile 编排环(它其实是偷偷造的第二个编排器)。**编排**(路由
discovery、re-plan)归 **Hermes chat**(它是 ① 编排环、board 的唯一控制写者)。这里只留**确定性、
可幂等重复、零编排、零 spawn** 的杂活,供 Hermes 调用或 housekeeping_tick.py(cron)在 idle 时跑:

  - release_stale_claims : 崩溃/超时的 running → 退回 ready(关掉自动派发后无人 reclaim 的那块)。
  - recompute_ready      : 父卡 done → promote todo→ready 的周期兜底(普通完成链 complete_task 已 promote,
                           这里兜崩溃 reclaim 与非完成路径)。

手→board 的反馈仍走 outbox(kanban_tools.report/emit_event/events_since);它被 **Hermes 读**(对话中
原生读 board/events)或外层 poller 推送,**不再被 headless tick 消费**。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports
import kanban_tools as K  # noqa: E402

def _kb():
    import hermes_native  # ADR 0033:经反腐层取 kanban_db(唯一 import 站点;path 设置归它)
    return hermes_native.kb()


def sweep_runaway_cards(*, board=None, db_path=None, notify=True):
    """Block + lark-notify remote-hand running cards that exceeded ``max_runtime_seconds``.

    Sprint 1.A(Tier S 兜底硬上限):Hermes 原生 ``enforce_max_runtime``(kanban_db:5125)只处理
    本机 ``worker_pid``(SIGTERM→SIGKILL→ready)。OC bridge 撑起的远程 CC 手没有本机 PID,
    Hermes 杀不到 — 也无法靠 work_alive cooperative cancel(手陷 LLM 死循环就不轮询)。
    这里兜底:扫 ``status=running && worker_pid IS NULL && elapsed > max_runtime_seconds`` →
    ``kb.block_task`` + outbox 事件 + lark 通知。

    Zero spawn / zero orchestration(ADR 0009 哲学,与 release_stale_claims 同档)。
    ``notify=False`` 用于测试(避免真发飞书)。Returns {scanned, blocked, notified, errors}.
    """
    import time
    kb = _kb()
    blocked: list[dict] = []
    errors: list[str] = []
    notified = 0
    with K._open(board, db_path) as conn:
        now = int(time.time())
        rows = conn.execute(
            "SELECT t.id, t.assignee, t.title, t.max_runtime_seconds, "
            "       COALESCE(r.started_at, t.started_at) AS active_started_at, "
            "       t.current_run_id "
            "  FROM tasks t "
            "  LEFT JOIN task_runs r ON r.id = t.current_run_id "
            " WHERE t.status = 'running' "
            "   AND t.max_runtime_seconds IS NOT NULL "
            "   AND t.worker_pid IS NULL "  # 远程手判据:bridge 撑起的不挂本机 PID
            "   AND COALESCE(r.started_at, t.started_at) IS NOT NULL "
        ).fetchall()
        scanned = len(rows)
        for row in rows:
            tid = row["id"]
            elapsed = now - int(row["active_started_at"])
            limit = int(row["max_runtime_seconds"])
            if elapsed < limit:
                continue
            payload = {"reason": "runaway_timeout", "elapsed_seconds": elapsed,
                       "limit_seconds": limit, "scope": "remote-hand"}
            try:
                ok = kb.block_task(
                    conn, tid,
                    reason=f"runaway: elapsed {elapsed}s > limit {limit}s (remote hand, no PID to kill)",
                    expected_run_id=row["current_run_id"],
                )
                if not ok:
                    continue  # 状态可能已变(竞态),跳过
            except Exception as e:  # noqa: BLE001
                errors.append(f"block {tid}: {e}")
                continue
            try:
                # outbox 事件(Hermes 下一轮自然读到决定怎么处理)
                # kind=blocked 是 OUTBOX_KINDS 中语义最贴近的(卡已转 blocked);
                # payload.reason='runaway_timeout' 让 Hermes 区分超时 block vs 一般 block。
                K.emit_event(tid, "blocked", payload=payload, by="housekeeping",
                             board=board, db_path=db_path)
            except Exception as e:  # noqa: BLE001
                errors.append(f"emit {tid}: {e}")
            blocked.append({"id": tid, "title": row["title"], "elapsed_seconds": elapsed,
                            "limit_seconds": limit, "assignee": row["assignee"]})
    # lark 通知出锁外(失败绝不影响 sweep,与 bridge.notify_card 同 philosophy)
    if notify and blocked:
        try:
            from lark_notify import send_text  # noqa: PLC0415 — defer import for offline tests
            for b in blocked:
                text = (f"⏱️ 远程手卡跑飞被 housekeeping 兜底 block\n"
                        f"〔{K._label(board, db_path)}〕@{b['assignee'] or '?'}\n"
                        f"{b['title']}\n"
                        f"耗 {b['elapsed_seconds']}s > 限 {b['limit_seconds']}s\n"
                        f"(id {b['id']})")
                try:
                    ok, _ = send_text(text)
                    if ok:
                        notified += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(f"lark send: {e}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"lark import: {e}")
    return {"board": K._label(board, db_path),
            "scanned": scanned, "blocked": len(blocked),
            "blocked_cards": blocked,
            "notified": notified, "errors": errors,
            "note": "sweep_runaway_cards(Sprint 1.A):远程手超 max_runtime_seconds → block + lark。"
                    "本机 worker_pid 卡由 Hermes enforce_max_runtime 处理(SIGTERM→ready)。"}


def sweep_mcp_health(*, notify=True, timeout=3):
    """Sprint 4.E:扫 team/tools.yaml 里 transport=http 的 MCP 端点连通性(TCP-only,不发 HTTP),
    挂的端点 lark 通知。Zero spawn / 零编排(ADR 0009 哲学,与 release_stale_claims 同档)。

    判定:socket.create_connection((host,port), timeout=3) — 端点能 TCP 三次握手 = 健康。
    HEAD/GET 探测会撞许多 MCP server 不接受非 MCP 请求,改用纯 TCP。
    端点含未解析 ${ENV} → 跳过(开发态正常,不算 down)。
    """
    import socket
    import urllib.parse
    try:
        import yaml  # noqa: PLC0415 — defer import
    except ImportError:
        return {"error": "PyYAML not installed", "checked": 0, "down": 0,
                "down_endpoints": [], "errors": [], "notified": 0}
    here = os.path.dirname(os.path.abspath(__file__))
    tools_yaml = os.path.normpath(os.path.join(here, "..", "team", "tools.yaml"))
    if not os.path.isfile(tools_yaml):
        return {"error": f"tools.yaml not found at {tools_yaml}",
                "checked": 0, "down": 0, "down_endpoints": [], "errors": [], "notified": 0}
    cfg = yaml.safe_load(open(tools_yaml, encoding="utf-8")) or {}
    tools = cfg.get("tools", {}) or {}

    checked = 0
    down: list[dict] = []
    skipped: list[dict] = []
    errors: list[str] = []
    for name, t in tools.items():
        if (t.get("transport") or "").lower() != "http":
            continue
        ep = (t.get("endpoint") or "").strip()
        # 渲染 ${VAR} env(简易,只支持 ${VAR} 形式)
        for k, v in os.environ.items():
            ep = ep.replace(f"${{{k}}}", v)
        if not ep or "${" in ep:
            skipped.append({"name": name, "reason": "unresolved env in endpoint", "endpoint": ep})
            continue
        try:
            url = urllib.parse.urlparse(ep)
            host = url.hostname
            port = url.port or (443 if url.scheme == "https" else 80)
            if not host:
                errors.append(f"{name}: no host in {ep}")
                continue
            checked += 1
            s = socket.create_connection((host, port), timeout=timeout)
            s.close()
        except Exception as e:  # noqa: BLE001
            down.append({"name": name, "endpoint": ep, "error": str(e)})
    # lark 通知(失败绝不影响 sweep)
    notified = 0
    if notify and down:
        try:
            from lark_notify import send_text  # noqa: PLC0415 — defer import
            text = ("🔴 MCP 端点连通巡检 sweep_mcp_health(Sprint 4.E)发现 down:\n"
                    + "\n".join(f"  · {d['name']} → {d['endpoint']}\n    err: {d['error']}"
                                for d in down))
            try:
                ok, _ = send_text(text)
                if ok:
                    notified = 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"lark send: {e}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"lark import: {e}")
    return {"checked": checked, "down": len(down), "down_endpoints": down,
            "skipped": skipped, "errors": errors, "notified": notified,
            "note": "MCP 端点连通巡检(Sprint 4.E):TCP-only,${ENV} 未解析→ skip 不算 down。"
                    "降级时 lark 通知,housekeeping 不改 board / 不 spawn(ADR 0009)。"}


def sweep(*, board=None, db_path=None):
    """One housekeeping pass: reclaim crashed/stale running + promote dependency-ready todos
    + block runaway remote-hand cards. Zero spawn, NO orchestration, idempotent.
    Returns {reclaimed, promoted, runaway_*}."""
    kb = _kb()
    with K._open(board, db_path) as conn:
        reclaimed = kb.release_stale_claims(conn)
        promoted = kb.recompute_ready(conn)
    runaway = sweep_runaway_cards(board=board, db_path=db_path)
    mcp_h = sweep_mcp_health()
    return {"board": K._label(board, db_path), "reclaimed": reclaimed, "promoted": promoted,
            "runaway_blocked": runaway["blocked"],
            "runaway_notified": runaway["notified"],
            "runaway_errors": runaway["errors"],
            "mcp_checked": mcp_h.get("checked", 0),
            "mcp_down": mcp_h.get("down", 0),
            "mcp_down_endpoints": mcp_h.get("down_endpoints", []),
            "note": "housekeeping(ADR 0009):reclaim 崩溃/超时卡 + promote 依赖就绪;零 spawn、无编排。"
                    "discovery 路由 / re-plan 归 Hermes chat。Sprint 1.A:远程手 runaway → block+lark。"
                    "Sprint 4.E:MCP 端点连通巡检 → down 时 lark+不改 board。"}
