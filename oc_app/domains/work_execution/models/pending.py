"""WorkExecution · HITL pending —— 待人项的**唯一格式与唯一状态机**(ACP 形状)。

## 为什么这个模块必须存在

创始人 2026-08-06 的不变式:

> **真相源只有一个(Storage Work Unit 的 Backlog Card);交互触发点有两个 —— 各种手,以及 oc-cockpit。**
> 而且座舱的能力**与执行 Hand 无关**:一张卡是 Hermes、CC 还是
> Codex 执行,在座舱上能做的事必须相同。

改造前不是这样:格式(`OC_HITL_REQUEST` marker)住在 **runner 私有模块**里、座舱侧没有;
`pending → resolved` 的状态判定**根本没有实现**,只写在 `/next` 的提示词里。
**写在提示词里的状态机会被省略,写在代码里的省不掉。**

## 为什么形状照抄 ACP,而不是自己定(创始人 2026-08-06 定调)

「靠向 ACP 协议,因为以后 runner 也一样……用业界更标准的协议,减少自己造轮子的空间。」

**但 ACP 只能靠一半,这一半必须说清楚:**

| 层 | 谁负责 | 为什么 |
|---|---|---|
| 跟**执行体**说话 | **ACP**(`session/request_permission` / `options` / `outcome`) | 现成标准,零自造 |
| 跟**人**说话(持久待人项) | **本模块 + Backlog Card NOTES 边** | ACP 是 **connection-scoped** 的:请求随连接生死。而我们的硬需求是「人可能在 live run 已经死掉之后、从另一个面回答」——**ACP 结构上给不了,也不该给** |

所以本模块 = **ACP 权限请求的持久投影**。字段直接采用 ACP 的词汇:

    options: [{optionId, name, kind}]      kind ∈ allow_once|allow_always|reject_once|reject_always
    答复回 optionId

三条好处:① 将来任何 ACP 执行体接进来**零翻译**(它的 `session/request_permission`
参数直接就是这里的 payload);② 座舱只渲染一次 options,**不需要知道执行体是谁**;
③ Hermes Gateway 那套 `once/session/deny` 降级成**边界上的一次翻译**(见 `to_gateway_choice`),
不进我们的内部词汇。

## 一条策略与格式分开的取舍

ACP 有 `allow_always`,而 Hermes Gateway 的 `agent_run_approve` **刻意不接受 `always`**
(它写跨会话永久白名单,一次点击就永久放宽一个有 shell 的 agent)。

处置:**格式上保留 `allow_always`(忠实于 ACP),策略上默认不发这个 option**,
翻译层显式拒绝。格式忠实、策略收紧是两件事 —— 将来想放开是改策略,不是改格式。

## 两类待人项(比 ACP 多的那一点,刻意保持最少)

ACP 里没有独立的 "clarify" RPC —— agent 提问就是结束一轮、等下一次 `session/prompt`。
所以这里只分两类:

| kind | 对应 ACP | 人要给什么 |
|---|---|---|
| `permission` | `session/request_permission` | 选一个 `optionId` |
| `input` | 一轮结束等用户输入(含手侧「我干不下去了」) | 自由文本 |

## 格式(落在卡的 NOTES 边)

    OC_HITL_REQUEST
    ```json
    {…见 REQUEST_KEYS…}
    ```

    OC_HITL_RESOLVED
    ```json
    {"request_id":…, "option_id":…, "text":…, "by":…, "at":…}
    ```

**pending = 出现过 REQUEST 且没有同 `request_id` 的 RESOLVED。** 就这一条规则,
两个面读同一份 NOTES 得到同一个答案 —— 不可能漂。

2026-08-13 对齐四边模型：自由 comment 已退役，待人项不是“第五种评论”。请求由持 lease
的 Runner append 到 NOTES；答复由已经完成身份/请求校验的控制面 append 到同一 NOTES。
读侧仍兼容迁移前 comment rows，但所有新写只走 NOTES。

所有权：这是 ``oc_app.domains.work_execution`` 的领域状态机。它不依赖
OC App Controller、Runner 或 Cockpit；这些仅是读写 Card NOTES 真相源的适配方。
"""
import json
import re

