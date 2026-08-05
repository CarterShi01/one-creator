"""MCP binding for business-level WorkItem operations (ADR 0081)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import principal_ctx as PC
import workitem_service
from workitem_errors import WorkItemError, WorkItemNotFound


def _principal_ref(principal):
    value = str(principal or "founder").strip()
    return value if "://" in value else "principal://%s" % value


def _ref_owner(ref):
    """`principal://carter` / `agent://x` → `carter` / `x`。取不出 → `""`。"""
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def caller_ref(register_principal):
    """本次调用的归属 ref(实施计划 W2)。

    优先**请求身份**(`principal_ctx`,逐请求),回落到**注册期 principal**(进程级 env)。

    为什么保留回落而不是像会话面那样 fail-closed:WorkItem 面还有一条**私域本地 stdio**
    的调用路径(手经 :8930 直连,没有 HTTP 头也就没有 `x-oc-principal`)。
    那条路上进程级 principal 就是正确答案 —— 它由部署拓扑决定,不由请求方指定,
    伪造不了。会话面没有这条路,所以那边可以直接抛。
    """
    return _principal_ref(PC.current_or(None) or register_principal)


def _owned_by(manifest, owner):
    """这件 WorkItem 是不是 `owner` 的。

    ★ 归属键是 `created_by_ref` —— schema 里**本来就有且必填**(`workitem.schema.json`),
      只是此前从没有人用它过滤过。所以这里不新增字段、不迁移存量,只是开始读它。

    存量数据里 `created_by_ref` 可能是 `principal://founder`(旧的进程级默认)。
    回填脚本 `tenancy/backfill_owner.py` 把它们改成真实 owner id;
    没回填的会**归不到任何人**,由调用方决定怎么处置(list 里不出现)。
    """
    return _ref_owner(manifest.get("created_by_ref")) == owner


def _error(error):
    message = "WorkItem not found" if isinstance(error, WorkItemNotFound) else str(error)
    return {"ok": False, "error": {"code": error.code, "message": message}}


def register(mcp, *, io, principal, role, service=None, tools=None):
    service_instance = service
    allowed = set(tools or PERSONA.WORKITEM_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def resolve_service():
        nonlocal service_instance
        if service_instance is None:
            service_instance = workitem_service.WorkItemService()
        return service_instance

    async def invoke(method, *args, **kwargs):
        try:
            return await io(getattr(resolve_service(), method), *args, **kwargs)
        except WorkItemError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- do not expose filesystem/SQLite internals
            return {"ok": False, "error": {
                "code": "workitem-runtime-unavailable",
                "message": "WorkItem runtime is unavailable: %s" % type(error).__name__,
            }}

    @expose("workitem_create")
    async def workitem_create(request_id: str, title: str, objective: str,
                              project_ref: str, goal_refs: List[str],
                              success_criteria: List[str], constraints: List[str],
                              labels: Dict[str, Any],
                              execution_policy: Optional[Dict[str, Any]] = None,
                              autonomy: Optional[Dict[str, Any]] = None,
                              ctx: Optional[Context] = None) -> dict:
        """Create one business WorkItem and idempotently bind its Hermes root Card."""
        draft = {
            "title": title,
            "objective": objective,
            "project_ref": project_ref,
            "goal_refs": goal_refs,
            "success_criteria": success_criteria,
            "constraints": constraints,
            "labels": labels,
            "execution_policy": execution_policy or {},
            "autonomy": autonomy or {},
        }
        # 归属**恒来自调用者**,不接受参数指定 —— 与会话面同一条纪律:
        # 能指定别人 = 能替别人建活,而 owner 是后面所有过滤的根。
        result = await invoke(
            "create_with_root", draft, caller_ref(principal), request_id)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_get")
    async def workitem_get(workitem_ref: str, ctx: Optional[Context] = None) -> dict:
        """Read one of **your** WorkItems plus a bounded execution summary derived from its
        Hermes root graph.

        Someone else's WorkItem returns the same `workitem-not-found` as a nonexistent one —
        no existence oracle.
        """
        result = await invoke("view", workitem_ref)
        if result.get("ok") is False:
            return result
        owner = _ref_owner(caller_ref(principal))
        manifest = result.get("workitem") or {}
        if owner and not _owned_by(manifest, owner):
            return _error(WorkItemNotFound(workitem_ref))
        return {"ok": True, **result}

    @expose("workitem_list")
    async def workitem_list(project_ref: Optional[str] = None,
                            ctx: Optional[Context] = None) -> dict:
        """List **your own** WorkItem business manifests; Task progress remains a derived
        projection.

        Scoped to the caller. Items with no resolvable owner (pre-W2 data that the backfill
        script has not touched) belong to nobody and therefore appear for nobody — that is
        deliberate: guessing an owner is worse than showing nothing.
        """
        result = await invoke("list", project_ref)
        if result.get("ok") is False:
            return result
        owner = _ref_owner(caller_ref(principal))
        if owner:
            kept = [w for w in (result.get("items") or []) if _owned_by(w, owner)]
            dropped = len(result.get("items") or []) - len(kept)
            result = {**result, "items": kept}
            if dropped:
                # 明说"过滤掉了 N 件",不静默 —— 否则一个刚回填失败的部署会表现为
                # "我的活凭空少了几件",而没有任何线索指向归属。
                result["filtered_not_mine"] = dropped
        return {"ok": True, **result}

    @expose("workitem_update")
    async def workitem_update(workitem_ref: str, patch: Dict[str, Any],
                              expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """CAS-update business-editable WorkItem fields; runtime binding is not client writable."""
        result = await invoke("update", workitem_ref, patch, expected_revision)
        return result if result.get("ok") is False else {"ok": True, "workitem": result}

    @expose("workitem_abandon")
    async def workitem_abandon(workitem_ref: str, reason: str,
                               ctx: Optional[Context] = None) -> dict:
        """**重新声明现状**:这件活剩下没做的卡全部作废,root 收敛为 done。

        用在「我用别的方式把事情做完了」——你要的不是逐张取消 5 张卡,而是一个
        **WorkItem 级**动作(Kubernetes 的答案:不 undo,改期望状态,系统收敛)。

        做完之后这件活**可以 `workitem_accept` 盖章** —— root 是 done 不是 archived,
        刻意如此:archived 会让 accept 的「root 必须 done」前置永远不成立,
        把你锁在一个自己造的死角里。

        ⚠️ 与 `workitem_cancel` 不是一回事:那个是「这件事**不做了**」(WorkItem 进终态,
        座舱专属);这个是「这件事**达成了**,剩下的卡不用做」。

        ⚠️ 作废是**退场态不是删除** —— 历史可查,但**没有取消归档的回路**。
        `reason` 必填:三个月后只有它解释得了这些卡为什么没做。"""
        result = await invoke("abandon_plan", workitem_ref, reason, caller_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_accept")
    async def workitem_accept(workitem_ref: str, artifact_index_ref: str,
                              expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """Accept a WorkItem after its root Card is done and Artifact Index validates."""
        result = await invoke(
            "accept", workitem_ref, artifact_index_ref, expected_revision,
            caller_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_cancel")
    async def workitem_cancel(workitem_ref: str, expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """Cancel a WorkItem and archive non-terminal Cards in its Hermes root graph."""
        result = await invoke(
            "cancel", workitem_ref, expected_revision, _principal_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}
