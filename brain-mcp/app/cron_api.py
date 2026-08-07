"""brain-mcp · intent/cockpit/cron_api — 定时任务的 MCP 绑定(座舱专属)。

薄绑定:参数校验 + 错误映射 + `io` 编组,业务逻辑全在 `cron_tools` / `cron_runner`。

★ 面归属见 `kernel/boundary/persona.py::CRON_INTENTS` —— 只在 `COCKPIT_ONLY`,
**永不进 `PANEL_SURFACE`**(让 LLM 能建定时 prompt = 把注入面变成自复制的)。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import principal_ctx as PC
import ownership as OWN
import cron_tools
import cron_runner
from cron_errors import CronError


def _error(error):
    return {"ok": False, "error": {"code": error.code, "message": str(error)}}


# 与 `cron_tools.CronNotFound` 的错误形状**逐字一致** —— 别人的 job 与不存在的 job
# 必须长得一模一样,否则就是一个可枚举"这个 job 存在但不是我的"的 oracle。
_NOT_FOUND = {"ok": False, "error": {"code": "not-found", "message": "cron job not found"}}


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.CRON_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def caller():
        """本次调用者。无身份 → `None`(由 `owned` 判成"什么都不属于你")。"""
        return PC.current_or(None)

    def owned(job_id):
        """归属闸(实施计划 W2)。返回错误 dict 表示拒绝,None 表示放行。

        ★ 归属落在 **OC 自己的旁表**(`tenancy/ownership`),不给上游 `jobs.json` 加字段 ——
          那份数据的真相源是 hermes-agent,webui 是平级消费者,加字段会破 ADR 0033
          且上游一次升级就可能把它洗掉(归属静默丢失,表现为"我的定时任务全不见了")。

        ★ **未归属 = 谁都读不到**,不是"归创始人"。回填漏掉的那些应该刺眼地消失,
          而不是静默出现在某个人名下。
        """
        who = caller()
        if not who or not OWN.owned_by("cron", job_id, who):
            return _NOT_FOUND
        return None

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
    # ⚠️ 也**不要**在本文件里写 `import cron` 想拿 `app/adapters/cron_adapter.py` ——
    # `hermes_native` 会把 Hermes 的源码目录插到 `sys.path[0]`,那之后 `import cron`
    # 解析到的是 **Hermes 的 cron 包**,不是那个适配器。同名不同物,而且只在运行期才炸。

    @expose("cron_get")
    async def cron_get(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Read ONE job's detail on demand, including its prompt/script body.

        ★ This is the only exit for cron bodies: the snapshot stays metadata-only
        (ADR 0062), bodies are fetched on demand and used transiently. `workdir` is
        never emitted — a private host absolute path is topology, not state.
        """
        denied = guard("cron_get") or owned(job_id)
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
        denied = guard("cron_runs") or owned(job_id)
        if denied:
            return denied
        result = await invoke(cron_tools.runs, job_id, offset, limit)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("cron_run_output")
    async def cron_run_output(job_id: str, filename: str,
                              ctx: Optional[Context] = None) -> dict:
        """Read one run's full output body plus a preview snippet and usage."""
        denied = guard("cron_run_output") or owned(job_id)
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
        # `job_id` 可选:带了就按归属闸,不带就是"本进程在跑什么"的自查。
        # 后者只回本进程的运行态、不回任何 job 正文,故按 owner 过滤 id 列表即可。
        denied = guard("cron_status") or (owned(job_id) if job_id else None)
        if denied:
            return denied
        result = await invoke(cron_runner.status, job_id)
        if result.get("ok") is False:
            return result
        if not job_id:
            who = caller()
            running = result.get("running_here")
            if isinstance(running, list) and who:
                result = {**result, "running_here": [
                    r for r in running
                    if OWN.owned_by("cron", str((r or {}).get("job_id") or r), who)]}
        return {"ok": True, **result}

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
        who = caller()
        if not who:
            # 建一个**没有归属**的定时任务 = 建一个谁都读不到、却仍会定时跑的 agent 指令。
            # 那比拒绝危险得多,所以这里 fail-closed。
            return {"ok": False, "error": {
                "code": "no-principal",
                "message": "这次调用没有可解析的身份;定时任务必须有归属,拒绝创建"}}
        result = await invoke(cron_tools.create, prompt, schedule, name, deliver,
                              skills, model, provider)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        # 登记归属。★ 顺序是**先建后登记** —— 反过来的话建失败会留下一条指向不存在 job 的
        # 孤儿归属,而那个 id 将来可能被别人复用。
        job_id = str((result or {}).get("id") or "")
        if job_id:
            await io(OWN.claim, "cron", job_id, who)
        return {"ok": True, "job": result}

    @expose("cron_update")
    async def cron_update(job_id: str, updates: Dict[str, Any],
                          ctx: Optional[Context] = None) -> dict:
        """Patch a job. Omitted keys are left alone; empty model/provider clears the override.

        Only the closed set in cron_tools.UPDATABLE is accepted — scheduler-owned
        fields (id, last_run_at, repeat counters) are not patchable from the cockpit.
        """
        denied = guard("cron_update") or owned(job_id)
        if denied:
            return denied
        result = await invoke(cron_tools.update, job_id, updates)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_delete")
    async def cron_delete(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Delete a scheduled job. Past run outputs on disk are not removed."""
        denied = guard("cron_delete") or owned(job_id)
        if denied:
            return denied
        result = await invoke(cron_tools.delete, job_id)
        if result.get("ok") is False:
            return result
        await io(OWN.release, "cron", job_id)   # 清账;失败无害(只留一条孤儿记录)
        return {"ok": True, **result}

    @expose("cron_pause")
    async def cron_pause(job_id: str, reason: Optional[str] = None,
                         ctx: Optional[Context] = None) -> dict:
        """Pause a job so it stops firing, without deleting it."""
        denied = guard("cron_pause") or owned(job_id)
        if denied:
            return denied
        result = await invoke(cron_tools.pause, job_id, reason)
        return result if isinstance(result, dict) and result.get("ok") is False \
            else {"ok": True, "job": result}

    @expose("cron_resume")
    async def cron_resume(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Resume a paused job and let the scheduler recompute its next run."""
        denied = guard("cron_resume") or owned(job_id)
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
        denied = guard("cron_run_now") or owned(job_id)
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