MARKER_REQUEST = "OC_HITL_REQUEST"
MARKER_RESOLVED = "OC_HITL_RESOLVED"

# ACP `PermissionOptionKind` 全集。**照抄,不增不减** —— 增了就不是 ACP 了,
# 减了将来接一个真 ACP 执行体时会静默丢掉它的一个选项。
OPTION_KINDS = ("allow_once", "allow_always", "reject_once", "reject_always")

# 策略层:默认不发给人的 kind。见模块 docstring「格式与策略分开」。
POLICY_WITHHELD_KINDS = ("allow_always",)

KINDS = ("permission", "input")

# 出境白名单(构造式):底层怎么变,出去的形状不变。
REQUEST_KEYS = ("request_id", "source", "kind", "question", "options",
                "tool_call", "card", "board", "run_id", "resume")

_FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.S)
_ENTRY = re.compile(
    r"(OC_HITL_REQUEST|OC_HITL_RESOLVED)\s*```json\s*(\{.*?\})\s*```", re.S)

# ACP kind → Hermes Gateway 的 choice。**唯一的翻译点**,只在 relay 边界上用。
_GATEWAY_CHOICE = {"allow_once": "once", "reject_once": "deny", "reject_always": "deny"}


def to_gateway_choice(kind):
    """ACP option kind → Hermes Gateway `agent_run_approve` 的 choice。

    `allow_always` **返回 None = 拒绝翻译**:Gateway 侧刻意不接受 `always`,
    在这里悄悄降级成 `once` 会让人以为"我点了永久允许"而实际只放行一次 ——
    那是比报错更坏的失真。
    """
    return _GATEWAY_CHOICE.get(str(kind or ""))


def default_options():
    """没给 options 的 permission 请求用的默认闭集(已按策略滤掉 `allow_always`)。"""
    return [
        {"optionId": "allow_once", "name": "批准这一次", "kind": "allow_once"},
        {"optionId": "reject_once", "name": "这次拒绝", "kind": "reject_once"},
        {"optionId": "reject_always", "name": "拒绝并别再问", "kind": "reject_always"},
    ]


def _clean_options(kind, options):
    if kind != "permission":
        return []
    out, seen = [], set()
    for raw in options or []:
        if not isinstance(raw, dict):
            continue
        opt_kind = str(raw.get("kind") or "")
        opt_id = str(raw.get("optionId") or raw.get("option_id") or opt_kind)
        if opt_kind not in OPTION_KINDS or not opt_id or opt_id in seen:
            continue
        if opt_kind in POLICY_WITHHELD_KINDS:
            continue                       # 策略层拦,格式层不拦(见 docstring)
        seen.add(opt_id)
        out.append({"optionId": opt_id,
                    "name": str(raw.get("name") or opt_id)[:64],
                    "kind": opt_kind})
    return out[:8] or default_options()


def build_request(*, request_id, card, board, run_id=None, kind="input",
                  question="", options=None, tool_call=None,
                  source="hand", resume=None):
    """构造一条待人项。**唯一的构造入口** —— 谁都不许自己拼这个 dict。"""
    kind = kind if kind in KINDS else "input"
    return {
        "request_id": str(request_id or "")[:128],
        "source": str(source or "hand")[:32],
        "kind": kind,
        "question": str(question or "")[:2000],
        "options": _clean_options(kind, options),
        # ACP `ToolCall` 的摘要(title/kind/locations)。不解释,原样带 —— 座舱要拿它渲染
        # "它想干什么",而那正是人做判断的依据。
        "tool_call": tool_call if isinstance(tool_call, dict) else {},
        "card": str(card or ""),
        "board": str(board or ""),
        "run_id": run_id,
        # 不透明的续跑信息(ACP 的 gateway_run_id / request_id 之类)。
        # 本模块**不解释它**,原样存原样取 —— 加新执行体不用改格式。
        "resume": resume if isinstance(resume, dict) else {},
    }


