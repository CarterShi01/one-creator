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
# ★ 2026-08-11 修:原来是一个 `".."`,算出来是 `brain-mcp/domains/vendor/hermes-agent`
#   —— **那个路径不存在**,所以注释里写的探针 ③「默认探测 repo 的 vendor/hermes-agent」
#   从来没有生效过,一直是被路线 ②(`OC_HERMES_SRC`)掩盖着。
#   文件在 `domains/execution/` 下,要三级才回到仓根:execution → domains → brain-mcp → repo。
_VENDOR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "vendor", "hermes-agent"))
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
    读同一份)—— OC 与 webui 是两个**平级消费者**,不是主从。

    ⚠️ 本函数返回的模块**带写能力**(`create_job`/`update_job`/`remove_job`/…)。
    分工是刻意的,别弄混:
      · `app/adapters/cron_adapter.py` —— 只读投影,进快照,**永不调写函数**(selftest 守着);
      · `native/cron/cron_tools.py`   —— 座舱的读写面,经 `CRON_INTENTS` 闸门,founder 座舱专属。
    正文(prompt/script)**永不进快照**(`kernel/boundary/egress.py::cron_job` 只出 `has_prompt`/`has_script`),
    只在按需详情里出 —— 与 ADR 0083 的 `kanban_card` 同一条「正文唯一出口」纪律。

    裸 host 无 hermes → 抛 ImportError,由 `probe()` 兜成 `sources.cron.ok=false`。
    """
    global _CRON
    if _CRON is None:
        from cron import jobs as _m  # ← 唯一直 import cron.jobs 处
        _CRON = _m
    return _CRON


_CRON_SCHED = None


def cron_scheduler():
    """惰性 + 缓存返回 Hermes 的 `cron.scheduler`(全 OC 唯一一处直 import)。

    只为 `run_job`(座舱的「立即运行」)。**刻意不碰**它的私有符号
    (`_deliver_result` / `SILENT_MARKER` / `_KNOWN_DELIVERY_PLATFORMS`)—— ADR 0033 的整个论点
    就是"别耦合上游的私有面",那些下划线开头的东西上游改起来不会通知任何人。

    由此有一条**必须让用户知道**的行为差异:座舱手动触发的 run 会存输出、会回写 last_run,
    但**不投递**到飞书/Telegram 等渠道(投递逻辑在那些私有符号里)。定时触发的照旧投递。

    裸 host 无 hermes → 抛 ImportError,由调用方兜成 `cron-runtime-unavailable`。
    """
    global _CRON_SCHED
    if _CRON_SCHED is None:
        from cron import scheduler as _m  # ← 唯一直 import cron.scheduler 处
        _CRON_SCHED = _m
    return _CRON_SCHED
