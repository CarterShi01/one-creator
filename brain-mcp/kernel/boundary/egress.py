"""brain-mcp · kernel/boundary/egress — 显式字段白名单。**快照只能由本模块构造。**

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
CARD_KEYS = ("id", "title", "assignee", "status")
EVENT_KEYS = ("id", "card", "kind", "created_at")

# ⛔ 卡级 priority 退役后(ADR 0112),`severity` 失去了原来的输入轴,恒给 `medium`
# 过了一段。2026-08-12 接上真正那根轴:WorkItem 的 `impact`/`urgency` 标签 ——
# 与座舱 `workItemPriority(labels) = impact*4 + urgency` 同一套权重(cockpit/web/src/
# work-item-labels.ts),只是从原始分数压成 high/medium/low 三档(`severity` 的字段
# 类型是这三档枚举,不是分数)。
#
# `decision_queue` 本身**不查 WorkItem** —— 那会撞"看板投影是构造式白名单、不该有
# 跨域端口"这条设计(见模块头部文档字符串)。改成调用方(`snapshot.py`)传入一个
# `severity_of(board) -> str` 回调,查不到就落 `_DEFAULT_SEVERITY`——
# 缺省行为与「本次改动前」逐字一致,不传就是原样。
_DEFAULT_SEVERITY = "medium"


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


def _sev(board, severity_of):
    if severity_of is None:
        return _DEFAULT_SEVERITY
    try:
        value = severity_of(board)
    except Exception:  # noqa: BLE001 —— 查不出就退默认档,不该让一次查询失败拖垮整条队列
        return _DEFAULT_SEVERITY
    return value if value in ("high", "medium", "low") else _DEFAULT_SEVERITY


def decision_queue(digest, severity_of=None):
    """派生「等你 YES」(FIELD-MAP §1.2)。

    底层没有专门的 status,但语义是现成的:`board_digest` 里 blocked 那栏的标签
    直接就是"⚠ 等审批"。故 blocked 卡 **就是** 待裁决队列,派生是确定性的。
    blocked 的含义 = “手干不下去了,需要你给个东西/定个方向”,**不是风险审批**。

    成本异常暂不进队列——阈值未定,拍脑袋的阈值会天天误报,反噬带宽第一(ADR 0062 裁决 B)。

    ★ `action_ref` 从 `hermes-webui://kanban` 改成座舱自己的放行动作(2026-08-03)。
      旧值是一条**死路**:hermes-webui 绑 `127.0.0.1:8787`、tailnet-only
      (`docs/remote-access.md` §19「不再走公网」),而这条队列恰恰是公网座舱
      exception-first 的核心面 —— 它把「这件事等你」推到你面前,再给一个公网终端
      打不开的地址,而当时座舱自己也没有解阻动作(ADR 0083 P3 未做)。
      现在 `kanban_unblock` 在放行闭集里了,指回自己。

    ★ 该 ref **必须自带 board**(2026-08-03 追补)。首版只带 `card=`,座舱要放行时
      还得回头去 `evidence_ref` 里把 board 抠出来 —— 那等于让消费端重新拼一次
      本可以在这里说清的事,而两处拼法一旦不一致就是又一处静默漂移。
      动作引用是**自足**的:看着它就知道要对哪块板的哪张卡做什么。
    """
    out = []
    for c in _blocked_rows(digest):
        board = c.get("board")
        out.append({
            "id": f"card-{c.get('id')}",
            "kind": "blocked",
            "severity": _sev(board, severity_of),
            "board": board,
            "card": str(c.get("id")),
            "summary": f"卡 {c.get('id')}「{c.get('title')}」被阻塞,等你裁决",
            "evidence_ref": f"kanban://{board}/{c.get('id')}",
            "action_ref": f"cockpit://board/unblock?board={board}&card={c.get('id')}",
            "guide": "在座舱看板上放行该卡(kanban_unblock);解阻后按依赖自动进 ready。"
                     "要改人用 kanban_reassign。",
        })
    return out


def _blocked_rows(source):
    """兼容两种入参:**全板 blocked 列表**(新)与单板 `board_digest`(旧)。

    ★ 2026-08-06:调用方已改成传全板列表(`adapters/kanban.blocked()`)。
      旧形状**保留识别**而不是删掉 —— 这个函数在 selftest 里被直接喂过 digest,
      而且"能吃两种形状"在这里不产生歧义(一个是 list,一个是 dict)。
    """
    if isinstance(source, list):
        return source
    d = source or {}
    board = d.get("board")
    return [{**c, "board": board} for c in (d.get("blocked") or [])]


# 待人项出境白名单(构造式)。**正文不出**:`question` 是人要读的问题(必须出),
# 但卡的 body/result/评论原文一律不出 —— 座舱恒 metadata-only(ADR 0062)。
PENDING_KEYS = ("request_id", "kind", "source", "question", "options", "tool_call",
                "card", "card_title", "board", "run_id", "asked_at", "assignee")


def pending(raw, limit=100):
    """待人项。源不可达 → `None`(snapshot 省略键),不拿 `[]` 冒充"没有要你处理的"。"""
    if raw is None:
        return None
    out = []
    for item in (raw or [])[:limit]:
        options = []
        for opt in (item.get("options") or [])[:8]:
            if not isinstance(opt, dict):
                continue
            options.append({"optionId": str(opt.get("optionId") or "")[:64],
                            "name": str(opt.get("name") or "")[:64],
                            "kind": str(opt.get("kind") or "")[:32]})
        tool = item.get("tool_call") if isinstance(item.get("tool_call"), dict) else {}
        out.append({
            "request_id": str(item.get("request_id") or "")[:128],
            "kind": str(item.get("kind") or "")[:32],
            "source": str(item.get("source") or "")[:32],
            "question": str(item.get("question") or "")[:2000],
            "options": options,
            # ACP ToolCall 摘要 = 「它想干什么」,是人做判断的依据。只放行三个字段。
            "tool_call": {"title": str(tool.get("title") or "")[:200],
                          "kind": str(tool.get("kind") or "")[:32]} if tool else {},
            "card": str(item.get("card") or "")[:64],
            "card_title": str(item.get("card_title") or "")[:160],
            "board": str(item.get("board") or "")[:255],
            "run_id": item.get("run_id"),
            "asked_at": item.get("asked_at"),
            "assignee": str(item.get("assignee") or "")[:80] or None,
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
        # 运行事件可以是 Unix 秒/毫秒；出境统一成 ISO。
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
    return {str(k)[:255]: board_state(v) for k, v in (raw or {}).items()}


# ── 活跃 Runs（执行域只读投影）─────────────────────────────────────────────
RUN_STATUS = frozenset(("running", "ready", "blocked"))
RUN_HOLDER = frozenset(("human", "system", "external", "unknown"))


def _run_ref(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value or "").strip()
    return text[:64]


def _opaque_run_id(value):
    """Run ids are ordering handles, not arithmetic values.

    Legacy stores used integers; the current runtime emits ``run_<hex>``.
    Preserve either representation verbatim so every write guard can return
    the exact handle it received.  Booleans are not ids despite being ints in
    Python.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    return text[:128] or None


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
        "board": str(r.get("board") or "")[:255],
        "card_id": _run_ref(r.get("card_id")),
        "run_id": _opaque_run_id(run_id),
        "title": str(r.get("title") or "")[:160],
        "assignee": str(r.get("assignee") or "")[:80] or None,
        "status": status if status in RUN_STATUS else "unknown",
        "holder": holder if holder in RUN_HOLDER else "unknown",
        "depends_on": [_run_ref(x) for x in (r.get("depends_on") or [])][:100],
        "unlocks": [_run_ref(x) for x in (r.get("unlocks") or [])][:100],
        "last_event": event_out,
    }


