"""brain-mcp · gate/egress — 显式字段白名单。**快照只能由本模块构造。**

不变式(PLAN §4.3):不允许"把对象序列化出去再删几个字段"——本模块 pick 什么,快照里就只有什么。
多出来的字段进不去,是**构造**上的保证,不是过滤上的保证。

两条内容红线:
  · **只记计数,不记内容** —— 成本类一律只留数值叶子,字符串全丢(`numbers_only`)。
    · **声明可出,运行正文不出** —— memory / notebook 只出索引;Team 可出职责、资源声明与
        resolve 后的绑定关系,但 prompt / note / candidate / suggestion / 对话 / 凭据绝不出境。
"""
import datetime
import re

# ── 看板 ────────────────────────────────────────────────────────────────────
CARD_KEYS = ("id", "title", "assignee", "status", "priority")
EVENT_KEYS = ("id", "card", "kind", "created_at")

_SEV = {1: "high", 2: "high", 3: "medium", 4: "low", 5: "low"}


def card(c):
    return {k: c.get(k) for k in CARD_KEYS}


def event(e):
    out = {k: e.get(k) for k in EVENT_KEYS}
    # payload 整体不出;只放行 discovery/gate 的 need 一个键(digest 自己也只用它)
    need = (e.get("payload") or {}).get("need") if isinstance(e.get("payload"), dict) else None
    if need:
        out["need"] = str(need)[:200]
    return out


def pipeline(digest):
    """`board_digest()` → work_pipeline。注意:digest 的 `text` 字段是预渲染中文大段,**不出**。"""
    d = digest or {}
    return {
        "board": d.get("board"),
        "cursor": d.get("cursor"),
        "ready": [card(c) for c in (d.get("ready") or [])],
        "running": [card(c) for c in (d.get("running") or [])],
        "blocked": [card(c) for c in (d.get("blocked") or [])],
        "recent_events": [event(e) for e in (d.get("recent_events") or [])],
    }


def _sev(priority):
    try:
        return _SEV.get(int(priority), "medium")
    except (TypeError, ValueError):
        return "medium"


def decision_queue(digest):
    """派生「等你 YES」(FIELD-MAP §1.2)。

    底层没有专门的 status,但语义是现成的:`board_digest` 里 blocked 那栏的标签
    直接就是"⚠ 等审批"。故 blocked 卡 **就是** 待裁决队列,派生是确定性的。
    blocked 的含义 = “手干不下去了,需要你给个东西/定个方向”,**不是风险审批**。

    成本异常暂不进队列——阈值未定,拍脑袋的阈值会天天误报,反噬带宽第一(ADR 0062 裁决 B)。
    """
    d = digest or {}
    board = d.get("board")
    out = []
    for c in d.get("blocked") or []:
        out.append({
            "id": f"card-{c.get('id')}",
            "kind": "blocked",
            "severity": _sev(c.get("priority")),
            "summary": f"卡 {c.get('id')}「{c.get('title')}」被阻塞,等你裁决",
            "evidence_ref": f"kanban://{board}/{c.get('id')}",
            "action_ref": "brain-mcp 座舱工具:kanban_complete / kanban_block / kanban_claim",
            "guide": "在看板上处理该卡;解阻后由 bridge 或座舱继续推进",
        })
    return out


# ── 成本:只留数值,丢弃一切字符串 ────────────────────────────────────────────
def numbers_only(obj, _depth=0):
    """递归只保留数值叶子(int/float/bool),字符串与其他类型一律丢弃。

    这条规则让「只记计数,不记内容」成为**构造性**保证:无论底层 usage 探头的形状怎么变、
    将来多出什么字段,字符串都出不去。深度上限防病态结构。
    """
    if _depth > 6:
        return None
    if isinstance(obj, bool) or isinstance(obj, (int, float)):
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "__error__":          # 探头失败标记:保留布尔化的事实,不带原文
                out["__failed__"] = True
                continue
            got = numbers_only(v, _depth + 1)
            if got is not None and got != {}:
                out[str(k)[:64]] = got
        return out
    if isinstance(obj, (list, tuple)):
        # 列表只保留"有多少个",不保留内容
        return {"count": len(obj)}
    return None


def cost(sweep_out):
    return numbers_only(sweep_out or {})


# ── 每板状态(ADR 0065 裁决 A · brief B5)────────────────────────────────────
# 只出**卡 id 与时间戳**,不出标题/正文/assignee —— 项目频道要的是"有几张、多久没动",
# 不是"谁在干什么"(那是看板自己的面)。构造式:pick 什么才有什么。
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]?[\d:.+-]*Z?$")


