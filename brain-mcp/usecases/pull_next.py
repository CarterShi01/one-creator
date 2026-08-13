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
import runner_policy as POLICY
import runner_routing as ROUTING


async def run(io, pickup_boards, project=None, board=None, executor=None,
              automated=False, limit=None, runner_id=None, hand_ref=None, claim=True, ctx=None,
              K_mod=K, PC_mod=PC, P_mod=P, REACH_mod=REACH, VIEWER_mod=VIEWER,
              LEASE_mod=LEASE, BOARDS_mod=BOARDS, DISPATCH_mod=DISPATCH,
              POLICY_mod=POLICY, ROUTING_mod=ROUTING):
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

    # 无人值守的租约持有者必须精确到 Runner 实例，不能只用部署级
    # OC_HAND_LABEL。否则同一 principal 的两台机器会被租约层误判为“同一只手”，
    # 可以同时执行同一张卡。身份缺失时在任何扫板/领租约前 fail-closed。
    stable_runner_id = str(runner_id or "").strip()
    if automated and not stable_runner_id:
        return {"ok": False, "error": "runner-id-required",
                "reason": "automated work_next 必须带稳定 runner_id"}

    # ``sc["board"]`` is either a Project slug or an exact ``project/unit``
    # address.  WorkItem authority enumerates by Project, so feeding an exact
    # board into it silently produced an empty scan.  Resolve visibility at the
    # Project boundary first, then narrow to the requested board; this supports
    # deterministic Runner probes without turning ``board=`` into an owner-gate
    # bypass.
    pickup_scope = sc["board"].split("/", 1)[0] if board else sc["board"]
    boards, truncated, dropped = await io(pickup_boards, pickup_scope, viewer)
    if board:
        boards = [sc["board"]] if sc["board"] in set(boards or []) else []
    raw = await io(K_mod.awaiting_hand_multi, boards)
    cards = raw.get("awaiting") or []

    gate_on = os.environ.get("OC_DISPATCH_BY_OWNER") != "0"
    unattributed = []
    if viewer and gate_on:
        cards, unattributed = DISPATCH_mod.resolve(cards, viewer)

    automation_filtered = None
    routing_filtered = None
    hand = None
    if viewer:
        hand = {"user": viewer,
                "hand": stable_runner_id if automated else (os.environ.get("OC_HAND_LABEL") or "?")}
    if automated:
        cards, automation_filtered = POLICY_mod.filter_automated(cards, hand_ref=hand_ref)
        owned_fn = getattr(LEASE_mod, "owned_keys_multi", None)
        owned = owned_fn(cards, holder=hand, default_board=sc["board"]) if callable(owned_fn) else set()
        cards, routing_filtered = ROUTING_mod.filter_by_placement(
            cards, owner=viewer, runner_id=stable_runner_id, executor=executor,
            hand_ref=hand_ref, project=(project or sc["board"].split("/", 1)[0]),
            owned_keys=owned)
        executor_filtered = routing_filtered.get("runner_not_schedulable", 0)
    else:
        cards, executor_filtered = DISPATCH_mod.filter_by_executor(cards, executor)

    # Recovery has priority over new work: move Cards whose live lease already
    # belongs to this Runner ahead of the capacity slice.  This is read-only;
    # split_and_acquire_multi below remains the authority/fencing point.
    prioritize = getattr(LEASE_mod, "prioritize_owned_multi", None)
    if claim and callable(prioritize):
        cards = prioritize(cards, holder=hand, default_board=sc["board"])

    # Capacity is applied *before* acquiring leases.  Slicing ``fresh`` after
    # split_and_acquire_multi would reserve cards this Runner cannot execute.
    claim_limit = None
    if limit is not None:
        try:
            claim_limit = min(32, max(0, int(limit)))
        except (TypeError, ValueError):
            claim_limit = 0
        cards = cards[:claim_limit]

    if claim:
        fresh, leased = LEASE_mod.split_and_acquire_multi(cards, holder=hand,
                                                          default_board=sc["board"])
    else:
        # Preview is for notify-mode Runners.  It observes the same policy and
        # capacity filters but intentionally owns no lease and receives no run_id.
        fresh, leased = list(cards), []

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
            "这表示新写入链违反 owner 不变式，需要修复写入源；不对数据猜测归属。")
    if executor:
        out["executor"] = executor
        out["executor_filtered"] = executor_filtered
    if automated:
        out["automated"] = True
        out["runner_id"] = runner_id
        out["automation_filtered"] = automation_filtered
        out["routing_filtered"] = routing_filtered
    if claim_limit is not None:
        out["claim_limit"] = claim_limit
    if not claim:
        out["claimed"] = False
    return out
