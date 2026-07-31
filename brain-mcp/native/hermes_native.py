"""hermes_native — ADR 0033 反腐层(anti-corruption layer)。

**brain-mcp 对 Hermes 进程内 `kanban_db` 事务面的【唯一】import 站点。** 其余模块一律
`import hermes_native` → `hermes_native.kb()` 取 kanban_db,**不再直 `from hermes_cli import kanban_db`**。

为什么(ADR 0033):OC 深耦合自有 fork 脑的 `kanban_db`(事务/run-id 语义必须进程内,CLI/HTTP 给不了),
且 Hermes 无 semver/稳定性契约。把 import 站点从散落 5 文件收进这一个 → **上游一改只修这一处**
(blast radius 而非符号数);契约由 `selftest_hermes_contract` 守(函数存在+签名+事务冒烟,bump pin 漂移即硬红)。

`kb()` 是**惰性 + 缓存**的:hermes_cli 只在 agent 容器/装了 vendor 时可 import;裸 host 调用方原本就
延迟到用时才 import(bridge/housekeeping/plan_tools 的 `_kb()`),本层保持同语义。
"""
import os
import sys

# hermes_cli 上 path:① 容器内本就可 import;② 本地/selftest 用 OC_HERMES_SRC 指 vendor/hermes-agent;
# ③ 默认探测 repo 的 vendor/hermes-agent(routing/workflow 同款)。三者并存,先到先得。
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)
_VENDOR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vendor", "hermes-agent"))
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

_KB = None


def kb():
    """惰性 + 缓存返回 `hermes_cli.kanban_db`(全 OC 唯一一处直 import)。
    裸 host 无 hermes → 抛 ImportError(同旧 `_kb()` 行为,调用方各自决定兜底)。"""
    global _KB
    if _KB is None:
        from hermes_cli import kanban_db as _m  # ← 唯一直 import kanban_db 处
        _KB = _m
    return _KB


_CRON = None


def cron_jobs():
    """惰性 + 缓存返回 Hermes 的 `cron.jobs`(全 OC 唯一一处直 import)。

    与 `kb()` 同一条纪律(ADR 0033):Hermes 侧的 import 站点全收进本模块,上游一改只修这一处。
    cron 的 authority 与看板一样在 **hermes-agent**(webui 也是 `from cron.jobs import list_jobs`
    读同一份),OC 只读投影,**永不写** —— 写 cron = 改「无人在环的定时指令」,
    按 ADR 0082 §4 那是私域不可控面,不开放。

    裸 host 无 hermes → 抛 ImportError,由 `probe()` 兜成 `sources.cron.ok=false`。
    """
    global _CRON
    if _CRON is None:
        from cron import jobs as _m  # ← 唯一直 import cron.jobs 处
        _CRON = _m
    return _CRON
