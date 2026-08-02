"""brain-mcp · native/cron/cron_errors — cron 域的类型化错误。

与 `native/workitem/workitem_errors.py` 同一形状:每个错误带一个稳定的 `.code`,
由 `intent/cockpit/cron_api.py` 映射成 `{"ok": false, "error": {"code", "message"}}`。

★ 为什么要 code 而不是只有 message:message 是给人读的、随时会改;code 是给前端分支用的。
把前端的 `if` 挂在中文文案上,改一个字就是一次静默回归。
"""


class CronError(Exception):
    """cron 域错误基类。`code` 是契约的一部分,改它等于改契约。"""

    code = "cron-error"


class CronNotFound(CronError):
    code = "cron-not-found"


class CronInvalid(CronError):
    """入参不合法(job_id / filename / schedule 形状不对)。"""

    code = "cron-invalid"


class CronAlreadyRunning(CronError):
    """本进程已经在跑这个 job。

    ⚠️ 只代表**本进程**:Hermes scheduler 或 webui 起的 run 本模块看不见。
    """

    code = "cron-already-running"