def runs(raw):
    """Runs 源不可达由 snapshot 省略该键;已知为空才输出 `[]`。"""
    return [run_item(item) for item in (raw or [])][:500]


def runner_nodes(raw):
    """Runner presence projection; credentials, paths and external handles never leave Brain."""
    out = []
    for item in (raw or [])[:100]:
        health = str(item.get("health") or "unknown")
        out.append({
            "runner_id": str(item.get("runner_id") or "")[:160],
            "driver": str(item.get("driver") or "")[:80],
            "executor": str(item.get("executor") or "")[:80],
            "hand_ref": str(item.get("hand_ref") or "")[:160],
            "projects": [str(x)[:160] for x in (item.get("projects") or [])[:100]],
            "capacity": max(0, int(item.get("capacity") or 0)),
            "active": max(0, int(item.get("active") or 0)),
            "health": health if health in {"ok", "degraded", "blocked", "unknown"} else "unknown",
            "renew_errors": max(0, int(item.get("renew_errors") or 0)),
            "last_error": error_text(item.get("last_error") or "", limit=200),
            "last_seen": _ts(item.get("last_seen")),
            "online": bool(item.get("online")),
        })
    return out


def activity(raw):
    """观测全景出境裁剪:席位在场 + 项目活动 + 存量候选。

    三处刻意的裁剪,每一处都对应一类不该出境的东西:

    · **绝对路径**。候选是「哪个目录还不是项目」,人需要看见路径才能判断,所以它是
      唯一保留完整路径的一块;席位那边一个路径都不带 —— 在场不需要路径,而带上就等于
      把每台机的目录结构送出去。
    · **会话正文**。只有候选行带一句 `head_line`(200 字),没有它人只能看见一条路径、
      无从决定;已接入项目的行一个字都不带,域侧另有不变式守着。
    · **freshness 不重算**。`known=false` 已经说了「说不准」,在这里按时间戳再判一次
      等于对同一个问题给出第二个答案,而这块数据存在的全部意义就是诚实回答它。
    """
    raw = raw or {}
    seats = []
    for item in (raw.get("seats") or [])[:200]:
        freshness = str(item.get("freshness") or "unknown")
        seats.append({
            "node_id": str(item.get("node_id") or "")[:160] or None,
            "kind": str(item.get("kind") or "")[:32] or None,
            "engine": str(item.get("engine") or "")[:80] or None,
            "title": str(item.get("title") or "")[:120] or None,
            "hand_ref": str(item.get("hand_ref") or "")[:160] or None,
            "machine_ref": str(item.get("machine_ref") or "")[:160] or None,
            "project": str(item.get("project") or "")[:160] or None,
            "projects": [str(x)[:160] for x in (item.get("projects") or [])[:100]],
            "capacity": max(0, int(item.get("capacity") or 0)),
            "active": max(0, int(item.get("active") or 0)),
            "health": (str(item.get("health") or "unknown")
                       if str(item.get("health")) in {"ok", "degraded", "blocked", "unknown"}
                       else "unknown"),
            "freshness": freshness if freshness in {"fresh", "stale", "unknown"} else "unknown",
            "known": bool(item.get("known")),
            "last_seen": _ts(item.get("last_seen")),
            "age_seconds": (None if item.get("age_seconds") is None
                            else max(0, int(float(item.get("age_seconds"))))),
            "last_error": error_text(item.get("last_error") or "", limit=200),
            "undeclared": bool(item.get("undeclared")),
            "doing": [{"card_ref": str(job.get("card_ref") or "")[:200] or None,
                       "project": str(job.get("project") or "")[:160] or None,
                       "state": str(job.get("state") or "")[:40] or None,
                       "role": str(job.get("role") or "")[:80] or None}
                      for job in (item.get("doing") or [])[:20]],
        })
    projects = [{"project": str(item.get("project") or "")[:160],
                 "sessions": max(0, int(item.get("sessions") or 0)),
                 "turns": max(0, int(item.get("turns") or 0)),
                 "machines": [str(x)[:80] for x in (item.get("machines") or [])[:20]],
                 "last_at": _ts(item.get("last_at"))}
                for item in (raw.get("projects") or [])[:200]]
    candidates = [{"machine": str(item.get("machine") or "")[:80],
                   "machine_ref": str(item.get("machine_ref") or "")[:160] or None,
                   "repo_root": str(item.get("repo_root") or "")[:1024],
                   "sessions": max(0, int(item.get("sessions") or 0)),
                   "turns": max(0, int(item.get("turns") or 0)),
                   "engines": [str(x)[:40] for x in (item.get("engines") or [])[:5]],
                   "first_at": _ts(item.get("first_at")),
                   "last_at": _ts(item.get("last_at")),
                   "head_line": str(item.get("head_line") or "")[:200]}
                  for item in (raw.get("candidates") or [])[:50]]
    return {"at": _ts(raw.get("at")), "seats": seats, "projects": projects,
            "candidates": candidates,
            "unknown_seats": max(0, int(raw.get("unknown_seats") or 0))}