def _ts(v):
    """时间戳出境统一成 ISO 字符串;认不出就是 None(**不猜、不填今天**)。"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        # Hermes kanban 的 task_events.created_at 在当前库里是 Unix 秒;兼容毫秒。
        ts = float(v)/1000 if float(v) > 100000000000 else float(v)
        try:
            return datetime.datetime.fromtimestamp(
                ts, datetime.timezone.utc
            ).isoformat().replace("+00:00", "Z")
        except (OSError, OverflowError, ValueError):
            return None
    s = str(v or "").strip()
    return s[:40] if s and _ISO.match(s) else None


def board_state(bs):
    """一块板 → 快照条目。计数用 id 列表(下游只 len(),但保留 id 便于回链)。"""
    b = bs or {}
    out = {}
    for k in ("running", "blocked", "ready"):
        out[k] = [str(x)[:64] for x in (b.get(k) or [])][:500]
    out["oldest_blocked_at"] = _ts(b.get("oldest_blocked_at"))
    out["last_move_at"] = _ts(b.get("last_move_at"))
    return out


def boards(raw):
    """`{board: state}` 整体过白名单。`None`(看板不可达)原样传 —— 它与 `{}` 语义不同。"""
    if raw is None:
        return None
    return {str(k)[:64]: board_state(v) for k, v in (raw or {}).items()}


# ── 活跃 Runs(Hermes kanban 只读投影)────────────────────────────────────────
RUN_STATUS = frozenset(("running", "ready", "blocked"))
RUN_HOLDER = frozenset(("human", "system", "external", "unknown"))


def run_item(raw):
    """一条 native run → metadata-only 快照。正文/result/event payload 一律不出。"""
    r = raw or {}
    status = str(r.get("status") or "")
    holder = str(r.get("holder") or "unknown")
    event_raw = r.get("last_event") if isinstance(r.get("last_event"), dict) else None
    event_out = None
    if event_raw:
        event_out = {
            "id": int(event_raw.get("id")),
            "kind": str(event_raw.get("kind") or "")[:40],
            "created_at": _ts(event_raw.get("created_at")),
        }
    run_id = r.get("run_id")
    return {
        "board": str(r.get("board") or "")[:64],
        "card_id": int(r.get("card_id")),
        "run_id": int(run_id) if run_id is not None else None,
        "title": str(r.get("title") or "")[:160],
        "assignee": str(r.get("assignee") or "")[:80] or None,
        "status": status if status in RUN_STATUS else "unknown",
        "holder": holder if holder in RUN_HOLDER else "unknown",
        "depends_on": [int(x) for x in (r.get("depends_on") or [])][:100],
        "unlocks": [int(x) for x in (r.get("unlocks") or [])][:100],
        "last_event": event_out,
    }


def runs(raw):
    """Runs 源不可达由 snapshot 省略该键;已知为空才输出 `[]`。"""
    return [run_item(item) for item in (raw or [])][:500]


# ── 看板图(Card 层执行子图,ADR 0083)──────────────────────────────────────────
# `kanban_tools.subgraph(root)` = 根卡 + 它**依赖的**全部祖先卡(边 parent→child = child 依赖 parent)。
# 出境只留 metadata:id/title/assignee/status/depth + 边。**正文(body/comments/result)一律不出**
# —— 那是按需端点的事(ADR 0062 metadata-only 一个字不放松)。
BOARD_CARD_STATUS = frozenset(("ready", "running", "blocked", "done", "archived", "unknown"))

# Hermes 生产态 5 个 + legacy 4 个。归并在**这里**做,不在前端 ——
# 否则每个消费者都要自带一份映射表,漂了都不知道。
_BOARD_STATUS_ALIAS = {
    "ready": "ready", "todo": "ready", "scheduled": "ready", "triage": "ready",
    "running": "running",
    "blocked": "blocked", "review": "blocked",
    "done": "done",
    "archived": "archived",
}


def board_status(raw):
    """Hermes status → 契约闭集。**认不出就是 `unknown`,绝不猜**。

    刻意不把未知值兜进 `ready`:把一张 done 卡显示成待办,比显示成 unknown 危险得多。
    """
    return _BOARD_STATUS_ALIAS.get(str(raw or "").strip().lower(), "unknown")


def graph_node(raw):
    """子图里的一个卡节点。构造式白名单:不 pick 就不存在。"""
    n = raw or {}
    run_id = n.get("run_id")
    try:
        depth = int(n.get("depth"))
    except (TypeError, ValueError):
        depth = 0
    return {
        "id": str(n.get("id"))[:64],
        "title": str(n.get("title") or "")[:160],
        "assignee": str(n.get("assignee") or "")[:80] or None,
        "status": board_status(n.get("status")),
        # 写动作要原样回传它做 run-id 守卫(ADR 0010 / 0083 C2);拿不到就是 None,不是 0。
        "run_id": int(run_id) if isinstance(run_id, int) and not isinstance(run_id, bool) else None,
        "depth": max(0, depth),
    }


def card_graph(raw, limit=500):
    """`subgraph()` → 快照条目。`None`(取不到)原样传,与"查过了没有图"是两回事。

    `truncated` **必须原样出境**:图被截断时前端要显式呈现,
    装作完整 = 让人照着不完整的图做决定(ADR 0083 C3)。
    """
    if raw is None:
        return None
    g = raw or {}
    if g.get("error"):                      # 未知 root:不是"空图",是"没有这张卡"
        return None
    nodes = [graph_node(c) for c in (g.get("cards") or [])][:limit]
    known = {n["id"] for n in nodes}
    links = []
    for e in (g.get("links") or []):
        parent, child = str(e.get("parent_id"))[:64], str(e.get("child_id"))[:64]
        # 只出两端都在本图里的边 —— 悬空边会让前端画出指向虚空的线
        if parent in known and child in known:
            links.append({"parent": parent, "child": child})
    return {
        "board": str(g.get("board") or "")[:64],
        "root_id": str(g.get("root_id"))[:64],
        "cards": nodes,
        "links": links[:limit * 4],
        "truncated": bool(g.get("truncated")) or len(g.get("cards") or []) > limit,
    }


def card_graphs(raw, limit=500):
    """一组子图。源不可达 → `None`(由 snapshot 省略键);逐图取不到的那张跳过,不填占位。"""
    if raw is None:
        return None
    out = []
    for item in (raw or []):
        got = card_graph(item, limit=limit)
        if got is not None:
            out.append(got)
    return out


# ── A2A Tasks(系统级工作投影)────────────────────────────────────────────────
TASK_EXTENSION_URI = "https://oc.enjoyapier.cloud/extensions/task/v1"
TASK_STATES = frozenset((
    "TASK_STATE_UNSPECIFIED", "TASK_STATE_SUBMITTED", "TASK_STATE_WORKING",
    "TASK_STATE_INPUT_REQUIRED", "TASK_STATE_AUTH_REQUIRED", "TASK_STATE_COMPLETED",
    "TASK_STATE_FAILED", "TASK_STATE_CANCELED", "TASK_STATE_REJECTED",
))
TASK_SUBSTATES = frozenset((
    "queued", "waiting-dependency", "dependency-failed", "stalled", "waiting-agent",
    "waiting-backend", "waiting-external", "unknown",
))
TASK_HOLDERS = frozenset(("principal", "agent", "external", "none", "unknown"))
TASK_REF_SCHEMES = frozenset((
    "agent", "artifact", "brain-mcp", "external", "goal", "hand", "hermes-webui",
    "https", "infra", "kanban", "memory", "principal", "project", "records", "repo",
    "task", "workitem", "workflow",
))


def _task_ref(value):
    text = str(value or "").strip()
    match = re.match(r"^([a-z][a-z0-9+.-]*)://[^\s]{1,2048}$", text)
    return text if match and match.group(1) in TASK_REF_SCHEMES else None


def _task_refs(values, limit=100):
    refs = []
    for value in values or []:
        ref = _task_ref(value)
        if ref and ref not in refs:
            refs.append(ref)
    return refs[:limit]


# ── WorkItems(业务/Context/整体验收边界)────────────────────────────────────
WORKITEM_BUSINESS_STATUS = frozenset(("active", "accepted", "canceled"))
WORKITEM_EXECUTION_STATE = frozenset((
    "pending", "ready", "running", "blocked", "awaiting-acceptance",
    "completed", "canceled", "unknown",
))
WORKITEM_EXCEPTION_KIND = frozenset((
    "binding-failed", "graph-unavailable", "blocked-cards", "graph-truncated",
    "unknown-card-status",
))
WORKITEM_LABEL_VALUES = {
    "kind": frozenset((
        "requirement", "feature", "bugfix", "research", "experiment", "decision",
        "operation", "maintenance", "migration", "incident", "security", "compliance",
        "documentation", "refactor", "performance", "quality", "support", "content",
        "growth", "integration", "automation", "deprecation", "procurement", "governance",
    )),
    "intent": frozenset((
        "build", "repair", "validate", "learn", "decide", "operate", "protect",
        "simplify", "communicate", "grow",
    )),
    "source": frozenset((
        "founder", "customer", "partner", "agent", "monitor", "schedule", "workflow",
        "incident", "external",
    )),
    "impact": frozenset(("critical", "high", "medium", "low", "negligible")),
    "urgency": frozenset(("immediate", "soon", "normal", "whenever")),
    "risk": frozenset(("critical", "high", "medium", "low", "none")),
    "horizon": frozenset(("today", "this-week", "this-cycle", "this-quarter", "later")),
}


def _workitem_labels(raw):
    source = raw if isinstance(raw, dict) else {}
    labels = {}
    for name, allowed in WORKITEM_LABEL_VALUES.items():
        value = str(source.get(name) or "")
        if value in allowed:
            labels[name] = value
    tags = []
    for value in source.get("tags") or []:
        tag = str(value or "")[:64]
        if re.fullmatch(r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?", tag) and tag not in tags:
            tags.append(tag)
    labels["tags"] = tags[:32]
    return labels


def _workitem_summary(raw):
    source = raw if isinstance(raw, dict) else {}
    out = {"complete": bool(source.get("complete"))}
    for key in ("total", "done", "running", "blocked", "ready"):
        value = source.get(key)
        out[key] = (max(0, int(value))
                    if isinstance(value, int) and not isinstance(value, bool) else None)
    return out


def _workitem_exceptions(raw):
    output = []
    for source in raw or []:
        if not isinstance(source, dict):
            continue
        kind = str(source.get("kind") or "")
        if kind not in WORKITEM_EXCEPTION_KIND:
            continue
        count = source.get("count")
        output.append({
            "kind": kind,
            "count": max(1, int(count)) if isinstance(count, int) and not isinstance(count, bool) else 1,
            "summary": str(source.get("summary") or "")[:240],
        })
    return output[:20]


def workitem_item(raw):
    """One WorkItem -> bounded business metadata; Card bodies and graph members never leave."""
    item = raw if isinstance(raw, dict) else {}
    execution = item.get("_execution") if isinstance(item.get("_execution"), dict) else {}
    policy = item.get("execution_policy") if isinstance(item.get("execution_policy"), dict) else {}
    context = item.get("context") if isinstance(item.get("context"), dict) else {}
    runtime = item.get("runtime") if isinstance(item.get("runtime"), dict) else {}
    business_status = str(item.get("status") or "")
    execution_state = str(execution.get("state") or "")
    hands = execution.get("current_hand_refs")
    return {
        "id": str(item.get("id") or "")[:160],
        "project_ref": _task_ref(item.get("project_ref")) or "project://unknown",
        "title": str(item.get("title") or "Untitled WorkItem")[:160],
        "objective": str(item.get("objective") or "")[:8000],
        "goal_refs": _task_refs(item.get("goal_refs"), 64),
        "success_criteria": [str(value)[:2000] for value in
                             (item.get("success_criteria") or [])][:64],
        "constraints": [str(value)[:2000] for value in (item.get("constraints") or [])][:64],
        "labels": _workitem_labels(item.get("labels")),
        "business_status": (business_status if business_status in WORKITEM_BUSINESS_STATUS
                            else "active"),
        "execution_state": (execution_state if execution_state in WORKITEM_EXECUTION_STATE
                             else "unknown"),
        "execution_summary": _workitem_summary(execution.get("summary")),
        "current_role_refs": (_task_refs(execution.get("current_role_refs"), 64)
                              if execution.get("current_role_refs") is not None else None),
        "current_hand_refs": (_task_refs(hands, 32) if hands is not None else None),
        "exceptions": _workitem_exceptions(execution.get("exceptions")),
        "context_ref": _task_ref(context.get("root_ref")),
        "context_revision": str(context.get("revision"))[:160] if context.get("revision") else None,
        "artifact_index_ref": _task_ref(item.get("artifact_index_ref")),
        "coordinator_role_ref": _task_ref(policy.get("coordinator_role_ref")),
        "required_role_refs": _task_refs(policy.get("required_role_refs"), 64),
        "allowed_role_refs": _task_refs(policy.get("allowed_role_refs"), 128),
        "preferred_hand_refs": _task_refs(policy.get("preferred_hand_refs"), 32),
        "allowed_hand_refs": _task_refs(policy.get("allowed_hand_refs"), 64),
        "workflow_ref": _task_ref(policy.get("workflow_ref")),
        "root_card_ref": _task_ref(runtime.get("root_card_ref")),
        "execution_surface_ref": "hermes-webui://kanban",
        "created_by_ref": _task_ref(item.get("created_by_ref")),
        "created_at": _ts(item.get("created_at")),
        "updated_at": _ts(item.get("updated_at")),
    }


def workitems(raw):
    """WorkItem source unavailable is key absence; a known-empty Store is `[]`."""
    return [workitem_item(item) for item in (raw or [])][:1000]


def _compat_status(item):
    execution = item["execution_state"]
    state = {
        "pending": "TASK_STATE_SUBMITTED",
        "ready": "TASK_STATE_SUBMITTED",
        "running": "TASK_STATE_WORKING",
        "blocked": "TASK_STATE_INPUT_REQUIRED",
        "awaiting-acceptance": "TASK_STATE_INPUT_REQUIRED",
        "completed": "TASK_STATE_COMPLETED",
        "canceled": "TASK_STATE_CANCELED",
    }.get(execution, "TASK_STATE_UNSPECIFIED")
    roles = item.get("current_role_refs") or []
    if execution in ("blocked", "awaiting-acceptance"):
        holder = {"kind": "principal", "ref": "principal://founder"}
    elif execution in ("completed", "canceled"):
        holder = {"kind": "none"}
    elif roles:
        holder = {"kind": "agent", "ref": roles[0]}
    else:
        holder = {"kind": "unknown"}
    dynamic = {"holder": holder, "substate": (
        "queued" if execution in ("pending", "ready") else
        "waiting-agent" if execution == "running" else "unknown")}
    if execution in ("blocked", "awaiting-acceptance"):
        dynamic["nextAction"] = {
            "actor": "founder",
            "label": "Inspect WorkItem",
            "guide": "Review the WorkItem summary, then manage fine-grained execution in Hermes.",
            "surfaceRef": item["execution_surface_ref"],
        }
    return {"state": state, "timestamp": item.get("updated_at"),
            "metadata": {TASK_EXTENSION_URI: dynamic}}


def deprecated_task_item(raw):
    """Compatibility-only A2A-shaped carrier compiled from one WorkItem projection."""
    item = workitem_item(raw)
    roles = item.get("current_role_refs") or []
    native_refs = [item["root_card_ref"]] if item.get("root_card_ref") else []
    extension = {
        "schemaVersion": 1,
        "deprecated": True,
        "projectionSource": "workitems",
        "title": item["title"],
        "objective": item["objective"],
        "labels": item["labels"],
        "projectRef": item["project_ref"],
        "goalRefs": item["goal_refs"],
        "successCriteria": item["success_criteria"],
        "constraints": item["constraints"],
        "createdByRef": item["created_by_ref"],
        "assignedAgentRef": roles[0] if roles else None,
        "coordinatorRef": item["coordinator_role_ref"],
        "dependencyTaskRefs": [],
        "execution": {
            "mode": "orchestrated",
            "backendRef": "infra://hermes-kanban",
            "nativeRefs": native_refs,
            "surfaceRef": item["execution_surface_ref"],
        },
    }
    evidence = [value for value in
                (item.get("context_ref"), item.get("artifact_index_ref"), item.get("root_card_ref"))
                if value]
    output = {
        "id": item["id"],
        "contextId": item["id"],
        "status": _compat_status(item),
        "metadata": {TASK_EXTENSION_URI: extension},
        "evidenceRefs": evidence,
        "legacy": False,
        "updatedAt": item.get("updated_at"),
    }
    if item.get("artifact_index_ref"):
        output["artifacts"] = [{
            "artifactId": "artifact-index", "name": "Artifact Index",
            "refs": [item["artifact_index_ref"]],
        }]
    return output


def deprecated_tasks(raw):
    """One-release compatibility field. It never reads or writes the frozen Task Store."""
    return [deprecated_task_item(item) for item in (raw or [])][:1000]


def _task_status(raw):
    source = raw if isinstance(raw, dict) else {}
    state = str(source.get("state") or "TASK_STATE_UNSPECIFIED")
    out = {"state": state if state in TASK_STATES else "TASK_STATE_UNSPECIFIED"}
    timestamp = _ts(source.get("timestamp"))
    if timestamp:
        out["timestamp"] = timestamp
    message = source.get("message") if isinstance(source.get("message"), dict) else {}
    dynamic = ((message.get("metadata") or {}).get(TASK_EXTENSION_URI)
               if isinstance(message.get("metadata"), dict) else None)
    if not isinstance(dynamic, dict):
        return out
    holder_raw = dynamic.get("holder") if isinstance(dynamic.get("holder"), dict) else {}
    holder_kind = str(holder_raw.get("kind") or "unknown")
    holder = {"kind": holder_kind if holder_kind in TASK_HOLDERS else "unknown"}
    holder_ref = _task_ref(holder_raw.get("ref"))
    if holder_ref and holder["kind"] in ("principal", "agent", "external"):
        holder["ref"] = holder_ref
    elif holder["kind"] in ("principal", "agent", "external"):
        holder = {"kind": "unknown"}
    substate = str(dynamic.get("substate") or "unknown")
    status_meta = {
        "holder": holder,
        "substate": substate if substate in TASK_SUBSTATES else "unknown",
    }
    action = dynamic.get("nextAction") if isinstance(dynamic.get("nextAction"), dict) else None
    if action:
        actor = str(action.get("actor") or "")
        if actor in ("founder", "agent", "external"):
            safe_action = {
                "actor": actor,
                "label": str(action.get("label") or "")[:160],
                "guide": str(action.get("guide") or "")[:1000],
            }
            surface = _task_ref(action.get("surfaceRef"))
            if surface:
                safe_action["surfaceRef"] = surface
            status_meta["nextAction"] = safe_action
    out["metadata"] = {TASK_EXTENSION_URI: status_meta}
    return out


def _task_metadata(raw, snapshot):
    ext = ((raw.get("metadata") or {}).get(TASK_EXTENSION_URI)
           if isinstance(raw.get("metadata"), dict) else None)
    ext = ext if isinstance(ext, dict) else {}
    out = {
        "schemaVersion": 1,
        "title": str(ext.get("title") or "Untitled Task")[:240],
        "objective": str(ext.get("objective") or "")[:4000],
        "projectRef": _task_ref(ext.get("projectRef")) or "project://unknown",
    }
    for key, maximum in (("goalRefs", 50), ("dependencyTaskRefs", 100)):
        if key in ext:
            out[key] = _task_refs(ext.get(key), maximum)
    for key in ("successCriteria", "constraints"):
        if key in ext:
            out[key] = [str(value)[:1000] for value in (ext.get(key) or [])][:50]
    for key in ("createdByRef", "assignedAgentRef", "coordinatorRef"):
        if key not in ext:
            continue
        if ext.get(key) is None and key == "coordinatorRef":
            out[key] = None
        else:
            ref = _task_ref(ext.get(key))
            if ref:
                out[key] = ref
    execution = ext.get("execution") if isinstance(ext.get("execution"), dict) else None
    if execution is not None:
        mode = str(execution.get("mode") or "")
        safe_execution = {"mode": mode if mode in ("self", "delegated", "orchestrated") else "unknown"}
        backend_ref = _task_ref(execution.get("backendRef"))
        safe_execution["backendRef"] = backend_ref
        native_refs = list(execution.get("nativeRefs") or [])
        binding = snapshot.get("binding") if isinstance(snapshot.get("binding"), dict) else None
        if binding and binding.get("native_ref"):
            native_refs.append(binding["native_ref"])
        safe_execution["nativeRefs"] = _task_refs(native_refs)
        surface_ref = _task_ref(execution.get("surfaceRef"))
        if surface_ref:
            safe_execution["surfaceRef"] = surface_ref
        out["execution"] = safe_execution
    return {TASK_EXTENSION_URI: out}


def _task_artifacts(raw):
    artifacts = []
    for artifact in raw or []:
        refs = []
        for part in artifact.get("parts") or []:
            if not isinstance(part, dict):
                continue
            ref = _task_ref(part.get("url"))
            if ref:
                refs.append(ref)
        artifacts.append({
            "artifactId": str(artifact.get("artifactId") or "")[:160],
            "name": str(artifact.get("name") or "")[:240] or None,
            "refs": refs[:50],
        })
    return artifacts[:100]


def _task_attempt(raw):
    attempt = raw if isinstance(raw, dict) else None
    if not attempt:
        return None
    state = str(attempt.get("state") or "")
    executor_ref = _task_ref(attempt.get("executorRef"))
    hand_ref = _task_ref(attempt.get("handRef"))
    if state not in ("active", "closed") or not executor_ref:
        return None
    out = {
        "id": str(attempt.get("id") or "")[:256],
        "executorRef": executor_ref,
        "handRef": hand_ref,
        "state": state,
        "startedAt": _ts(attempt.get("startedAt")),
        "heartbeatAt": _ts(attempt.get("heartbeatAt")),
        "endedAt": _ts(attempt.get("endedAt")),
        "outcome": str(attempt.get("outcome") or "")[:160] or None,
    }
    return out


def task_item(raw):
    """One Task -> bounded A2A/OC metadata. History, Parts text, and backend payload never leave."""
    item = raw or {}
    snapshot = item.get("_snapshot") if isinstance(item.get("_snapshot"), dict) else {}
    out = {
        "id": str(item.get("id") or "")[:256],
        "status": _task_status(item.get("status")),
        "metadata": _task_metadata(item, snapshot),
        "evidenceRefs": _task_refs(snapshot.get("evidenceRefs")),
        "legacy": bool(snapshot.get("legacy")),
    }
    if "contextId" in item:
        out["contextId"] = str(item.get("contextId") or "")[:256] or None
    if "artifacts" in item:
        out["artifacts"] = _task_artifacts(item.get("artifacts"))
    attempt = _task_attempt(snapshot.get("attempt"))
    if attempt:
        out["attempt"] = attempt
    updated = _ts(item.get("updatedAt"))
    if updated:
        out["updatedAt"] = updated
    return out


def tasks(raw):
    """Task sources unavailable is represented by snapshot key absence; known-empty is `[]`."""
    projected = [task_item(item) for item in (raw or [])][:1000]
    authoritative_native = set()
    for item in projected:
        if item["legacy"]:
            continue
        execution = item["metadata"][TASK_EXTENSION_URI].get("execution") or {}
        authoritative_native.update(execution.get("nativeRefs") or [])
    output = []
    seen_ids = set()
    for item in projected:
        if item["id"] in seen_ids:
            continue
        execution = item["metadata"][TASK_EXTENSION_URI].get("execution") or {}
        if item["legacy"] and authoritative_native.intersection(execution.get("nativeRefs") or []):
            continue
        seen_ids.add(item["id"])
        output.append(item)
    return output


# ── Records(metadata-only 权威回执索引)──────────────────────────────────────
RECORD_TYPE = frozenset(("answer", "change", "run", "task", "workitem"))
RECORD_OUTCOME = frozenset(("answered", "degraded", "applied", "staged", "completed",
                            "accepted", "failed", "canceled", "rejected"))
RECORD_REF_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                "infra", "message", "snapshot", "profile", "intent", "kanban",
                                "repo", "brain-mcp", "records", "task", "workitem",
                                "artifact", "https"))


def _record_ref(value):
    text = str(value or "").strip()
    match = re.match(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$", text)
    return text if match and match.group(1) in RECORD_REF_SCHEMES else None


def record_item(raw):
    """One durable receipt -> outbound metadata. Body/result fields cannot cross."""
    item = raw or {}
    kind = str(item.get("type") or "")
    outcome = str(item.get("outcome") or "")
    out = {
        "schema_version": 1,
        "receipt_id": str(item.get("receipt_id") or "")[:128],
        "type": kind if kind in RECORD_TYPE else "unknown",
        "timestamp": _ts(item.get("timestamp")),
        "actor": str(item.get("actor") or "")[:128],
        "target_refs": [ref for ref in (_record_ref(v) for v in item.get("target_refs") or [])
                        if ref][:20],
        "outcome": outcome if outcome in RECORD_OUTCOME else "unknown",
        "evidence_refs": [ref for ref in
                          (_record_ref(v) for v in item.get("evidence_refs") or []) if ref][:20],
    }
    memory = _record_ref(item.get("memory_ref"))
    if memory and memory.startswith("memory://"):
        out["memory_ref"] = memory
    return out


def records(raw):
    """Records 源不可达由 snapshot 省略该键;已知为空才输出 `[]`."""
    return [record_item(item) for item in (raw or [])][:500]


# ── 健康 ────────────────────────────────────────────────────────────────────
def health_component(name, comp, state, detail):
    return {
        "name": name,
        "layer": (comp or {}).get("layer"),
        "area": (comp or {}).get("area"),
        "critical": bool((comp or {}).get("critical")),
        "state": state,                      # ok | red | skip
        "detail": (detail or "")[:200],
    }


# ── 能力注册表(ADR 0068 产能视角)────────────────────────────────────────────
# 两组同构字段(brief §9):说明书(静态)+ 管理指标(存量)。
INFRA_KEYS = ("name", "ref", "title", "description", "category", "domain", "layer",
              "platform", "engine", "machine_ref", "status", "modes", "declared_in",
              "recover_how", "presence", "health", "health_detail", "critical",
              "freshness_hours", "provides", "task_backend")


def infra_capability(atom):
    """一个能力原子 → 快照条目。**构造式**:pick 什么才有什么。

    `presence` 在 core 声明里是人写的备注串,这里**只出布尔**
    ——备注可能含未定信息,且面板只需要"在不在手上"。原串不出私域。
    """
    a = atom or {}
    out = {}
    for k in ("name", "ref", "title", "category", "domain", "layer", "platform", "engine",
              "machine_ref", "status", "declared_in", "recover_how"):
        v = a.get(k)
        if v is not None:
            out[k] = str(v)[:200]
    if a.get("description") is not None:
        out["description"] = " ".join(str(a["description"]).split())[:1200]
    if isinstance(a.get("modes"), list):
        out["modes"] = [value for value in a["modes"]
                        if value in ("interactive", "headless", "service")]
    out["presence"] = _presence(a.get("presence"))
    out["health"] = a.get("health") if a.get("health") in ("ok", "red", "skip") else "skip"
    out["health_detail"] = str(a.get("health_detail") or "")[:200]
    out["critical"] = bool(a.get("critical"))
    fh = a.get("freshness_hours")
    if isinstance(fh, (int, float)):
        out["freshness_hours"] = round(float(fh), 2)
    provides = a.get("provides")
    if isinstance(provides, list):
        out["provides"] = [value for value in provides if value in ("task-backend", "task-store")]
    backend = a.get("task_backend")
    if isinstance(backend, dict):
        safe = {}
        for key in ("ref", "driver", "protocol", "surface_ref"):
            if backend.get(key) is not None:
                safe[key] = str(backend[key])[:2048]
        safe["capabilities"] = [str(value)[:80] for value in backend.get("capabilities") or []]
        safe["health"] = backend.get("health") if backend.get("health") in ("ok", "red", "unknown") else "unknown"
        capacity = backend.get("capacity") or {}
        safe["capacity"] = {"state": capacity.get("state")
                            if capacity.get("state") in ("unknown", "available", "saturated") else "unknown"}
        if isinstance(capacity.get("max_active"), int):
            safe["capacity"]["max_active"] = capacity["max_active"]
        if isinstance(backend.get("stalled_after_sec"), int):
            safe["stalled_after_sec"] = backend["stalled_after_sec"]
        out["task_backend"] = safe
    return out


def _presence(v):
    """缺省视为在手上(既有条目未写 presence = 已在跑);写了 TODO/planned 视为未落实。"""
    if v is None:
        return True
    s = str(v).strip().lower()
    return not (s.startswith("todo") or s.startswith("planned")
                or s in ("", "no", "false", "offline", "retired"))


# ── 项目身份索引(ADR 0004/0005 + 0066 exposure)──────────────────────────────
# 刻意**不含** local_workdir / git_remote / remote_host —— 私域路径与仓库地址不出境。
# 也不含 note —— 那是物化层的私域自由备注(ADR 0069),永不出境。
PROJECT_KEYS = ("slug", "board", "title", "category", "area", "description",
                "substrate", "remote", "exposure")


def project_record(rec):
    """一条项目记录 → 快照条目。**构造式**:pick 什么才有什么。

    `exposure` 缺省 private(ADR 0066:默认不出去,出去要显式)——漏配的后果是保守而非泄漏。

    `description`(ADR 0069 的唯一路由面)**按 exposure 分级出**:只有 exposure=public
    的项目才带它出境。与 title 不同待遇是刻意的 —— title 是识别用的短标签,description
    是创始人手写的一段话,常含阶段/风险/合规等判断(公网机被攻陷 = 现成侦察材料)。
    这是 ADR 0066「默认不出去,出去要显式」的直接应用:**放宽容易、收回不能**
    (exposure 是单向门),故默认取保守那一边。
    """
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:200]}
    for k in ("board", "title", "category", "area"):
        v = r.get(k)
        if v is not None:
            out[k] = str(v)[:200]
    sub = r.get("substrate")
    if sub in ("t0", "t1", "t2"):
        out["substrate"] = sub
    out["remote"] = bool(r.get("remote"))
    out["exposure"] = "public" if str(r.get("exposure") or "").strip() == "public" else "private"
    if out["exposure"] == "public":
        d = r.get("description")
        if d:
            out["description"] = " ".join(str(d).split())[:400]   # 块标量折行 → 单行
    return out


# ── 领域声明(ADR 0076 —— 注意力配额的分母)───────────────────
# `why` / `standard` / `objects` 都是领域对象的定义信息,由创始人明确裁决可披露
# (2026-07-28)。仍走构造式白名单并限长:放行这三项不等于序列化整条私域声明。
AREA_KEYS = ("slug", "title", "why", "standard", "budget", "status", "objects")

_AREA_STATUS = ("active", "paused", "archived")


def area_record(rec):
    """一条领域声明 → 快照条目。**构造式**:pick 什么才有什么。"""
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:64],
           "title": str(r.get("title") or "")[:60]}
    for k, limit in (("why", 1200), ("standard", 400)):
        v = r.get(k)
        normalized = " ".join(str(v or "").split())[:limit]
        if not normalized:
            raise ValueError(f"area.{k} 是对象定义必填字段")
        out[k] = normalized
    try:
        out["budget"] = max(0, min(100, int(r.get("budget") or 0)))
    except (TypeError, ValueError):
        out["budget"] = 0
    st = str(r.get("status") or "").strip()
    out["status"] = st if st in _AREA_STATUS else "paused"   # 认不出就取最保守的
    objs = r.get("objects")
    if isinstance(objs, (list, tuple)):
        out["objects"] = [str(o)[:32] for o in objs][:12]
    return out


# ── 目标声明(ADR 0073 建,ADR 0076 改)───────────────────────────────────────
# `why` / `success` 是目标对象不可缺的定义信息,由创始人明确裁决可披露(2026-07-28)。
# 构造式白名单只放行这两个已知字段,并按 intent 边界限制 success 的条数与长度。
#
# ★ ADR 0076:`budget` **从这里搬走了**(配额住领域)。目标只回答"这一季要拿下什么",
#   分母不在它身上。多出 `area` —— 目标必属一个领域(单值)。
GOAL_KEYS = ("slug", "title", "why", "area", "horizon", "success", "status")

_GOAL_STATUS = ("active", "done", "dropped")


def goal_record(rec):
    """一条目标声明 → 快照条目。**构造式**:pick 什么才有什么。"""
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:64],
           "title": str(r.get("title") or "")[:60]}
    why = " ".join(str(r.get("why") or "").split())[:1200]
    if not why:
        raise ValueError("goal.why 是对象定义必填字段")
    out["why"] = why
    a = str(r.get("area") or "").strip()
    if a:
        out["area"] = a[:64]
    h = str(r.get("horizon") or "").strip()
    if h:
        out["horizon"] = h[:12]
    st = str(r.get("status") or "").strip()
    # 认不出 → `dropped`:既不冒充在跑(会污染份额与派生顶条),也不冒充达成。
    # 旧值取 `paused`,但 0076 之后 goal 没有 paused 这一档了(那是领域才有的档)。
    out["status"] = st if st in _GOAL_STATUS else "dropped"
    success = r.get("success")
    if not isinstance(success, (list, tuple)):
        raise ValueError("goal.success 是对象定义必填数组")
    out["success"] = [" ".join(str(item).split())[:200] for item in success
                      if " ".join(str(item).split())][:10]
    if not out["success"]:
        raise ValueError("goal.success 至少需要一条成功判据")
    return out


# ── 错误串:出境前抹掉宿主绝对路径 ──────────────────────────────────────────
_ABS_PATH = re.compile(r"(?:[A-Za-z]:\\|/)(?:[\w .~@+-]+[\\/]){1,}[\w .~@+-]*")


def error_text(msg, limit=300):
    """探头失败的错误串 → 可出境的版本。

    快照是 metadata-only:状态、时间、计数、引用。**宿主的绝对路径不是状态,是拓扑**——
    它泄漏私域机器的目录布局、用户名、部署结构,对攻击者是现成的侦察材料,对面板则毫无用处
    (创始人要的是"哪个源挂了",不是"挂在哪个绝对路径")。

    只保留末两段做诊断:`/home/alice/oc/hermes-home/memories` → `…/hermes-home/memories`。
    """
    def _shorten(m):
        parts = [p for p in re.split(r"[\\/]", m.group(0)) if p]
        return "…/" + "/".join(parts[-2:]) if len(parts) > 2 else m.group(0)

    return _ABS_PATH.sub(_shorten, str(msg or ""))[:limit]


# ── Team 资源门户:只出四个已声明镜头 ───────────────────────────────────────
TEAM_PORTAL_KEYS = ("stats", "roles", "resources", "health")


def _portal_text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _portal_names(values, limit=200):
    return [_portal_text(value, 200) for value in (values or [])[:limit]
            if _portal_text(value, 200)]


def team_portal(doc):
    """`team/.gen/portal.json` → Cockpit 四镜头的构造式白名单。

    只放行 stats / roles / resources / health。原文件里的 marketplaces 明细、planes、
    lifecycle、candidates、suggestions 均不 pick,因此不可能随快照出境。
    """
    raw = doc or {}
    raw_stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    by_kind = raw_stats.get("by_kind") if isinstance(raw_stats.get("by_kind"), dict) else {}
    stats = {}
    for key in ("resources", "roles", "marketplaces", "orphans", "thin_roles"):
        try:
            stats[key] = max(0, int(raw_stats.get(key) or 0))
        except (TypeError, ValueError):
            stats[key] = 0
    stats["by_kind"] = {}
    for key, value in list(by_kind.items())[:32]:
        try:
            stats["by_kind"][_portal_text(key, 64)] = max(0, int(value or 0))
        except (TypeError, ValueError):
            continue

    roles = []
    for item in (raw.get("roles") or [])[:200]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        role = {"name": name}
        for key in ("division", "hand", "project"):
            value = _portal_text(item.get(key), 200)
            if value:
                role[key] = value
        role["is_orchestrator"] = item.get("is_orchestrator") is True
        role["does"] = _portal_text(item.get("does"), 1200)
        raw_resources = item.get("resources") if isinstance(item.get("resources"), dict) else {}
        role["resources"] = {
            _portal_text(kind, 64): _portal_names(names)
            for kind, names in list(raw_resources.items())[:32]
            if isinstance(names, (list, tuple)) and _portal_text(kind, 64)
        }
        roles.append(role)

    resources = []
    for item in (raw.get("resources") or [])[:500]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        resource = {"name": name, "kind": _portal_text(item.get("kind"), 64)}
        does = _portal_text(item.get("does"), 1200)
        source = _portal_text(item.get("source"), 200)
        if does:
            resource["does"] = does
        if source:
            resource["source"] = source
        labels = item.get("labels") if isinstance(item.get("labels"), dict) else {}
        resource["labels"] = {
            key: _portal_text(labels.get(key), 200)
            for key in ("kind", "hand", "project", "division")
            if _portal_text(labels.get(key), 200)
        }
        resource["consumers"] = _portal_names(item.get("consumers"))
        resource["consumers_direct"] = _portal_names(item.get("consumers_direct"))
        resource["consumers_inherited"] = _portal_names(item.get("consumers_inherited"))
        try:
            resource["consumer_count"] = max(0, int(item.get("consumer_count") or 0))
        except (TypeError, ValueError):
            resource["consumer_count"] = len(resource["consumers"])
        resource["health"] = _portal_names(item.get("health"), limit=20)
        resources.append(resource)

    raw_health = raw.get("health") if isinstance(raw.get("health"), dict) else {}
    thin_roles = []
    for item in (raw_health.get("thin_roles") or [])[:200]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        try:
            length = max(0, int(item.get("len") or 0))
        except (TypeError, ValueError):
            length = 0
        thin_roles.append({"name": name, "len": length})
    health = {
        "orphans": _portal_names(raw_health.get("orphans")),
        "thin_roles": thin_roles,
        "no_desc": _portal_names(raw_health.get("no_desc")),
        "dup_desc": _portal_names(raw_health.get("dup_desc")),
    }
    return {"stats": stats, "roles": roles, "resources": resources, "health": health}


# ── 索引类:只出名字与时间,绝不出正文 ────────────────────────────────────────
def index_entry(e):
    """memory / notebook / team 的条目——**只带索引**。

    正文永不进快照(ADR 0062 metadata-only)。面板要改 memory 是靠写【意图】,
    不是靠先把正文显示出来。
    """
    if isinstance(e, str):
        return {"name": e[:200]}
    e = e or {}
    out = {}
    for k in ("name", "title", "slug", "path", "scope", "role", "division",
              "updated_at", "mtime", "size", "bytes", "remote"):
        v = e.get(k)
        if v is not None:
            out[k] = v if isinstance(v, (int, float)) else str(v)[:200]
    return out or {"name": str(e)[:200]}


def index(items, limit=200):
    return [index_entry(e) for e in (items or [])[:limit]]
