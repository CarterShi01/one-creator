"""brain-mcp · kanban tools — one-creator's brain exposed to Claude Code over MCP.

PURE functions (no MCP framework) so they're unit-testable offline. They wrap
``hermes_cli.kanban_db`` — the SAME module the webui kanban panel and the
dispatcher import — so the board stays a single source of truth (no second task
store, per docs/research/hermes-team-research.md "不是 spawn agent,是所有权/状态追踪").

COST DISCIPLINE (ADR 0002): every function here is a DATA operation (Zone 0) —
it reads/writes the kanban SQLite, it NEVER calls a model. Reasoning stays in
interactive CC (② flat Max) or, later, Hermes-on-LKEAP "think" tools (① cheap).
**This module must never invoke `claude -p` (③).**
"""
import json
import os
import sys

# ADR 0033:kanban_db 只经反腐层 hermes_native(唯一 import 站点);path 设置也归它。
import hermes_native  # noqa: E402
kb = hermes_native.kb()  # eager(本模块原本就 eager;裸 host 无 hermes 时由调用方 try/except 兜)


def _open(board=None, db_path=None):
    """Open a kanban connection that auto-closes. db_path overrides board (tests)."""
    p = kb.Path(db_path) if db_path else None
    return kb.connect_closing(p, board=board)


def _label(board, db_path):
    if board:
        return board
    if db_path:
        return "(db_path)"
    return kb.get_current_board()


def board_known(slug):
    """True if `slug` is an EXISTING board (not merely one connect() would auto-create).
    The project resolver's alignment guard uses this so an auto-resolved slug that
    Hermes doesn't have surfaces loudly instead of silently spawning a divergent board.db
    (脑侧 board 是人显式建的;手侧目录派生的 slug 不匹配 = 串库)."""
    try:
        if slug == kb.DEFAULT_BOARD:   # legacy default DB lives at root; always "known"
            return True
        return bool(kb.board_exists(slug))
    except Exception:
        return None  # can't check (offline/no hermes_cli) → caller must not guard


def known_boards():
    """Existing board slugs, for the guard's error message. Best-effort ([] on failure)."""
    try:
        return [(b.get("slug") if isinstance(b, dict) else str(b)) for b in kb.list_boards()]
    except Exception:
        return []


def _brief(t):
    return {"id": t.id, "title": t.title, "assignee": t.assignee,
            "status": t.status, "priority": t.priority}


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    """List READY cards — the work queue CC pulls from. Optional assignee filter."""
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status="ready", assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "ready": [_brief(t) for t in tasks]}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None):
    """List cards by STATUS (None=all): ready / blocked / running / done / triage / …
    The general queue view — lets CC see blocked / in-progress cards, not just ready."""
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status=status, assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "status": status or "all",
                "count": len(tasks), "cards": [_brief(t) for t in tasks]}


def boards():
    """List all boards + which is current, so CC can discover/choose a board."""
    try:
        current = kb.get_current_board()
    except Exception:
        current = None
    out = []
    for b in kb.list_boards():
        slug = (b.get("slug") if isinstance(b, dict) else str(b)) or ""
        item = {"slug": slug, "current": slug == current}
        if isinstance(b, dict):
            if b.get("name"):
                item["name"] = b["name"]
            if b.get("archived"):
                item["archived"] = True
        out.append(item)
    return {"current": current, "boards": out}