# ── 看板图(Card 层执行子图,ADR 0083)──────────────────────────────────────────
# `kanban_tools.subgraph(root)` = 根卡 + 它**依赖的**全部祖先卡(边 parent→child = child 依赖 parent)。
# 出境只留 metadata:id/title/assignee/status/depth + 边。**正文(body/comments/result)一律不出**
# —— 那是按需端点的事(ADR 0062 metadata-only 一个字不放松)。
#
# ★ 2026-08-01 修订(ADR 0083 §3.3 原定 5 态归并,现改为**保留 6 个生产态**):
#   看板要在 Cockpit 里原生呈现,列就必须与 Backlog 契约一致:
#   `triage/todo/ready/running/blocked/done` 六列。把 triage/todo 归并进 ready 会让
#   「待分诊」和「已就绪」在同一列里,人分不出哪些还没被看过。归并是我为简化做的,不是需求。
#   `archived` 不成列(它是退场态),但保留为状态色,供图上的节点着色。
BOARD_CARD_STATUS = frozenset((
    "triage", "todo", "ready", "running", "blocked", "done", "archived", "unknown",
))

# 看板列序 = Backlog 业务契约原序。`archived` 与 `unknown` 刻意不成列:
# 前者是退场态(按需查归档),后者是"我们没认出来"——给它一列等于把故障做成常态。
BOARD_COLUMNS = ("triage", "todo", "ready", "running", "blocked", "done")

