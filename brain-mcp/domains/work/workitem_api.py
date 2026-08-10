"""MCP binding for business-level WorkItem operations (ADR 0081)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import principal_ctx as PC
import mutation_contract as MUTATION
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


def _citizen_code(error):
    """公民异常族 → workitem 错误码。认不出的回 None,交给上面的兜底。"""
    try:
        from domain import CitizenError, CitizenNotFound, ConflictError, InvariantError
    except Exception:                             # noqa: BLE001
        return None
    if isinstance(error, CitizenNotFound):
        return "not-found"
    if isinstance(error, ConflictError):
        return "conflict"
    if isinstance(error, (InvariantError, CitizenError)):
        return "validation"
    return None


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

    async def invoke_citizen(name, **kwargs):
        """`invoke` 的公民版:调 `WorkItemManager` 的 operation,**同一套出境错误契约**。

        给的是手写门面(如 `workitem_ledger`)—— 它们底下的写已经搬进公民,
        但门面本身还得留在 brain-mcp(一个工具两件事、要归属闸、要保持既有 wire 形状)。

        ⚠️ **不走 `reflect.call_write`**:那个会用 operation 名(`ledger_append`)
        当审计里的 mutation 名,而门面外面已经裹了一层
        `MUTATION.execute_async("workitem_ledger", ...)` —— 用它就变成
        「一次调用两条审计、且里外两个名字」。manifest 里登记的是 `workitem_ledger`
        (`extra_mutations`),审计就该记那个。approval 上下文同理由外层管。
        """
        import citizen_reflect as reflect                      # noqa: PLC0415
        from workitem.manager import WorkItemManager           # noqa: PLC0415
        try:
            fn = dict(WorkItemManager.methods())[name]
            args = reflect.coerce_args(WorkItemManager, fn, kwargs)
            return await io(WorkItemManager().invoke, name, **args)
        except Exception as error:  # noqa: BLE001
            # 复用反射工具那一份出境整形(`_shape` 自己会把 WorkItemError 原样翻)
            # —— 门面与反射工具的错误形状必须一致,否则同一个失败经两条路出来两种壳。
            return _shape(error)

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

    @expose("workitem_ledger")
    async def workitem_ledger(workitem_ref: str, expected_revision: int,
                              entries: Optional[List[Dict[str, Any]]] = None,
                              ack: Optional[List[int]] = None,
                              card_ref: Optional[str] = None,
                              approval_ref: Optional[str] = None,
                              approval_choice: Optional[str] = None,
                              approval_source: Optional[str] = None,
                              ctx: Optional[Context] = None) -> dict:
        """关注点台账(ADR 0095):**用人当初写下的话**记录一张卡做完之后每条关注点怎样了。

        这是链路上**唯一一份写给人的摘要** —— `work_signal.result` 给 bridge、
        Hermes `handoff_summary` 给下一张卡的 worker、board-feedback 给模型的下一轮 prompt,
        没有一份的接收者是人。所以这里的纪律是**词汇约束而不是"讲简单点"**:
        `one_line` 的主语必须是用户原词,实现层名词(类名/文件名/库名)只许出现在 `evidence_ref`。

        **四态闭集**(读第二次就不必再读格式):
        · `met`     这条成立了              · `shifted` 还成立,但代价/形状变了
        · `broken`  被现实推翻了(→ `/next`) · `new`     干活中冒出来、当初没想到的

        `ref` 必须锚定意图里已有的条目:`success:<i>` / `constraint:<i>` / `premise:<i>` /
        `not_this:<i>`,或字面量 `new`(且此时 `verdict` 必须是 `new`)。**孤儿条目会被拒**
        —— 那正是本台账要消灭的东西:一段讲 agent 干了什么、而不是讲人在意什么的摘要。

        追加与 ack 是两个动作,**一次只能做一个**:
        · 追加 → 给 `entries`(可选 `card_ref` 作为整批的默认来源卡)。同一条重放是幂等的。
        · 标已处理 → 给 `ack`(台账下标数组)。**只有 `broken` 能 ack**,对其余档位报错而不是
          静默跳过 —— 静默会让人以为自己清掉了一条 broken,实际它还在队列里。
        """
        if bool(entries) == bool(ack):
            return {"ok": False, "error": {
                "code": "bad_request",
                "message": "一次只做一件事:给 entries(追加)或 ack(标已处理),不能都给、也不能都不给",
            }}
        owner = _ref_owner(caller_ref(principal))
        current = await invoke("get", workitem_ref)
        if isinstance(current, dict) and current.get("ok") is False:
            return current
        if owner and not _owned_by(current, owner):
            return _error(WorkItemNotFound(workitem_ref))
        if entries:
            with MUTATION.optional_approval_context(
                    approval_ref, approval_choice, approval_source):
                result = await MUTATION.execute_async(
                    "workitem_ledger", invoke_citizen, "ledger_append",
                    workitem_ref=workitem_ref, entries=entries,
                    expected_revision=expected_revision, card_ref=card_ref)
        else:
            with MUTATION.optional_approval_context(
                    approval_ref, approval_choice, approval_source):
                result = await MUTATION.execute_async(
                    "workitem_ledger", invoke_citizen, "ledger_ack",
                    workitem_ref=workitem_ref, indexes=ack,
                    expected_revision=expected_revision)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        # 公民的写回 `{"ok", "entry"}`;门面对外的 wire 形状**不变**(`workitem` + `concerns`)
        # —— 这是既有 API,搬实现不该改它。
        saved = result["entry"]
        return {"ok": True, "workitem": saved,
                "concerns": workitem_service.WorkItemService.concern_table(saved)}

    @expose("workitem_abandon")
    async def workitem_abandon(workitem_ref: str, reason: str,
                               approval_ref: Optional[str] = None,
                               approval_choice: Optional[str] = None,
                               approval_source: Optional[str] = None,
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
        with MUTATION.optional_approval_context(
                approval_ref, approval_choice, approval_source):
            result = await MUTATION.execute_async(
                "workitem_abandon", invoke, "abandon_plan", workitem_ref, reason,
                caller_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}

    # ── 四条 typed 写改由 WorkItemManager 反射注册(ADR 0103 · A3 · G5)────────
    #
    # 工具名与 inputSchema **逐字不变**(证明 #1:accept/cancel/create 参数集
    # 逐字相同;`workitem_update` 的 `patch` blob → 9 个 typed 字段是记账过的改进)。
    #
    # 留在本文件手写的四个,各有各的理由,不是没迁完:
    #   workitem_get / workitem_list  读面,manifest 里 status=planned,本轮不迁
    #   workitem_ledger               **一个工具两件事**(entries 追加 / ack 盖回执)
    #                                 —— 裁决 A 的 façade 形状,底下两个 typed 写是 internal
    #   workitem_abandon              **它不写 WorkItem 的任何字段**(作废后代 Card、
    #                                 root 收敛成 done,WorkItem 自己仍 active),
    #                                 所以它不是任何一种写 kind
    #
    # 三个钩子都是**横切安全边界**,属 brain-mcp 不属公民:
    import citizen_reflect as reflect
    from workitem.manager import WorkItemManager

    def _guard(name, kwargs):
        """归属闸:改一件不是你的活,回同一个 `workitem-not-found`,**不做存在性预言**。

        它是**租户不变式**不是字段约束 —— `Citizen.check()` 判不了它(它不知道"你"是谁)。
        `workitem_create` 不过这道闸:那时候东西还不存在,归属由 `injected` 的
        `created_by_ref` 决定。
        """
        ref = kwargs.get("workitem_ref")
        owner = _ref_owner(caller_ref(principal))
        if not ref or not owner:
            return
        try:
            from workitem.model import WorkItem
            manifest = WorkItem.get(ref).to_dict()
        except Exception:                     # noqa: BLE001 -- 取不到就交给下游报错
            return
        if not _owned_by(manifest, owner):
            raise WorkItemNotFound(ref)

    def _shape(error):
        """出境错误整形。**workitem 面的既有约定是返回而不是抛** —— 换掉它就是换 API。

        ★ 2026-08-10(G8):加**公民异常族 → workitem 错误码**的翻译。
        声明层依赖面是 stdlib + PyYAML,它 import 不到 `workitem_errors`,
        所以只能抛 `domain` 的族;翻译是边界的活(同 lane-b 给四个 bus 适配器
        收的那个 `_as_rejected`,026 §2 同款判据)。

        不翻的后果不是崩,是**错误码退化**:契约拒绝(冲突/校验失败)会一律
        报成 `workitem-runtime-unavailable`,而那是"服务挂了"的意思 ——
        调用方据此重试,实际重试多少次都一样。
        """
        if isinstance(error, WorkItemError):
            return _error(error)
        citizen = _citizen_code(error)
        if citizen:
            return {"ok": False, "error": {"code": citizen, "message": str(error)}}
        # 不把文件系统 / SQLite 的内部细节漏出去(既有 `invoke()` 的同一条纪律)
        return {"ok": False, "error": {
            "code": "workitem-runtime-unavailable",
            "message": "WorkItem runtime is unavailable: %s" % type(error).__name__,
        }}

    reflect.register_tools(
        mcp, WorkItemManager, io=io,
        only={n for n in ("workitem_create", "workitem_update",
                          "workitem_accept", "workitem_cancel") if n in allowed},
        inject={"created_by_ref": lambda: caller_ref(principal)},
        guard=_guard, on_error=_shape)