def get(task_id, board=None, db_path=None):
    """Full card = native ``build_worker_context`` (the EXACT 6-item brief a native LLM
    worker receives) + structured fields.

    ★ The ``context`` field reuses ``kb.build_worker_context`` so the human-driven bridge CC
    and a native LLM worker read IDENTICAL context — title, body(8KB), prior attempts,
    structured handoff of every done parent, cross-task role history, comment thread,
    attachments. No drift between the two execution paths. Structured fields below are kept
    for programmatic callers and back-compat.
    """
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, task_id)
        if not t:
            return {"error": f"unknown task {task_id}"}
        parents = [{"id": pid, "result": res}
                   for pid, res in kb.parent_results(conn, task_id)]
        comments = [{"author": c.author, "body": c.body}
                    for c in kb.list_comments(conn, task_id)]
        # attachments: metadata only — ``stored_path`` is brain-host-absolute and useless to a
        # REMOTE hand; fetch the bytes via ``attachment_get()`` over MCP instead (no dir mount).
        atts = [{"filename": a.filename, "content_type": a.content_type, "size": a.size}
                for a in kb.list_attachments(conn, task_id)]
        try:
            context = kb.build_worker_context(conn, task_id)   # the full native 6-item brief
        except Exception as e:  # never break get() on a context-render hiccup
            context = f"(build_worker_context unavailable: {e})"
        # Sprint 1.B(Tier S 省 input cost):cache hint — 让 Anthropic prompt cache 命中 stable
        # prefix。生效路径有二:① Hermes 原生 worker 的 anthropic_adapter.py:1737 已支持把 message
        # 级 cache_control dict 透传到 tool_result block(adapter 在收到 MCP result 后,conversation_
        # loop 需把本字段提到 message 级);② CC 客户端透传待 Anthropic SDK / MCP spec 升级一并接。
        # 即使两条都未接,此字段无害(FastMCP 序列化进 JSON text,不直接到 API messages)。
        # 同卡同 attempt 内反复读(5-min TTL)是当下最稳的命中场景。
        return {"id": t.id, "title": t.title, "body": t.body,
                "assignee": t.assignee, "status": t.status, "priority": t.priority,
                "result": getattr(t, "result", None),
                "skills": list(getattr(t, "skills", None) or []),
                "parents": parents, "comments": comments,
                "attachments": atts, "context": context,
                "cache_control": {"type": "ephemeral"}}


_ATTACH_MAX_BYTES = 2 * 1024 * 1024  # 2 MB cap when streaming an attachment over MCP


def attachment_get(task_id, filename, board=None, db_path=None, max_bytes=_ATTACH_MAX_BYTES):
    """Fetch one attachment's BYTES over MCP — closes the REMOTE-hand attachment gap.

    ``build_worker_context`` surfaces attachments by their brain-host-absolute ``stored_path``,
    which a hand on ANOTHER machine cannot read. brain-mcp runs ON the brain host where the
    blob lives, so it reads the file and returns the content here — the remote CC fetches over
    the same tailnet MCP channel, no attachments-dir mount needed. Text → utf-8 string; binary
    → base64. Capped at ``max_bytes`` (raise it or mount the dir for bigger blobs).
    """
    import base64
    with _open(board, db_path) as conn:
        match = next((a for a in kb.list_attachments(conn, task_id) if a.filename == filename), None)
    if not match:
        return {"error": f"no attachment {filename!r} on task {task_id}"}
    path = match.stored_path
    if not os.path.isfile(path):
        return {"error": f"attachment blob missing on brain host: {path} "
                         f"(stored_path unreadable — check kanban attachments dir)"}
    size = os.path.getsize(path)
    if size > max_bytes:
        return {"error": f"attachment {filename!r} is {size} B > cap {max_bytes} B; "
                         f"raise max_bytes or mount the attachments dir", "size": size}
    raw = open(path, "rb").read()
    meta = {"filename": filename, "content_type": match.content_type, "size": size}
    try:
        return {**meta, "encoding": "utf-8", "content": raw.decode("utf-8")}
    except UnicodeDecodeError:
        return {**meta, "encoding": "base64", "content": base64.b64encode(raw).decode("ascii")}


def claim(task_id, board=None, claimer="claude-code", db_path=None):
    """Atomically take a ready card (ready->running) so CC owns it. Returns **run_id** —
    carry it as expected_run_id in complete/report and poll it via check_run, so a
    superseded (archived/reclaimed/re-planned) run's completion bounces off Hermes's
    run-id guard (ADR 0010 一致性接缝)。"""
    with _open(board, db_path) as conn:
        t = kb.claim_task(conn, task_id, claimer=claimer)
        if not t:
            return {"ok": False, "reason": "not ready or already claimed"}
        return {"ok": True, "status": t.status, "run_id": getattr(t, "current_run_id", None)}


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """Append a progress/decision note to the card (audit trail)."""
    with _open(board, db_path) as conn:
        cid = kb.add_comment(conn, task_id, author, body)
        return {"ok": True, "comment_id": cid}