# 只映射**真实存在**的 legacy 值(`scheduled`/`review` 在旧板上出现过)。
# 六个生产态一律恒等映射 —— 归并只用于消灭历史遗留,不用于压缩语义。
_BOARD_STATUS_ALIAS = {
    "triage": "triage",
    "todo": "todo",
    "scheduled": "todo",     # legacy:排期中 ≈ 待办(还没进 ready 队列)
    "ready": "ready",
    "running": "running",
    "blocked": "blocked",
    "review": "blocked",     # legacy:待评审 = 等人,与 blocked 同义(都是"等你")
    "done": "done",
    "archived": "archived",
}


def board_status(raw):
    """Backlog/legacy status → 契约闭集。**认不出就是 `unknown`,绝不猜**。

    刻意不把未知值兜进 `ready`:把一张 done 卡显示成待办,比显示成 unknown 危险得多。
    """
    return _BOARD_STATUS_ALIAS.get(str(raw or "").strip().lower(), "unknown")


def board_card(raw):
    """看板列里的一张卡(metadata-only)。构造式白名单:不 pick 就不存在。

    `run_id` 必须原样出境 —— 写动作靠它做 run-id 守卫(ADR 0010)。拿不到是 `None`,
    **不是 0**:0 是一个合法的 run id 形状,会让守卫误判成"有 run"。
    """
    c = raw or {}
    run_id = c.get("run_id", c.get("current_run_id"))
    return {
        "id": str(c.get("id"))[:64],
        "title": str(c.get("title") or "")[:160],
        "assignee": str(c.get("assignee") or "")[:80] or None,
        "status": board_status(c.get("status")),
        "run_id": _opaque_run_id(run_id),
        "lease": _lease(c.get("lease")),
    }


def _lease(raw):
    """租约投影(S4f,2026-08-11):`{holder, expires_in_s}`,没有则 `None`。

    **这一列只能由 OC 出** —— Backlog 没有 lease 概念，
    holder 来自 principal `work.runtime-db`。
    座舱上"这张卡现在谁占着、还有多久过期"是人判断"要不要插手"的第一信息。

    ⚠️ 本函数**只做投影,不查库**(构造式白名单纪律):调用方先用
    `work_lease.held_map(board)` 一次拿全板租约再喂进来。逐卡查会是 N+1,
    而看板每次刷新都要全量 —— `adapters/kanban.py:26` 那条注释已经为扫描成本吃过一次亏。

    `run_id` 刻意**不**出境:卡上已经有 `run_id`(run-id 守卫用),租约里再出一个
    会让消费者分不清该信哪个。租约的 run_id 是**内部定序**用的,不是给人看的。
    """
    if not isinstance(raw, dict):
        return None
    holder = str(raw.get("holder") or "").strip()
    if not holder:
        return None
    expires = raw.get("expires_in_s")
    return {"holder": holder[:80],
            "expires_in_s": int(expires) if isinstance(expires, int) else None}


