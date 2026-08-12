"""Use case: commit a plan as a WorkItem execution graph."""

import copy

import scope as SCOPE
import plan_tools as PLAN
import project_scope as P
import team_tools as TEAM
import workitem_service as WI


def _coverage(result):
    staged = (result or {}).get("staged") or []
    if not staged:
        return {}
    cache, resident, pickup, unroutable = {}, [], [], []
    for card in staged:
        role = card.get("assignee") or ""
        if role not in cache:
            try:
                cache[role] = TEAM.role_hand(role) if role else None
            except Exception:  # noqa: BLE001
                cache[role] = None
        if cache[role] == "hermes":
            resident.append(card)
        elif cache[role]:
            pickup.append(card)
        else:
            unroutable.append(card)
    out = {"execution": {"total": len(staged),
                         "resident_triggerable": len(resident),
                         "hand_pickup_required": len(pickup),
                         "unroutable": len(unroutable)}}
    if pickup:
        out["hand_pickup_cards"] = [
            {"id": c.get("id"), "title": c.get("title"), "assignee": c.get("assignee")}
            for c in pickup]
    if unroutable:
        out["unroutable_cards"] = [
            {"id": c.get("id"), "title": c.get("title"), "assignee": c.get("assignee")}
            for c in unroutable]
    if pickup or resident or unroutable:
        out["handback_note"] = (
            "已落 %d 张卡:%d 张可由 Hermes resident run 在收到明确触发后执行;"
            "%d 张需 CC/Codex 等手从 `/work` 领取;%d 张无法路由。"
            "注意:resident 不表示自动调度，Brain 不会因为卡的存在就自行启动 Hermes。"
            % (len(staged), len(resident), len(pickup), len(unroutable)))
    return out


def _resolve_plan_target(project_board, workitem_ref=None, goal=None, workitem=None,
                         service=None, created_by_ref=None):
    svc = service or WI.WorkItemService()
    contract = svc.contract
    if workitem_ref:
        try:
            manifest = svc.store.get(workitem_ref)
        except Exception as error:  # noqa: BLE001
            return {"error": "找不到这件 WorkItem:%s(%s)" % (workitem_ref, type(error).__name__)}
        if manifest.get("status") != "active":
            return {"error": "WorkItem 已是终态(%s),不能再往它下面拆卡。" % manifest.get("status"),
                    "workitem_ref": workitem_ref}
        runtime = manifest.get("runtime") or {}
        root_ref = runtime.get("root_card_ref")
        if runtime.get("binding_state") != "bound" or not root_ref:
            return {"error": "这件 WorkItem 的 root 卡还没绑定(binding_state=%s)——"
                             "它的执行图无处可挂。" % runtime.get("binding_state"),
                    "workitem_ref": workitem_ref}
        board = str(runtime.get("board_ref") or "")[len("kanban://"):]
        return {"workitem_ref": workitem_ref, "board": board,
                "root_id": root_ref.rsplit("/", 1)[1], "created": False, "placeholder": False}

    title = str((goal or "")).strip().splitlines()[0][:160] if (goal or "").strip() else ""
    draft = copy.deepcopy(workitem) if isinstance(workitem, dict) else None
    placeholder = draft is None
    if draft is None:
        if not title:
            return {"error": "要上板就必须有一件 WorkItem:给 `workitem_ref=<已有的活>`,"
                             "或给 `goal=<一句话目标>` 让我建一件。"
                             "(不想上板就别调本工具 —— 单人当场做完的活直接干最丝滑。)"}
        draft = {
            "title": title,
            "objective": str(goal or "").strip()[:8000],
            "success_criteria": ["(待补)本活的全部子卡完成并通过验收"],
            "goal_refs": [],
            "constraints": [],
            "labels": {"kind": "feature", "intent": "build", "source": "founder",
                       "impact": "medium", "urgency": "normal", "risk": "low",
                       "horizon": "this-cycle", "tags": []},
        }
    draft.setdefault("project_ref", "project://%s" % project_board)
    try:
        created = svc.create_with_root(draft, created_by_ref or "principal://founder")
    except Exception as error:  # noqa: BLE001
        return {"error": "自动建 WorkItem 失败:%s: %s" % (type(error).__name__, str(error)[:200])}
    manifest = created["workitem"]
    runtime = manifest.get("runtime") or {}
    root_ref = runtime.get("root_card_ref") or ""
    if not root_ref:
        return {"error": "WorkItem 建了但 root 卡没绑上 —— 执行图无处可挂,先修 binding。",
                "workitem_ref": contract.workitem_ref(manifest["project_ref"], manifest["id"])}
    return {
        "workitem_ref": contract.workitem_ref(manifest["project_ref"], manifest["id"]),
        "board": str(runtime.get("board_ref") or "")[len("kanban://"):],
        "root_id": root_ref.rsplit("/", 1)[1],
        "created": not created.get("deduped"),
        "placeholder": placeholder,
    }


async def run(io, subtasks, goal=None, workitem_ref=None, root_assignee=None,
              planner_ref=None, project=None, board=None, ctx=None):
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    err = await SCOPE.check(io, sc["board"], "team_commit")
    if err:
        return err
    bound = await io(_resolve_plan_target, sc["board"], workitem_ref, goal, subtasks)
    if bound.get("error"):
        return {"project": sc["board"], "via": sc["via"], **bound}
    result = await io(PLAN.plan_for_root, subtasks,
                      board=bound["board"], root_id=bound["root_id"],
                      root_assignee=root_assignee, planner_ref=planner_ref)
    out = {"project": sc["board"], "via": sc["via"],
           "workitem_ref": bound["workitem_ref"],
           "workitem_created": bound["created"],
           **result,
           **_coverage(result)}
    if bound.get("placeholder") and not result.get("error"):
        out.setdefault("warnings", []).append(
            "本次自动建了一件 WorkItem(%s),它的 `success_criteria` 是**占位值**。"
            "去 `workitem_update` 补上真正的验收标准,否则这件活验收时无判据可依。"
            % bound["workitem_ref"])
    return out