def complete(task_id, result, summary=None, metadata=None, expected_run_id=None,
             board=None, db_path=None):
    """Finish a card (->done). Pass expected_run_id (from claim) so a superseded run's
    completion is ATOMICALLY REJECTED by Hermes's run-id guard (complete_task WHERE
    current_run_id=? ) — a cancelled/re-planned hand's late completion writes nothing.

    Sprint 2.F+S2(指针化 handoff):metadata 是 free-form dict(典型 ``{'confidence': 0.85,
    'evidence_refs': ['git://...', 'kanban://...']}``)→ 经 kb.complete_task 落 task_runs.metadata,
    build_worker_context 第 4 段自动注入下游子卡(``_metadata_: ...`` 段),子卡按 confidence 阈值
    lazy-load evidence。**handoff 不再是单根 summary 字符串,trace 经引用透传不丢。**"""
    with _open(board, db_path) as conn:
        ok = kb.complete_task(conn, task_id, result=result, summary=summary, metadata=metadata,
                              expected_run_id=expected_run_id)
        if not ok and expected_run_id is not None:
            return {"ok": False, "stale": True,
                    "reason": "run superseded — 卡已被撤销/改/reclaim,完成被 run-id 守卫拒绝(无过期写入)"}
        return {"ok": bool(ok)}


def cancel(task_id, board=None, db_path=None):
    """Supersede/cancel a card (-> archived):关闭其 run(current_run_id→NULL),于是任何在飞外部手
    的晚到完成都会撞 run-id 守卫弹回,并 recompute 解阻依赖。这是外部手 cancel 通道的【板侧】半边;
    【手侧】半边是 check_run(手轮询自停)。注:archive 不杀远程进程,只让其结果作废。"""
    with _open(board, db_path) as conn:
        ok = kb.archive_task(conn, task_id)
    return {"ok": bool(ok),
            "note": ("已 supersede(archived);run 关闭,过期完成将被拒。外部手靠 check_run 自停。"
                     if ok else "卡不存在或已 archived")}


def check_run(task_id, run_id, board=None, db_path=None):
    """外部手的 cooperative-cancel 信号(run-scoped)。手在内环 checkpoint 轮询本接口;alive=False
    ⇒ 它的 run 已被 supersede(archived/reclaim/re-plan)⇒ **停手**(它的完成反正会被弹)。这是远程
    手的拉式 cancel 通道(Hermes 原生只 SIGKILL host-local worker,够不到远程手)。"""
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, task_id)
    if not t:
        return {"alive": False, "reason": "task gone (deleted)"}
    cur = getattr(t, "current_run_id", None)
    alive = bool(t.status == "running" and run_id is not None and cur == run_id)
    return {"alive": alive, "status": t.status, "current_run_id": cur,
            "reason": ("ok — 继续" if alive else
                       f"superseded: status={t.status}, current_run_id={cur}≠你的 {run_id} → 停手")}


def block(task_id, reason, expected_run_id=None, board=None, db_path=None):
    """Block on the HITL gate / uncertainty (->blocked). CC stops, founder decides. Pass
    expected_run_id (like complete) so a superseded run's block is atomically REJECTED by the
    run-id guard — never block a run you no longer own (bridge: don't sever a reclaimed run)."""
    with _open(board, db_path) as conn:
        ok = kb.block_task(conn, task_id, reason=reason, expected_run_id=expected_run_id)
        if not ok and expected_run_id is not None:
            return {"ok": False, "stale": True,
                    "reason": "run superseded — block 被 run-id 守卫拒绝(无过期写入)"}
        return {"ok": bool(ok)}


def create(title, assignee=None, body=None, board=None, db_path=None, skills=None):
    """Create (stage) a card — low-level primitive (Hermes orchestrates via its own native
    kanban; this is used internally / by selftests). Hands don't create cards (ADR 0009).

    ``skills`` tags the card (e.g. [DISCUSS_SKILL]) so the patched dispatcher routes it to the
    handoff worker (bridge → discuss driver) instead of a native LLM worker (_handoff_worker_argv)."""
    if not (title or "").strip():
        return {"error": "empty title"}
    with _open(board, db_path) as conn:
        tid = kb.create_task(conn, title=title.strip(), body=body, assignee=assignee, skills=skills)
        return {"ok": True, "id": tid, "assignee": assignee, "skills": list(skills or []),
                "board": _label(board, db_path)}


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    """List cards whose assignee is one of `roles` (a human-driven hand lists the cards for
    every role whose hand == that executor; read-only pick, not autonomous pull — ADR 0014)."""
    rs = set(roles or [])
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status=status, limit=200)
    out = [_brief(t) for t in tasks if t.assignee in rs][:limit]
    return {"board": _label(board, db_path), "roles": sorted(rs),
            "status": status, "count": len(out), "cards": out}