def board(raw, per_column=200):
    """一块板 → 六列投影。`None`(取不到)原样传,与"查过了这块板是空的"是两回事。

    每列各自截断并**如实报 `truncated`**:看板最容易骗人的方式就是"只显示前 N 张却
    让人以为是全部",然后照着一个不完整的板做决定。
    """
    if raw is None:
        return None
    b = raw or {}
    columns = {}
    truncated = {}
    for name in BOARD_COLUMNS:
        items = list((b.get("columns") or {}).get(name) or [])
        columns[name] = [board_card(c) for c in items[:per_column]]
        truncated[name] = len(items) > per_column
    return {
        "board": str(b.get("board") or "")[:255],
        "cursor": int(b.get("cursor") or 0),
        "columns": columns,
        "truncated": truncated,
        # 事件复用既有 event() 白名单(payload 整体不出,只放行 discovery/gate 的 need)
        "recent_events": [event(e) for e in (b.get("recent_events") or [])][:50],
    }


def boards_detail(raw, per_column=200):
    """多块板。源不可达 → `None`(snapshot 省略键);逐块取不到的跳过,不填占位。"""
    if raw is None:
        return None
    out = []
    for item in (raw or []):
        got = board(item, per_column=per_column)
        if got is not None:
            out.append(got)
    return out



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
        "run_id": _opaque_run_id(run_id),
        "lease": _lease(n.get("lease")),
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
        "board": str(g.get("board") or "")[:255],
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


# ── 定时任务(cron):只读投影 ─────────────────────────────────────────────────
# 回答的是「系统在我不看的时候自己在干什么」—— 属于创始人必须看见的产能事实。
#
# ★★ 构造式白名单在这里承的是**安全**职责,不只是整洁:
#   cron job 的 `prompt` / `script` 是**自由文本**,而它们**定时、无人在环地**成为
#   agent 的指令。快照是**常驻的**、每个 cockpit 消费者都拿得到 —— 把正文投进来
#   等于让一份 agent 指令长驻在公网面板的内存里,既泄漏意图也给了 injection 的靶子。
#   所以这里只出**存在性**(`has_prompt` / `has_script`)与调度事实,正文一个字不出。
#   想看正文 → 走按需详情(`cron_get`,founder 座舱专属),那是正文的唯一出口,
#   与 ADR 0083 的 `kanban_card` 同一条纪律。
#
# 同理不出:`workdir`(私域绝对路径)· `toast_notifications`(webui 的 UI 偏好,与座舱无关)。
CRON_STATE = frozenset(("idle", "running", "disabled", "error", "unknown"))
_CRON_STATE_ALIAS = {
    "idle": "idle", "ok": "idle", "scheduled": "idle", "waiting": "idle",
    "running": "running", "active": "running",
    "disabled": "disabled", "paused": "disabled", "off": "disabled",
    "error": "error", "failed": "error", "failure": "error",
}


def cron_state(raw, enabled=True):
    """job 运行态 → 契约闭集。认不出就是 `unknown`。

    `enabled=False` **压过**一切:一个被关掉的 job 不管上次跑成什么样,现在都是 disabled
    —— 显示成 idle 会让人以为它今晚还会跑。
    """
    if not enabled:
        return "disabled"
    return _CRON_STATE_ALIAS.get(str(raw or "").strip().lower(), "unknown")