def _payload(body):
    """从 comment 正文里抠出 JSON。抠不出来返回 None —— **不猜、不半截**。"""
    match = _FENCE.search(str(body or ""))
    if not match:
        return None
    try:
        got = json.loads(match.group(1))
    except (ValueError, TypeError):
        return None
    return got if isinstance(got, dict) else None


def _entries(body):
    """Yield every request/resolution block from one NOTES/comment body.

    NOTES is one append-only section, so one read commonly contains several
    fenced blocks.  The old parser stopped after the first fence and therefore
    could not observe a resolution appended later in the same section.
    """
    out = []
    for match in _ENTRY.finditer(str(body or "")):
        try:
            got = json.loads(match.group(2))
        except (TypeError, ValueError):
            continue
        if isinstance(got, dict):
            out.append((match.group(1), got))
    return out


def request_body(request):
    """请求的 NOTES 正文。格式只有这一处产出。"""
    picked = {k: request.get(k) for k in REQUEST_KEYS}
    return (MARKER_REQUEST + "\n```json\n"
            + json.dumps(picked, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n```\n人可在 `/next` 或 oc-cockpit 任一处回答 —— 两处等价。")


def resolved_body(resolution):
    return (MARKER_RESOLVED + "\n```json\n"
            + json.dumps(resolution, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n```")


def parse(comments):
    """一张卡的 NOTES/comment rows → `(pending, resolved_ids)`。

    **状态机只有这一处实现。** 兼容 comment rows 是迁移读能力，不是恢复自由
    comment 写面；新数据由调用方把整段 NOTES 作为一个 row 传入。

    规则一句话:**出现过 REQUEST 且没有同 `request_id` 的 RESOLVED,就是 pending。**

    同一个 `request_id` 重复投影(runner 重启后重发)只算一条,取**最早**那条的时间戳
    —— 人关心的是「这件事等了多久」,不是「系统重发了几次」。
    """
    requests, resolved = {}, set()
    order = 0
    for row in comments or []:
        body = str(row.get("body") or "")
        for marker, got in _entries(body):
            rid = str(got.get("request_id") or "")
            if not rid:
                continue                   # 形状不对 = 当它不存在,不半截渲染
            if marker == MARKER_RESOLVED:
                resolved.add(rid)
                continue
            if rid in requests:
                continue                   # 已有更早的一条,重发不覆盖
            item = {k: got.get(k) for k in REQUEST_KEYS}
            item["request_id"] = rid
            item["asked_at"] = row.get("created_at")
            item["comment_id"] = row.get("id")
            item["_order"] = order
            order += 1
            requests[rid] = item
    pending = [v for k, v in requests.items() if k not in resolved]
    pending.sort(key=lambda x: (str(x.get("asked_at") or ""), int(x.get("_order") or 0)))
    for item in pending:
        item.pop("_order", None)
    return pending, resolved


def pick_option(request, option_id):
    """按 `optionId` 取出请求里的那个 option。取不到返回 None —— **不猜**。

    刻意不兜底:一个被猜出来的 option 可能是「批准一个有 shell 的 agent 去装东西」,
    猜错的代价远大于让人重答一次。
    """
    for opt in request.get("options") or []:
        if str(opt.get("optionId")) == str(option_id):
            return opt
    return None


def validate_answer(request, option_id=None, text=None):
    """答复合法性。通过返回 `None`,否则返回一条**可读的**错误串。"""
    if request.get("kind") == "permission":
        if not option_id:
            return "permission 待人项要选一个 optionId:%s" % (
                "/".join(o.get("optionId", "") for o in request.get("options") or []))
        if pick_option(request, option_id) is None:
            return "optionId %r 不在这条请求给出的选项里:%s" % (
                option_id, [o.get("optionId") for o in request.get("options") or []])
        return None
    if not str(text or "").strip():
        return "input 待人项要给 text(你的答复/说明)。"
    return None


__all__ = ["MARKER_REQUEST", "MARKER_RESOLVED", "OPTION_KINDS", "KINDS", "REQUEST_KEYS",
           "POLICY_WITHHELD_KINDS", "default_options", "build_request", "request_body",
           "resolved_body", "parse", "pick_option", "validate_answer", "to_gateway_choice"]