# ── OUTBOX (ADR 0008):内环自陈事件流。task_events 本就是 append-only 事件日志,直接当 outbox。
#    内环只写"关于自己这张卡的事实"(worker 报状态),外环 reconcile 单写者消费并 reconcile 成结构。
OUTBOX_KINDS = {"status", "done", "fail", "blocked", "discovery", "gate"}


def emit_event(card, kind, payload=None, by=None, crosses=None, suggest_role=None,
               target_project=None, idempotency_key=None, run_id=None, board=None, db_path=None):
    """内环 OUTBOX 上报(ADR 0008 表 A):往卡的事件日志追加一条自陈、幂等事件。Zone 0,无模型。
    内环永不改 board 结构——只投事件;结构变更由外环 reconcile(单写者)做。run_id 让事件 run-scoped
    (ADR 0010):报告挂在你 claim 时拿到的 run 上,run 被 supersede 后可据此识别为过期。
    kind ∈ OUTBOX_KINDS;discovery 用 crosses(role/project)+ suggest_role/target_project 标路由意图。"""
    if kind not in OUTBOX_KINDS:
        return {"error": f"kind must be one of {sorted(OUTBOX_KINDS)}"}
    pl = dict(payload or {})
    for k, v in (("by", by), ("crosses", crosses), ("suggest_role", suggest_role),
                 ("target_project", target_project), ("idempotency_key", idempotency_key)):
        if v is not None:
            pl[k] = v
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, card)
        if not t:
            return {"error": f"unknown card {card}"}
        if idempotency_key:  # 幂等:同 key 已在本卡发过 → no-op(安全重发)
            for ev in kb.list_events(conn, card):
                if (ev.payload or {}).get("idempotency_key") == idempotency_key:
                    return {"ok": True, "event_id": ev.id, "kind": kind, "dedup": True}
        with kb.write_txn(conn):
            kb._append_event(conn, card, kind, pl, run_id=run_id)
            eid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    return {"ok": True, "event_id": eid, "kind": kind, "run_id": run_id}


def board_digest(board=None, since_event_id=0, db_path=None, limit=20):
    """A compact per-turn refresh of the board for HERMES to re-hydrate from (ADR 0009:
    Hermes 每轮从 board 刷新,不信对话记忆里的旧看板)。Returns the live state (running/ready/
    blocked) + recent events since cursor (completed/discovery/blocked/fail/gate) + a ready-to-
    inject `text`. Pull-loop content; zero hermes change (Hermes calls this in conversation)."""
    running = list_cards(status="running", board=board, db_path=db_path, limit=limit)["cards"]
    ready = list_cards(status="ready", board=board, db_path=db_path, limit=limit)["cards"]
    blocked = list_cards(status="blocked", board=board, db_path=db_path, limit=limit)["cards"]
    evs = events_since(since_event_id, board=board, db_path=db_path, limit=200,
                       kinds={"completed", "discovery", "blocked", "fail", "gate"})
    cursor = max([e["id"] for e in evs], default=since_event_id)

    def _line(c):
        return f"  · {c['id']} [{c['assignee'] or '-'}] {c['title']}"
    parts = [f"看板快照({_label(board, db_path)}):"]
    parts.append(f"在飞 running({len(running)}):\n" + ("\n".join(_line(c) for c in running) or "  (无)"))
    parts.append(f"就绪 ready({len(ready)}):\n" + ("\n".join(_line(c) for c in ready) or "  (无)"))
    if blocked:
        parts.append(f"⚠ 等审批 blocked({len(blocked)}):\n" + "\n".join(_line(c) for c in blocked))
    if evs:
        parts.append("自上次的变化:\n" + "\n".join(
            f"  · {e['kind']} ← {e['card']}" + (f" ({(e['payload'] or {}).get('need','')})"
                                                if e['kind'] == 'discovery' else "") for e in evs))
    return {"board": _label(board, db_path), "running": running, "ready": ready,
            "blocked": blocked, "recent_events": evs, "cursor": cursor,
            "text": "\n".join(parts)}


# ── bridge:外部手 = 原生 worker 等信号(ADR bridge)─────────────────────────────────────
BRIDGE_SKILL = "external-bridge"   # 带这个 skill 的卡 → dispatcher spawn bridge,不是 LLM worker
DISCUSS_SKILL = "discuss"          # 带这个 skill 的卡 → bridge 再分流到议事 driver(oc-discuss.py --card-worker)
                                   # 路由前置:hermes-home/config.yaml 设 kanban.handoff_skill: discuss(见 ADR 0032)
SIGNAL_KINDS = {"done", "blocked", "failed"}