def cron_job(raw):
    """一个 cron job → metadata-only 投影。"""
    j = raw or {}
    enabled = bool(j.get("enabled", True))
    prompt = j.get("prompt")
    script = j.get("script")
    skills = [str(s)[:64] for s in (j.get("skills") or []) if str(s or "").strip()][:32]
    return {
        "id": str(j.get("id") or "")[:64],
        "name": str(j.get("name") or "")[:160],
        # schedule 是 cron 表达式(`0 */4 * * *`)—— 结构化调度事实,不是正文。
        "schedule": str(j.get("schedule") or "")[:120],
        "schedule_display": str(j.get("schedule_display") or "")[:160] or None,
        "enabled": enabled,
        "state": cron_state(j.get("state") or j.get("last_status"), enabled=enabled),
        "next_run_at": _ts(j.get("next_run_at")),
        "last_run_at": _ts(j.get("last_run_at")),
        "last_status": str(j.get("last_status") or "")[:40] or None,
        # 错误文本经 error_text() 剥掉绝对路径后才出(它可能带私域目录)。
        "last_error": error_text(j.get("last_error"), limit=200) if j.get("last_error") else None,
        "profile": str(j.get("profile") or "")[:64] or None,
        "model": str(j.get("model") or "")[:64] or None,
        "provider": str(j.get("provider") or "")[:64] or None,
        "skills": skills,
        "deliver": str(j.get("deliver") or "")[:64] or None,
        "repeat": bool(j.get("repeat")) if j.get("repeat") is not None else None,
        # `no_agent=True` = 纯脚本、不喂大脑 → 它是**可控**的那一档,值得在 UI 上区分。
        "no_agent": bool(j.get("no_agent")),
        # ★ 只出存在性,不出正文(见本节顶部)。
        "has_prompt": bool(str(prompt or "").strip()),
        "has_script": bool(str(script or "").strip()),
    }


def cron_jobs(raw, limit=200):
    """全部 job。源不可达 → `None`(snapshot 省略键);`[]` = 查过了、一个都没有。"""
    if raw is None:
        return None
    return [cron_job(j) for j in (raw or [])][:limit]

# ── WorkItem refs ───────────────────────────────────────────────────────────
# Keep this allow-list complete with the Context resource registry. The scheme
# coverage test guards against silently dropping valid refs at the boundary.
WORKITEM_REF_SCHEMES = frozenset((
    "agent", "artifact", "brain-mcp", "external", "goal", "hand", "hermes-webui",
    "https", "infra", "kanban", "memory", "principal", "project", "records", "repo",
    "desk", "runlog", "work", "workitem", "workflow",
))


def _workitem_ref(value):
    text = str(value or "").strip()
    match = re.match(r"^([a-z][a-z0-9+.-]*)://[^\s]{1,2048}$", text)
    return text if match and match.group(1) in WORKITEM_REF_SCHEMES else None


