"""Use case: pull the next runnable cards for a worker."""

import os

import kanban_tools as K
import principal_ctx as PC
import project_scope as P
import reachability as REACH
import viewer as VIEWER
import work_lease as LEASE
import workitem_boards as BOARDS
import workitem_dispatch as DISPATCH


async def run(io, pickup_boards, project=None, board=None, executor=None, ctx=None,
              K_mod=K, PC_mod=PC, P_mod=P, REACH_mod=REACH, VIEWER_mod=VIEWER,
              LEASE_mod=LEASE, BOARDS_mod=BOARDS, DISPATCH_mod=DISPATCH):
    sc = await P_mod.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    g = REACH_mod.gate(sc["board"], ctx)
    if g:
        return g

    if VIEWER_mod.is_anonymous():
        return VIEWER_mod.deny("work_next")
    # 逐请求 principal 为空的本地/tailnet 调用必须回落到部署 principal。
    # 直接读 PC 会得到 None，随后租约 holder 变成 "?"，而 work_signal 的写闸
    # fail-closed 拒绝 no-holder —— 表面领到了卡，实际上永远收不了。
    viewer = VIEWER_mod.resolve()

    boards, truncated, dropped = await io(pickup_boards, sc["board"], viewer)
    raw = await io(K_mod.awaiting_hand_multi, boards)
    cards = raw.get("awaiting") or []

    gate_on = os.environ.get("OC_DISPATCH_BY_OWNER") != "0"
    unattributed = []
    if viewer and gate_on:
        cards, unattributed = DISPATCH_mod.resolve(cards, viewer)

    cards, executor_filtered = DISPATCH_mod.filter_by_executor(cards, executor)

    hand = None
    if viewer:
        hand = {"user": viewer, "hand": os.environ.get("OC_HAND_LABEL") or "?"}
    fresh, leased = LEASE_mod.split_and_acquire_multi(cards, holder=hand,
                                                      default_board=sc["board"])

    by_board = await io(BOARDS_mod.board_projects)
    for card in fresh:
        slug = by_board.get(card.get("board"))
        if not slug and card.get("board") == sc["board"]:
            slug = sc["board"]
        if slug:
            card["project"] = slug

    out = {"project": sc["board"], "via": sc["via"], "board": sc["board"],
           "boards": raw.get("boards") or [],
           "principal": viewer,
           "count": len(fresh), "awaiting": fresh}
    if raw.get("failed_boards"):
        out["failed_boards"] = raw["failed_boards"]
    if truncated:
        out["truncated"] = True
        out["truncated_note"] = (
            f"活板数超过上限 {BOARDS.PICKUP_BOARD_LIMIT},本次只扫了最近更新的那些,"
            f"少扫 {dropped} 块。要领更老的活:先验收/取消一些已完成的 WorkItem。")
    if leased:
        out["leased"] = leased
        out["leased_note"] = (f"{len(leased)} 张卡已被**你自己的另一台机器**领取中"
                              f"(租约 {LEASE_mod.TTL//60}min,终态即释/超时自回)。"
                              "跨用户的卡不会出现在这里 —— 它们在派发闸就被滤掉了。")
    if unattributed:
        out["unattributed"] = len(unattributed)
        out["unattributed_note"] = (
            f"{len(unattributed)} 张卡判不出归属,**谁都领不到**。"
            "多半是归属没回填:跑 `python brain-mcp/tenancy/backfill_owner.py --owner <id>`。")
    if executor:
        out["executor"] = executor
        out["executor_filtered"] = executor_filtered
    return out