def awaiting_hand(board=None, db_path=None, limit=50):
    """外部手的取活面(handoff/pickup):列出**正在等外部手**的 running 卡 + run_id。判定与 dispatcher
    一致——卡的 assignee 是"外部手角色"(roster.hand≠none,即 role_executor 非空)**或**卡带
    external-bridge skill。这些卡已被 bridge claim(running),不在 my_work ready 队列里;手据此拿
    run_id 做 check_run/signal,不 claim(bridge 已持 run)。"""
    import team_tools as TEAM  # roster-derived,与 dispatcher 的 handoff_roles 同源(hand≠none)
    out = []
    with _open(board, db_path) as conn:
        for t in kb.list_tasks(conn, status="running", limit=200):
            handoff = (BRIDGE_SKILL in (getattr(t, "skills", None) or [])
                       or (t.assignee and TEAM.role_executor(t.assignee) is not None))
            if handoff:
                out.append({"id": t.id, "title": t.title, "assignee": t.assignee,
                            "run_id": getattr(t, "current_run_id", None)})
    return {"board": _label(board, db_path), "count": len(out), "awaiting": out[:limit]}

# 注:不在此自建订阅。原生 Hermes 在"从某 chat 创建任务"时自动订该 chat(gateway auto-subscribe
# on create);agent 建的卡若要订,应在建卡时用当前对话的 chat 订(编排层的事),不是这里。


def signal(card, run_id, sig, result=None, reason=None, summary=None,
           confidence=None, evidence_refs=None, by="claude-code",
           board=None, db_path=None):
    """External hand → bridge SIGNAL。手告诉 bridge(原生 run 的持有者)它干完了;bridge 才做原生完成。
    sig ∈ {done,blocked,failed}。带 run_id → 旧 run 的信号不会被新 bridge 误吃。

    Sprint 2.F+S2(命题 1 指针化 handoff):
      · summary       : 精简结论文本(给下游子卡看的简报。kb.complete_task 缺时回退到 result)
      · confidence    : 0.0–1.0(子卡按阈值决定是否 lazy-load evidence;<阈值则强制 lazy)
      · evidence_refs : [str] 版本化引用(git SHA / kanban://card-id/attachment/<name> / URL),
                        让子卡按需 lazy-load,不胀 context(指针化 handoff)
    bridge 收到 sig=done 时把这三个字段透传给 K.complete(metadata 经 kb.complete_task 落到
    task_runs.metadata,build_worker_context 第 4 段自动注入下游子卡)。"""
    if sig not in SIGNAL_KINDS:
        return {"error": f"sig must be one of {sorted(SIGNAL_KINDS)}"}
    payload = {"sig": sig, "run_id": run_id, "by": by}
    if result is not None:
        payload["result"] = result
    if reason is not None:
        payload["reason"] = reason
    if summary is not None:
        payload["summary"] = summary
    if confidence is not None:
        payload["confidence"] = float(confidence)
    if evidence_refs:
        payload["evidence_refs"] = list(evidence_refs)
    # 存在性检查 + 写事件放进同一个 write_txn(BEGIN IMMEDIATE):atomic check-then-write,
    # 不在读、写之间留 TOCTOU 窗口。
    # 注:K.signal 本身 0s(容器内直调实测 0.02s、真 MCP 客户端 0s)。e2e 早先看到的 signal
    # "hang" 跟这个函数无关——是 harness 的 signal 调用漏带 board,server 端 P.resolve 去等
    # 客户端 roots/list(裸客户端不报 roots)而死等。修在 e2e 侧(调用带 board);见
    # e2e/report/oc-cc-iteration-findings.md #7。2026-06-15。
    _missing = object()
    with _open(board, db_path) as conn:
        with kb.write_txn(conn):              # 写事务内做存在检查 + 追加事件
            if not kb.get_task(conn, card):
                _r = _missing
            else:
                kb._append_event(conn, card, "signal", payload, run_id=run_id)
                _r = None
    if _r is _missing:
        return {"error": f"unknown card {card}"}
    return {"ok": True, "card": card, "run_id": run_id, "sig": sig}


def read_signal(card, run_id, board=None, db_path=None):
    """Bridge-side:取 (card, run_id) 最新的一条 signal,没有则 None。run-scoped(只认本 run 的信号)。"""
    with _open(board, db_path) as conn:
        evs = kb.list_events(conn, card)
    for ev in reversed(evs):
        if ev.kind == "signal" and (ev.payload or {}).get("run_id") == run_id:
            return ev.payload
    return None