def _workitem_refs(values, limit=100):
    refs = []
    for value in values or []:
        ref = _workitem_ref(value)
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
    try:
        from oc_app.domains.workitem.models import work_unit_ref
        unit_ref = work_unit_ref(context)
    except (ImportError, TypeError, ValueError):
        unit_ref = None
    return {
        "id": str(item.get("id") or "")[:160],
        "project_ref": _workitem_ref(item.get("project_ref")) or "project://unknown",
        "title": str(item.get("title") or "Untitled WorkItem")[:160],
        "objective": str(item.get("objective") or "")[:8000],
        "goal_refs": _workitem_refs(item.get("goal_refs"), 64),
        "success_criteria": [str(value)[:2000] for value in
                             (item.get("success_criteria") or [])][:64],
        "constraints": [str(value)[:2000] for value in (item.get("constraints") or [])][:64],
        "labels": _workitem_labels(item.get("labels")),
        "business_status": (business_status if business_status in WORKITEM_BUSINESS_STATUS
                            else "active"),
        "execution_state": (execution_state if execution_state in WORKITEM_EXECUTION_STATE
                             else "unknown"),
        "execution_summary": _workitem_summary(execution.get("summary")),
        "current_role_refs": (_workitem_refs(execution.get("current_role_refs"), 64)
                              if execution.get("current_role_refs") is not None else None),
        "current_hand_refs": (_workitem_refs(hands, 32) if hands is not None else None),
        "exceptions": _workitem_exceptions(execution.get("exceptions")),
        "work_unit_ref": _workitem_ref(unit_ref),
        "artifact_index_ref": _workitem_ref(item.get("artifact_index_ref")),
        "coordinator_role_ref": _workitem_ref(policy.get("coordinator_role_ref")),
        "required_role_refs": _workitem_refs(policy.get("required_role_refs"), 64),
        "allowed_role_refs": _workitem_refs(policy.get("allowed_role_refs"), 128),
        "preferred_hand_refs": _workitem_refs(policy.get("preferred_hand_refs"), 32),
        "allowed_hand_refs": _workitem_refs(policy.get("allowed_hand_refs"), 64),
        "workflow_ref": _workitem_ref(policy.get("workflow_ref")),
        "tool_policy": dict(policy.get("tool_policy"))
        if isinstance(policy.get("tool_policy"), dict) else None,
        "root_card_ref": _workitem_ref(runtime.get("root_card_ref")),
        # 板名必须出境(ADR 0087 修订)。在此之前它被丢弃,座舱只能从
        # `root_card_ref` 里抠板名 —— 而 binding 未完成时那个字段是 null,
        # 于是刚建的活**没有任何板句柄**。板一分之后这个洞立刻显形:
        # 座舱要靠它把板与活对上,partner 的可见板集合也要靠它重建。
        "board_ref": _workitem_ref(runtime.get("board_ref")),
        "execution_surface_ref": "cockpit://workitems/board",
        "created_by_ref": _workitem_ref(item.get("created_by_ref")),
        "created_at": _ts(item.get("created_at")),
        "updated_at": _ts(item.get("updated_at")),
    }


def workitems(raw):
    """WorkItem source unavailable is key absence; a known-empty Store is `[]`."""
    return [workitem_item(item) for item in (raw or [])][:1000]


# ── Records(metadata-only 权威回执索引)──────────────────────────────────────
RECORD_TYPE = frozenset(("answer", "change", "run", "workitem"))
RECORD_OUTCOME = frozenset(("answered", "degraded", "applied", "staged", "completed",
                            "accepted", "failed", "canceled", "rejected"))
