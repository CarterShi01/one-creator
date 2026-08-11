"""brain-mcp · kanban tools —— 卡/run 那一面对外的**唯一门面**。

## 这个文件现在只做一件事:re-export

它曾经是 1198 行的 Hermes `kanban_db` 包装层。Hermes kanban 退役后(ADR 0112),
实现全部搬到了两个后端模块,本文件退成一层**纯转发**:

| 从哪来 | 管什么 | 落点 |
|---|---|---|
| `kanban_backlog_facade` | 卡语义 17 个 | Backlog markdown |
| `kanban_backlog_run` | run 语义 9 个 + 混合 9 个 | `oc.db`(`work_lease` 定序 + `run_event` 事件)+ 卡 |

**为什么不让调用方直接 import 那两个模块**:它们的分工是**实现细节**
(`board_activity` 从卡语义挪到 run 语义就是活例子)。16 个调用方按"卡的事找 facade、
run 的事找 run"去 import,那条线一动就要改 16 处。门面在这里,分工可以随时重划。

## ⚠️ 两次 import 的先后是有意义的,别对调

`board_activity` 两边都定义了,而正确的那份在 `kanban_backlog_run` —— facade 那份返回
`{last_activity_at: <float mtime>}`,与两个真实消费者读的 `last_move_at`(ISO 串)
键名与类型双双对不上,会让座舱那一列**静默变空**。后 import 的赢,所以 run 必须在 facade 之后。

## 退役时删掉的三个函数(别凭旧印象再加回来)

- **`claim`** —— 领卡早就走 `work_lease`(`pull_next` 拿租约)。它是 Hermes dispatcher
  时代的遗留:那时"在飞"存成卡上的 `status=running`,所以需要一个原子的 ready→running
  跃迁。新执行面里**在飞是租约的事**,卡状态不变(ADR 0110 §⑨),没有这个跃迁可做。
- **`open_connection`** —— 新后端没有"连接"(ADR 0110 §4-1):读是解析文件、写是起进程。
- **`instantiate_template_graph`** —— 模板图是 Hermes 独有概念,新落点上没有对应物。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# ⚠️ 顺序不可对调,理由见模块 docstring。
from kanban_backlog_facade import *    # noqa: F401,F403 —— 卡语义 17 个
from kanban_backlog_run import *       # noqa: F401,F403 —— run 9 个 + 混合 9 个

import kanban_backlog_run as _RUN      # noqa: E402 —— 下面两处要按名取,不能靠 `import *`

# `import *` **不会**带上 `_` 开头的名字,而 `_split` / `_status_of` / `_assignee`
# 是两个后端之间共享的归一化助手,门面上偶有直用(如 `kanban_backlog_run` 自己)。
# 这里不重新导出它们:要用私有助手就去 import 那两个模块,门面只承诺公开面。

BRIDGE_SKILL = _RUN.BRIDGE_SKILL


def register_external_executor(fn):
    """角色 → 外部手执行器的判据源。

    ⚠️ **它就是 `register_run_plane(external_executor=…)`,不是第二个注册点。**
    改造前这两条并存:`app/wiring.py` 既调本函数(写进 `kanban_tools._PORTS`)、
    又在 `register_run_plane` 里传 `external_executor=`(写进 `kanban_backlog_run._PLANE`)。
    两份状态、两个真相 —— 只更新其中一个就会让"谁是外部手"在门面与执行面上给出不同答案
    (后果是静默的:`awaiting_hand` 与 `active_runs` 的 `holder` 分类各判各的)。

    现在收成一处:本函数转发到 run 面那一份,`_PORTS` 那份删除。
    """
    _RUN.register_run_plane(external_executor=fn)