# Sprint 3.S1(命题 1 sibling-peek):curated public 通道 — 哪些 outbox kinds + 哪些 payload 字段
# 暴露给 sibling 手。守 ADR 0011 失明:不暴露 result/reason 等可能含 trace 的字段,只露动作型元数据。
_PEEK_PUBLIC_KINDS = frozenset({"status", "done", "discovery", "blocked"})  # fail/gate/signal 不暴露
_PEEK_PUBLIC_PAYLOAD_KEYS = frozenset({"by", "crosses", "suggest_role", "target_project",
                                       "need", "sig"})


def peek_siblings(card, board=None, db_path=None, limit=10, since_id=0):
    """Sprint 3.S1(命题 1 sibling-peek):读当前卡 sibling(同父卡)近期 outbox 事件 — curated
    public 通道。远程手在 work_alive checkpoint 调本接口看 sibling 在干什么/发现了什么。

    设计要点(守不变量,**不破任何一条**):
      · **只读**:不写 board / 不写 outbox,大脑仍是唯一写者(ADR 0009/0011)。
      · **近实时,不严格**:延迟 = checkpoint 间隔(典型 ~2 分钟);无 mutable 共享状态(撞 sibling
        scratchpad 是反模式 Cognition 等已实证)。
      · **public 通道**:暴露的 kinds={status,done,discovery,blocked},不含 fail/gate/signal;
        payload 字段白名单(by/crosses/suggest_role/need/sig),不暴露 result/reason。
      · **手足限定**:只读"和当前卡共享一个 parent 的卡",不暴露全板(守 ADR 0011 失明)。无父
        卡(top-level root)→ 返回空。

    返回 [{id, card, kind, payload(filtered), created_at}, ...] oldest-first。
    """
    # 推导 sibling card ids(共享一个 parent,不含自己)
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT l2.child_id "
            "  FROM task_links l1 "
            "  JOIN task_links l2 ON l2.parent_id = l1.parent_id "
            " WHERE l1.child_id = ? AND l2.child_id != ?",
            (card, card),
        ).fetchall()
        sibling_ids = [r["child_id"] for r in rows]
        if not sibling_ids:
            return {"card": card, "siblings": [], "events": [],
                    "note": "无 sibling(top-level root 或单独派卡);work_peek 只暴露同父卡的"
                            "public outbox,守 ADR 0011 失明。"}
        # 拉这些 sibling 的近期 events(走纯 SQL,filter 在 Python 侧)
        ph = ",".join("?" * len(sibling_ids))
        evs_rows = conn.execute(
            f"SELECT id, task_id, kind, payload, created_at FROM task_events "
            f"WHERE id > ? AND task_id IN ({ph}) "
            f"  AND kind IN ('status','done','discovery','blocked') "
            f"ORDER BY id DESC LIMIT ?",
            (int(since_id), *sibling_ids, int(limit)),
        ).fetchall()
    out = []
    for r in reversed(evs_rows):   # oldest-first 输出
        try:
            pl = json.loads(r["payload"]) if r["payload"] else {}
        except Exception:
            pl = {}
        # 过滤 payload 字段到 public 白名单
        pl_public = {k: v for k, v in (pl or {}).items() if k in _PEEK_PUBLIC_PAYLOAD_KEYS}
        out.append({"id": r["id"], "card": r["task_id"], "kind": r["kind"],
                    "payload": pl_public, "created_at": r["created_at"]})
    return {"card": card, "siblings": sibling_ids, "events": out,
            "note": "curated public 通道:kinds∈{status,done,discovery,blocked};"
                    "payload 字段白名单(无 result/reason)。下一次 work_peek 用 since_id="
                    f"{out[-1]['id'] if out else since_id} 增量拉。"}


def events_since(since_id=0, board=None, db_path=None, limit=500, kinds=None):
    """Board-wide OUTBOX read: 事件 id > since_id,oldest-first。外环 reconcile 的消费游标。"""
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT id, task_id, kind, payload, created_at FROM task_events "
            "WHERE id > ? ORDER BY id ASC LIMIT ?", (int(since_id), int(limit))
        ).fetchall()
    out = []
    for r in rows:
        if kinds and r["kind"] not in kinds:
            continue
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:
            pl = None
        out.append({"id": r["id"], "card": r["task_id"], "kind": r["kind"],
                    "payload": pl, "created_at": r["created_at"]})
    return out
