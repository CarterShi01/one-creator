"""Use case: commit a plan as a WorkItem execution graph."""

import scope as SCOPE
import plan_tools as PLAN
import project as P
import team_tools as TEAM
import workitem_service as WI


def _coverage(result):
    staged = (result or {}).get("staged") or []
    if not staged:
        return {}
    cache, needs_human, autonomous = {}, [], []
    for card in staged:
        role = card.get("assignee") or ""
        if role not in cache:
            try:
                cache[role] = TEAM.role_executor(role) if role else None
            except Exception:  # noqa: BLE001
                cache[role] = None
        (needs_human if cache[role] else autonomous).append(card)
    out = {"automation": {"total": len(staged),
                          "autonomous": len(autonomous),
                          "needs_human": len(needs_human)}}
    if needs_human:
        out["needs_human_cards"] = [
            {"id": c.get("id"), "title": c.get("title"), "assignee": c.get("assignee")}
            for c in needs_human]
        out["handback_note"] = (
            "已落 %d 张卡 —— %d 张可自治执行(hand: hermes),**%d 张需要你亲自干**。"
            "逐张见 `needs_human_cards`;它们不会自己动,等你 `/work` 去领。"
            % (len(staged), len(autonomous), len(needs_human)))
    return out


async def run(io, subtasks, goal=None, workitem_ref=None, root_assignee=None,
              planner_ref=None, project=None, board=None, ctx=None):
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    err = await SCOPE.check(io, sc["board"], "team_commit")
    if err:
        return err
    bound = await io(WI.resolve_plan_target, sc["board"], workitem_ref, goal, subtasks)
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
