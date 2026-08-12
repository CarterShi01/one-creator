"""brain-mcp - intent/cockpit/cron_api: the MCP binding for scheduled jobs (cockpit-only).

A thin binding: argument validation, error mapping, and `io` marshaling. All business logic lives in
`cron_tools` / `cron_runner`.

Surface ownership is declared in `kernel/boundary/persona.py::CRON_INTENTS` -- these intents live only
in `COCKPIT_ONLY` and must never move to `PANEL_SURFACE` (letting an LLM create scheduled prompts would
turn the injection surface into something that replicates itself).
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


# Matches `cron_tools.CronNotFound`'s error shape exactly, word for word -- someone else's job and
# a job that doesn't exist
# must look identical, or it becomes an oracle that lets someone enumerate "this job exists but isn't mine."
_NOT_FOUND = {"ok": False, "error": {"code": "not-found", "message": "cron job not found"}}


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.CRON_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def caller():
        """The current caller for this call. No identity maps to `None` (which `owned` treats as "nothing belongs to you")."""
        return PC.current_or(None)

    def owned(job_id):
        """Ownership gate. Returns an error dict to reject the call, or None to allow it.

        Ownership is kept in OC's own side table (`tenancy/ownership`) rather than as a field added to
        the upstream `jobs.json`: that data's source of truth is hermes-agent, the webui is a
        peer-level consumer of it, and adding a field there would break that layering -- an upstream
        upgrade could also silently wipe it out, which would show up as "all my scheduled jobs just
        disappeared."

        Unowned means nobody can read it, not "belongs to the founder." A job missed during backfill
        should disappear conspicuously, not silently show up under someone's name.
        """
        who = caller()
        if not who or not OWN.owned_by("cron", job_id, who):
            return _NOT_FOUND
        return None

    async def invoke(fn, *args, **kwargs):
        """Runs a blocking cron operation and normalizes the error.

        `cron_run_now` deliberately does not go through this `io` helper -- see that tool's own
        comment.
        """
        try:
            return await io(fn, *args, **kwargs)
        except CronError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- never leaks filesystem or upstream internal detail across the boundary
            return {"ok": False, "error": {
                "code": "cron-runtime-unavailable",
                "message": "Cron runtime is unavailable: %s" % type(error).__name__,
            }}

    def guard(name):
        return None if PERSONA.is_orchestrator() else PERSONA.denied(name)

    # -- Reads ----------------------------------------------------------------------
    #
    # There's no `cron_list` here: the list lives in the snapshot (`snapshot["cron"]`). This surface
    # only fills in what the snapshot deliberately leaves out.
    #
    # Also, never write `import cron` in this file expecting to get `app/adapters/cron_adapter.py` --
    # `hermes_native` inserts Hermes's own source directory at `sys.path[0]`, and after that
    # `import cron` resolves to Hermes's own cron package, not this adapter. Same name, different
    # module, and it only breaks at runtime.

    @expose("cron_get")
    async def cron_get(job_id: str, ctx: Optional[Context] = None) -> dict:
        """Read ONE job's detail on demand, including its prompt/script body.

        This is the only exit for cron bodies: the snapshot stays metadata-only, and bodies are
        fetched on demand and used transiently. `workdir` is never emitted -- a private host absolute
        path is topology, not state.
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
        # `job_id` is optional: if given, it goes through the ownership gate; if omitted, this is a
        # self-check of "what is this process currently running." The latter only returns this
        # process's run state, never any job body, so filtering the id list by owner is sufficient.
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

    # -- Writes ---------------------------------------------------------------------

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
            # Creating a scheduled job with no ownership would mean creating an agent instruction that nobody
            # can read but that still runs on schedule -- that's far more dangerous than simply
            # refusing the call, so this fails closed.
            return {"ok": False, "error": {
                "code": "no-principal",
                "message": "这次调用没有可解析的身份;定时任务必须有归属,拒绝创建"}}
        result = await invoke(cron_tools.create, prompt, schedule, name, deliver,
                              skills, model, provider)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        # Record ownership. The order matters: create first, then record -- doing it the other way around
        # would leave an orphaned ownership record pointing at a job that failed to create, and that
        # id could later be reused by someone else.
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
        await io(OWN.release, "cron", job_id)   # clean up; harmless on failure (just leaves an orphaned record)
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
        # This deliberately does not go through `io`: `io` is the shared `asyncio.to_thread` pool, and a
        # single run is a minutes-to-hours-scale model call -- occupying a pool worker for that long
        # would stall the entire MCP server. `run_now` starts its own daemon thread and returns
        # immediately, so calling it synchronously here is safe: it only does three millisecond-scale
        # things -- look up the job, record it, and start the thread.
        try:
            return cron_runner.run_now(job_id)
        except CronError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001
            return {"ok": False, "error": {
                "code": "cron-runtime-unavailable",
                "message": "Cron runtime is unavailable: %s" % type(error).__name__,
            }}
