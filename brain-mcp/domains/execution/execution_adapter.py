"""Execution domain adapter helpers over Hermes kanban_db.

⚠️ **本模块本该随 ADR 0112 一起删,被 `plan_tools` 挡住了。**

Hermes kanban 已于 2026-08-11 彻底退役:`kanban_tools` 退成 Backlog + `oc.db` 的纯门面,
`OC_CARD_BACKEND` 开关拆掉,卡的所有读写都不再经过这里。

**唯一还在用它的是 `plan_tools._kb()`** —— WorkItem 拆卡那条路至今直调
`kb.decompose_triage_task` / `create_task` / `link_tasks` / `recompute_ready`,
写的是 Hermes 的 `kanban.db`。而 root 卡是 `workitem_service.bind_root` 建在 **Backlog** 的
⇒ `plan_for_root` 拿那个 id 来这边 `get_task` 查不到 ⇒ **拆卡这条路端到端断着**。

新落点已经现成:`backlog_backend.create_graph()`(它的 docstring 第一句就在对照
`plan_tools.py:289`)。迁完之后本模块与 `hermes_native.kb()` 一起删。
详情与迁移注意事项见 docs/TODO.md「plan_tools 仍在 Hermes kanban 上」。
"""

import contextlib

import hermes_native


class _LazyKB:
    """`hermes_cli.kanban_db` 的**惰性**代理 —— 第一次取属性时才真的 import。

    ## 为什么必须惰性(2026-08-11,ADR 0110 收尾)

    这里原本是 `kb = hermes_native.kb()`,**模块级立即求值**。`hermes_native.kb()` 自己
    是惰性+缓存的,但在 import 期调它就把惰性抵消了:于是 `import kanban_tools` 在
    **没有 vendor 的机器上直接炸**,而这正是 `kanban_backlog_facade` 的 docstring 早就
    记下的那句「kanban_tools 在裸 host 上根本 import 不了」。

    换后端之后这条变成**自相矛盾**:卡的真相源已经是 Backlog + `oc.db`,那些 `kb.*` 的
    Hermes 实现一个都不会被调用 —— 却仍然因为一句 import 期求值而要求装着 Hermes。

    改成代理之后:不碰 Hermes 的路径上永不触发 import;`plan_tools` 那条路第一次
    `kb.<attr>` 时才触发,行为与从前逐字相同(`hermes_native.kb()` 内部仍缓存)。
    ADR 0112 之后这条惰性**更要紧了**:整个仓里只剩 `plan_tools` 一个消费者,
    而绝大多数进程根本不会走到它。
    """

    def __getattr__(self, name):
        return getattr(hermes_native.kb(), name)


kb = _LazyKB()


def open_connection(board=None, db_path=None, kb_module=None):
    module = kb_module or kb
    path = module.Path(db_path) if db_path else None
    return module.connect_closing(path, board=board)


@contextlib.contextmanager
def open_or_reuse(board, db_path, conn, kb_module=None):
    if conn is not None:
        yield conn
    else:
        with open_connection(board, db_path, kb_module=kb_module) as owned:
            yield owned


def label(board=None, db_path=None, kb_module=None):
    if board:
        return board
    if db_path:
        return "(db_path)"
    module = kb_module or kb
    return module.get_current_board()