RECORD_REF_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                "infra", "message", "snapshot", "profile", "intent", "kanban",
                                "repo", "work", "brain-mcp", "records", "workitem",
                                # cron 写动作的回执指向 `cron://<job_id>`。少这一项,
                                # `_record_ref` 会**静默丢掉**那个 ref —— 回执照样落库,
                                # 只是 targets 空了,而空 targets 的审计条目没人会去查。
                                "cron",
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
              "freshness_hours",
              # 关系派生的两格(2026-08-11,`docs/design/6-infra/infra.md` §三/§四)
              "expectations", "impacted_capabilities")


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
    # ── 每条断言的明细 ───────────────────────────────────────────────────
    # `health_detail` 是**聚合后的一句话**;一个对象挂两条断言时它会被拼成长串,
    # 人看不出**哪一条红了** —— 而那正是决定去修什么的信息。仍是构造式:pick 才有。
    out["expectations"] = [
        {"name": str(e.get("name") or "")[:80],
         "severity": e.get("severity") if e.get("severity") in ("critical", "warn") else "warn",
         "state": e.get("state") if e.get("state") in ("ok", "red", "skip") else "skip",
         "detail": str(e.get("detail") or "")[:200],
         "source": e.get("source") if e.get("source") in ("declared", "derived") else "derived"}
        for e in (a.get("expectations") or [])[:12] if isinstance(e, dict)
    ]
    # ── 波及面 ───────────────────────────────────────────────────────────
    # 这条红**会让哪些能力失能**。用能力数而不是可达节点数:所有组件都 runs_on
    # 唯一那台 host 机,节点数没有区分度;能力才是人真正损失的东西。
    out["impacted_capabilities"] = [str(x)[:80] for x
                                    in (a.get("impacted_capabilities") or [])[:32]]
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
                "substrate", "remote", "exposure", "status")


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
    status = str(r.get("status") or "active").strip()
    out["status"] = status if status in ("active", "paused", "archived") else "paused"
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
    """`team/.gen/views/portal.json` → Cockpit 四镜头的构造式白名单。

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
              "kind", "project", "ref",
              "updated_at", "mtime", "size", "bytes", "remote"):
        v = e.get(k)
        if v is not None:
            out[k] = v if isinstance(v, (int, float)) else str(v)[:200]
    return out or {"name": str(e)[:200]}


def index(items, limit=200):
    return [index_entry(e) for e in (items or [])[:limit]]


# ── First-class Authority metadata projections ─────────────────────────────
def memory_snapshot(raw):
    """Memory metadata only. Bodies and physical paths have no output slot."""
    source = raw or {}

    def row(item):
        item = item or {}
        return {key: item.get(key) for key in
                ("name", "slug", "scope", "bytes", "remote", "ref")
                if item.get(key) is not None}

    current = source.get("current")
    return {"global": [row(item) for item in (source.get("global") or [])[:20]],
            "projects": [row(item) for item in (source.get("projects") or [])[:500]],
            "current": row(current) if isinstance(current, dict) else None}


def desk_snapshot(raw):
    """Bounded shallow Desk metadata; strong etags and file bodies stay private."""
    source = raw or {}
    entries = []
    for item in (source.get("entries") or [])[:200]:
        item = item or {}
        entries.append({key: item.get(key) for key in
                        ("ref", "name", "kind", "size", "mtime", "mime")
                        if item.get(key) is not None})
    return {"root_ref": str(source.get("root_ref") or "")[:2048],
            "entries": entries, "truncated": bool(source.get("truncated"))}


def project_intent_snapshot(raw):
    """Project Intent graph index (ADR 0109). Node bodies have no output slot.

    `body` is the one field deliberately absent from the allowlist below: it
    is the node's prose, and letting it through would broadcast every node's
    full text on every snapshot refresh -- the exact failure the notebook
    contract already rules out. Bodies travel one node at a time, on demand.

    ⚠️ Not to be confused with the public-side write proposal queue that also
    calls itself "intents". That one is a queue of pending declaration writes;
    this is a Project's internal normative graph. Same word, unrelated objects.
    """
    source = raw or {}
    nodes = []
    for item in (source.get("nodes") or [])[:500]:
        item = item or {}
        nodes.append({key: item.get(key) for key in
                      ("ref", "kind", "state", "title", "truth",
                       "refinement_mode", "ordinal", "revision")
                      if item.get(key) is not None})
    edges = []
    for edge in (source.get("edges") or [])[:2000]:
        edge = edge or {}
        edges.append({key: edge.get(key) for key in ("source", "relation", "target")
                      if edge.get(key) is not None})
    return {"project_ref": str(source.get("project_ref") or "")[:2048],
            "fingerprint": str(source.get("fingerprint") or "")[:128],
            "nodes": nodes,
            "edges": edges,
            "root_intents": [str(ref)[:2048]
                             for ref in (source.get("root_intents") or [])[:200]],
            "errors": [str(err)[:512] for err in (source.get("errors") or [])[:50]]}


def storage_health(raw):
    """Receipt-only Storage health egress.

    Metrics are recursively restricted to numbers and booleans. This makes it
    impossible for a Doctor path, principal, table name, Git identity, or error
    body to cross even if a receipt is tampered with.
    """
    source = raw or {}
    items = {}
    for name, item in (source.get("items") or {}).items():
        if not isinstance(item, dict) or len(items) >= 32:
            continue
        metrics = {str(key)[:80]: value for key, value in (item.get("metrics") or {}).items()
                   if isinstance(value, (bool, int, float))}
        items[str(name)[:80]] = {"available": bool(item.get("available")),
                                 "ok": (bool(item.get("ok"))
                                        if item.get("available") else None),
                                 "metrics": metrics}
    summary = source.get("summary") or {}
    return {"available": bool(source.get("available")),
            "stale": bool(source.get("stale")),
            "generated_at": _ts(source.get("generated_at")),
            "age_seconds": (max(0, int(source["age_seconds"]))
                            if isinstance(source.get("age_seconds"), (int, float)) else None),
            "ok": (bool(source.get("ok")) if source.get("available") else None),
            "items": items,
            "summary": {key: max(0, int(summary.get(key) or 0))
                        for key in ("total", "healthy", "unhealthy", "unavailable")}}
