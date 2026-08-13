"""Use cases for worker reports and run signals.

## ★ 2026-08-11:终态由**手自己**落,不再等 bridge(ADR 0110 阶段 D + 0111 之后)

当前没有 bridge 或 Provider dispatcher。**Hand 的信号就是收卡动作本身**:
手持有 `work.runtime-db` 租约，先 `verify` 再经 Brain 写 Backlog 终态。

搬过来的不只是"调一下 complete",还有 bridge 里两件**被设计过的**行为,它们不能随
机制一起消失:

  ① `failed` → 以 `external hand failed: …` 为由 block,交回人复核(不是静默丢)。
  ② 报了 done 却**没带任何交接**时,写一个**自描述占位符**并记一条可审计事件 ——
     旧值是 "done (external hand)",下游子卡会把那七个字当成上游的真实产出读
     (子卡除了 parent-handoff 拿不到任何上游信息),那是一次**静默的信息造假**。
"""

import os

import kanban_tools as K
import card_mailbox as MAILBOX
import pending as PENDING
import principal_ctx as PC
import runner_execution as RUNNER_EXECUTION
import viewer as VIEWER

# 手报了 done 却没回传任何交接时,写进卡 result 的占位符(→ 成为下游子卡的 parent-handoff)。
# 它必须**自描述**:明说"此处没有交接",让下游知道该去别处找,而不是据此推断上游做了什么。
MISSING_HANDOFF = (
    "⚠️ 上游外部手未回传交接(work_signal 只报了 done,未带 result/summary)。"
    "本段**不是**上游产出,不要据此推断上游做了什么;"
    "需要上游信息请查本卡的 run 日志/附件/NOTES,或问创始人。"
)

TERMINAL = {"done", "blocked", "failed"}


def _holder(viewer, hand=None):
    """本次调用者的 holder。**形状必须与 `pull_next` 那边逐字相同** ——
    `work_lease.holder_key()` 拿 `user/hand` 两段算 key,两处对不上就会把同一个人
    判成两个持有者,于是手自己领的卡自己写不进去。"""
    if not viewer:
        return None
    return {"user": viewer, "hand": str(hand or "").strip()
            or os.environ.get("OC_HAND_LABEL") or "?"}


async def _flag_missing_handoff(io, task_id, run_id, board):
    """把"手完成但没写交接"记成一条可审计的 OUTBOX 事件(ADR 0008)。

    为什么记事件而不是拒绝完成:活**确实**干完了,拒绝只会惩罚错对象,还把一次
    "交接质量问题"升级成"卡死"。所以照常完成,但让降级**可见** ——
    `events_since` / `board_digest` / 座舱都能捞到。best-effort,绝不拖垮完成。
    """
    try:
        await io(K.emit_event, task_id, "status",
                 payload={"handoff": "missing",
                          "note": "手报 done 未带 result/summary,下游 parent-handoff 已降级为占位符"},
                 run_id=run_id, board=board)
    except Exception:  # noqa: BLE001 — 记不上不该拖垮收卡
        pass


async def signal(io, scope_visible, task_id, run_id, sig, result=None, summary=None,
                 reason=None, question=None, options=None, kind=None, source=None,
                 request_id=None, resume=None, tool_call=None, project=None, board=None,
                 runner_id=None, ctx=None):
    sc, err = await scope_visible(io, ctx, project, board, "work_signal")
    if err:
        return err
    asked = None
    if sig == "blocked" and str(question or "").strip():
        req = PENDING.build_request(
            request_id=request_id or f"{task_id}:{run_id}",
            card=task_id, board=sc["board"], run_id=run_id,
            kind=kind or "input", question=question, options=options,
            tool_call=tool_call, source=source or "hand", resume=resume)
        holder = _holder(VIEWER.resolve(), runner_id)
        written = await io(MAILBOX.append_runner_notes, sc["board"], task_id,
                           holder, run_id, PENDING.request_body(req))
        if not isinstance(written, dict) or not written.get("ok"):
            raise RuntimeError("HITL request NOTES write failed:%s" %
                               ((written or {}).get("error") or "unknown"))
        asked = req["request_id"]
        reason = reason or ("hitl:%s:%s" % (req["kind"], req["question"][:180]))

    r = await io(K.signal, task_id, run_id, sig, result=result, summary=summary,
                 reason=reason, board=sc["board"])

    # ── 终态：手自己经 Brain 收卡 ─────────────────────────────────────────
    #
    # ⚠️ **不在这里 release 租约。** 收卡动作自己会在终态释放(`complete`/`block` 内)。
    #    此前这里有一句无条件 `LEASE.release(board, task_id)` —— 那在旧模型下无害
    #    （旧模型里租约仅是建议性的），但**当前模型下租约就是定序点**：
    #    信号一到就放租约,而卡还没进终态,中间这段窗口别的手可以把卡领走。
    if sig in TERMINAL and isinstance(r, dict) and not r.get("error"):
        # 与 pull_next 同走 viewer 三档规则：本地/tailnet 无请求头时使用部署 principal，
        # 公网匿名仍为 None 并在前置 scope 闸拒绝。两侧 holder 必须逐字相同。
        holder = _holder(VIEWER.resolve(), runner_id)
        if sig == "done":
            handoff, summary_out = result, summary
            if not str(result or "").strip() and not str(summary or "").strip():
                handoff = MISSING_HANDOFF          # 自描述占位符,别让下游误读
                await _flag_missing_handoff(io, task_id, run_id, sc["board"])
            term = await io(K.complete, task_id, handoff or summary_out,
                            summary=summary_out, expected_run_id=run_id,
                            board=sc["board"], holder=holder)
        else:
            why = reason or sig
            if sig == "failed":
                # 失败交回人复核，不静默丢。
                why = "external hand failed: %s" % why
            term = await io(K.block, task_id, why, expected_run_id=run_id,
                            board=sc["board"], holder=holder)
        if isinstance(term, dict):
            r = dict(r)
            r["terminal"] = term
            # 收卡被租约守卫拒(迟到的信号)必须**上浮**,不能只报"信号已投递"——
            # 手会以为活收了,而卡还在别人手上。
            if not term.get("ok"):
                r["ok"] = False
                r["stale"] = term.get("stale", True)
                r["reason"] = term.get("reason") or term.get("error")
            elif runner_id:
                # Runner wrote terminal_outcome before calling us so a transport
                # failure can retry delivery without repeating external side
                # effects.  The Card terminal is now accepted; clear only that
                # retry marker (exact owner/Runner/run fenced) so a future manual
                # reopen cannot replay an old result.  Card completion already
                # succeeded, therefore cleanup is deliberately best-effort.
                try:
                    await io(RUNNER_EXECUTION.acknowledge_terminal,
                             sc["board"], task_id, VIEWER.resolve(),
                             str(runner_id), run_id)
                except Exception:  # noqa: BLE001
                    pass

    if asked and isinstance(r, dict):
        r = dict(r)
        r["pending_request_id"] = asked
    return r


async def report(io, scope_visible, card, kind, need=None, crosses=None,
                 suggest_role=None, target_project=None, body=None, by="claude-code",
                 run_id=None, project=None, board=None, ctx=None):
    sc, err = await scope_visible(io, ctx, project, board, "work_report")
    if err:
        return err
    payload = {}
    if need:
        payload["need"] = need
    if body:
        payload["body"] = body
    idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
    return await io(K.emit_event, card, kind, payload=payload, by=by, crosses=crosses,
                    suggest_role=suggest_role, target_project=target_project,
                    idempotency_key=idem, run_id=run_id, board=sc["board"])
