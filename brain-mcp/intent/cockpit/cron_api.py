"""brain-mcp · intent/cockpit/cron_api — 定时任务的 MCP 绑定(座舱专属)。

薄绑定:参数校验 + 错误映射 + `io` 编组,业务逻辑全在 `cron_tools` / `cron_runner`。

★ 面归属见 `gate/persona.py::CRON_INTENTS` —— 只在 `COCKPIT_ONLY`,
**永不进 `PANEL_SURFACE`**(让 LLM 能建定时 prompt = 把注入面变成自复制的)。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import cron_tools
import cron_runner
from cron_errors import CronError


def _error(error):
    return {"ok": False, "error": {"code": error.code, "message": str(error)}}


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.CRON_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    async def invoke(fn, *args, **kwargs):
        """跑一个阻塞的 cron 操作并归一化错误。

        ⚠️ `cron_run_now` **不走这里的 `io`** —— 见该工具的注释。
        """
        try:
            return await io(fn, *args, **kwargs)
        except CronError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- 不把文件系统/上游内部细节漏出边界
            return {"ok": False, "error": {
                "code": "cron-runtime-unavailable",
                "message": "Cron runtime is unavailable: %s" % type(error).__name__,
            }}

    def guard(name):
        return None if PERSONA.is_orchestrator() else PERSONA.denied(name)

    # ── 读 ────────────────────────────────────────────────────────────────────
    #
    # 没有 `cron_list`:列表在快照里(`snapshot["cron"]`)。本面只补快照故意不出的东西。
    #
    # ⚠️ 也**不要**在本文件里写 `import cron` 想拿 `projection/adapters/cron.py` ——
    # `hermes_native` 会把 Hermes 的源码目录插到 `sys.path[0]`,那之后 `import cron`
    # 解析到的是 **Hermes 的 cron 包**,不是那个适配器。同名不同物,而且只在运行期才炸。

    @expose("cron_get")
    async def cron_get(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Read ONE job's detail on demand, including its prompt/script body.

        ★ This is the only exit for cron bodies: the snapshot stays metadata-only
        (ADR 0062), bodies are fetched on demand and used transiently. `workdir` is
        never emitted — a private host absolute path is topology, not state.
        """
        denied = guard("cron_get")
        if denied:
            return denied
        result = await invoke(cron_tools.detail, job_id)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_runs")
    async def cron_runs(job_id: str, offset: int = 0, limit: int = 50,
                        ctx: Optional[Context] = None) -> dict:
        """List one job's run history: filename, size, mtime and token/cost usage.

        Output bodies are not included — use cron_run_output for a single run.
        """
        denied = guard("cron_runs")
        if denied:
            return denied
        result = await invoke(cron_tools.runs, job_id, offset, limit)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("cron_run_output")
    async def cron_run_output(job_id: str, filename: str,
                              ctx: Optional[Context] = None) -> dict:
        """Read one run's full output body plus a preview snippet and usage."""
        denied = guard("cron_run_output")
        if denied:
            return denied
        result = await invoke(cron_tools.run_output, job_id, filename)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("cron_status")
    async def cron_status(job_id: Optional[str] = None,
                          ctx: Optional[Context] = None) -> dict:
        """Which jobs this brain-mcp process is currently running.

        `running_here` only reflects THIS process — runs started by the Hermes
        scheduler or the WebUI are invisible here. Never present "not running" as
        authoritative.
        """
        denied = guard("cron_status")
        if denied:
            return denied
        result = await invoke(cron_runner.status, job_id)
        return result if result.get("ok") is False else {"ok": True, **result}

    # ── 写 ────────────────────────────────────────────────────────────────────

    @expose("cron_create")
    async def cron_create(prompt: str, schedule: str, name: Optional[str] = None,
                          deliver: Optional[str] = None,
                          skills: Optional[List[str]] = None,
                          model: Optional[str] = None, provider: Optional[str] = None,
                          ctx: Optional[Context] = None) -> dict:
        """Create a scheduled job. `schedule` accepts `0 9 * * *`, `every 1h` or `@daily`.

        The prompt becomes an unattended agent instruction that fires on a timer —
        founder cockpit only, never exposed to the Panel Bot.
        """
        denied = guard("cron_create")
        if denied:
            return denied
        result = await invoke(cron_tools.create, prompt, schedule, name, deliver,
                              skills, model, provider)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_update")
    async def cron_update(job_id: str, updates: Dict[str, Any],
                          ctx: Optional[Context] = None) -> dict:
        """Patch a job. Omitted keys are left alone; empty model/provider clears the override.

        Only the closed set in cron_tools.UPDATABLE is accepted — scheduler-owned
        fields (id, last_run_at, repeat counters) are not patchable from the cockpit.
        """
        denied = guard("cron_update")
        if denied:
            return denied
        result = await invoke(cron_tools.update, job_id, updates)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_delete")
    async def cron_delete(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Delete a scheduled job. Past run outputs on disk are not removed."""
        denied = guard("cron_delete")
        if denied:
            return denied
        result = await invoke(cron_tools.delete, job_id)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("cron_pause")
    async def cron_pause(job_id: str, reason: Optional[str] = None,
                         ctx: Optional[Context] = None) -> dict:
        """Pause a job so it stops firing, without deleting it."""
        denied = guard("cron_pause")
        if denied:
            return denied
        result = await invoke(cron_tools.pause, job_id, reason)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_resume")
    async def cron_resume(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Resume a paused job and let the scheduler recompute its next run."""
        denied = guard("cron_resume")
        if denied:
            return denied
        result = await invoke(cron_tools.resume, job_id)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_run_now")
    async def cron_run_now(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Trigger one run immediately and return at once; poll cron_status for progress.

        The run saves its output and updates last-run metadata, but does NOT deliver
        to Lark/Telegram/etc — delivery lives in upstream private symbols we don't couple to.
        Scheduled runs still deliver normally.
        """
        denied = guard("cron_run_now")
        if denied:
            return denied
        # ★ **刻意不走 `io`**:`io` 是 `asyncio.to_thread` 的共享池,而一次 run 是
        # 分钟到小时级的模型调用 —— 占住一个池 worker 那么久会堵死整个 MCP server。
        # `run_now` 自己起 daemon thread 并立即返回,所以直接同步调用是安全的:
        # 它只做「查 job + 登记 + 起线程」三件毫秒级的事。
        try:
            return cron_runner.run_now(job_id)
        except CronError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001
            return {"ok": False, "error": {
                "code": "cron-runtime-unavailable",
                "message": "Cron runtime is unavailable: %s" % type(error).__name__,
            }}
