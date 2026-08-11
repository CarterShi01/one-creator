"""Execution domain adapter helpers over Hermes kanban_db."""

import contextlib

import hermes_native


class _LazyKB:
    """`hermes_cli.kanban_db` 的**惰性**代理 —— 第一次取属性时才真的 import。

    ## 为什么必须惰性(2026-08-11,ADR 0110 收尾)

    这里原本是 `kb = hermes_native.kb()`,**模块级立即求值**。`hermes_native.kb()` 自己
    是惰性+缓存的,但在 import 期调它就把惰性抵消了:于是 `import kanban_tools` 在
    **没有 vendor 的机器上直接炸**,而这正是 `kanban_backlog_facade` 的 docstring 早就
    记下的那句「kanban_tools 在裸 host 上根本 import 不了」。

    换后端之后这条变成**自相矛盾**:卡的真相源已经是 Backlog + `oc.db`,而
    `OC_CARD_BACKEND=backlog` 时那些 `kb.*` 的 Hermes 实现**一个都不会被调用**
    (文件末尾的 `import *` 把它们整体覆盖掉了)—— 却仍然因为一句 import 期求值
    而要求装着 Hermes。**「Hermes 退回平级手」在这一行上是假的。**

    改成代理之后:走 Backlog 时永不触发 import;走 Hermes 时第一次 `kb.<attr>` 触发,
    行为与从前逐字相同(`hermes_native.kb()` 内部仍缓存)。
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
