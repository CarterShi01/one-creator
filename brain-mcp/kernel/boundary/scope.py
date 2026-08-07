"""brain-mcp · kernel/boundary/scope — **碰运行期资源前的那一道闸**(ADR 0091)。

## 一条规则,一处实现

0091 用**一条横切规则**换掉了 32 份面闭集。既然是一条,就必须只有一处实现 ——
否则又是"同一份真相被抄第二遍",而这一次抄错的代价是**串台**。

所有以 board 为作用域的意图工具(`recall_board` / `work_*` / `team_commit` /
`learn_deposit` / `team_discuss` …)在解析出 board 之后、真正动手之前,调 `check()`。

## 两件事,顺序不能换

    ① 认不出身份 → `anonymous`(公网面无凭据会走到这)。**不回落到进程级/创始人。**
    ② 板不可见   → `board-not-found`。

②**刻意与"这块板不存在"给同一个回答** —— 能区分"没有这块板"与"有但不给你看",
本身就是一条信息泄漏(同 `workitem_api` 的 workitem-not-found 纪律)。

## 为什么写路径也用「可见性」而不是直接判 owner

0091 §2 里写路径本该判 owner(排他)。但**今天项目板判不出 owner**
(`owner_of_board` 在成员数≠1 时刻意不猜,而实测 5 个声明项目里 0 个写了 `members`),
直接上 owner 会把现有流程整个锁死。

所以先统一到可见性 —— 它已经堵住了真正的洞(**知道板名/卡号就能往别人的板上落卡、
读别人的卡**);等项目声明里真写了 `members`,再把写路径收紧到 owner-only,
那时收紧不会误伤任何人。这个先后是**能力问题不是意愿问题**,写在这里免得下次有人
以为是漏了。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(os.path.dirname(os.path.dirname(_HERE)), "gate")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import viewer as VIEWER  # noqa: E402

_RESOLVERS = {}


def register(kind, fn):
    _RESOLVERS[kind] = fn


def _resolver(kind):
    fn = _RESOLVERS.get(kind)
    if fn is None:
        raise RuntimeError("scope resolver %r 未注入 —— 检查 app/wiring.py" % kind)
    return fn


def not_visible(board):
    """看不见与不存在的**同一个**回答。"""
    return {"error": "board-not-found", "board": board,
            "reason": "没有这块板,或它不归你(两种情况刻意给同一个回答)。"}


async def check(io, board, tool):
    """能碰这块板吗?能 → `None`;不能 → 一个可以直接 return 给调用方的错误 dict。"""
    who = VIEWER.resolve()
    if not who:
        return VIEWER.deny(tool)
    if not await io(_resolver("can_see"), board, who):
        return not_visible(board)
    return None


def check_sync(board, tool):
    """同步版(给不在 async 路径上的调用点)。语义与 `check` 完全一致。"""
    who = VIEWER.resolve()
    if not who:
        return VIEWER.deny(tool)
    if not _resolver("can_see")(board, who):
        return not_visible(board)
    return None
