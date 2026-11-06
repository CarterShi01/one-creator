"""Schedule orchestration over an explicitly injected external scheduler port."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from ..domain import CronError, ScheduleActor, require_owner, require_schedule
from .ports import ScheduleOwnership, ScheduleProvider


@dataclass(slots=True)
class ScheduleApplication:
    provider: ScheduleProvider
    ownership: ScheduleOwnership
    actor: Callable[[], ScheduleActor]
    capability: Callable[[str], dict] | None = None

    def _principal(self) -> str:
        return require_schedule(self.actor())

    def _owned(self, job_id: str) -> str:
        return require_owner(self.actor(), self.ownership.owner_of(job_id))

    @staticmethod
    async def _invoke(function, *args):
        try:
            return await asyncio.to_thread(function, *args)
        except CronError as error:
            return {"ok": False, "error": {"code": error.code, "message": str(error)}}
        except KeyError:
            return {"ok": False, "error": {"code": "not-found", "message": "schedule job not found"}}
        except Exception as error:  # provider details do not cross the boundary
            code = getattr(error, "code", "schedule-provider-unavailable")
            return {"ok": False, "error": {
                "code": code,
                "message": f"Schedule provider unavailable: {type(error).__name__}",
            }}

    async def list_schedules(self) -> dict:
        principal = self._principal()
        result = await self._invoke(self.provider.list_jobs)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        runtime = await self._invoke(self.provider.status, None)
        if isinstance(runtime, dict) and runtime.get("ok") is False:
            runtime = {"provider": "external-agent", "state": "degraded"}
        else:
            runtime = {**runtime, "state": "ready"}
        jobs = [
            job for job in list(result) if isinstance(job, dict)
            and self.ownership.owner_of(str(job.get("id") or "")) == principal
        ]
        return {"ok": True, "jobs": jobs, "scheduler": runtime}

    async def get_schedule(self, job_id: str) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.detail, job_id)
        return result if result.get("ok") is False else {"ok": True, "job": result}

    async def schedule_runs(self, job_id: str, offset: int = 0, limit: int = 50) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.runs, job_id, offset, limit)
        return result if result.get("ok") is False else {"ok": True, **result}

    async def schedule_run_output(self, job_id: str, filename: str) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.run_output, job_id, filename)
        return result if result.get("ok") is False else {"ok": True, **result}

    async def create_schedule(self, *, prompt: str, schedule: str, name: str | None = None,
                              deliver: str | None = None, skills: list[str] | None = None,
                              model: str | None = None, provider: str | None = None) -> dict:
        principal = self._principal()
        if self.capability is not None:
            decision = self.capability("work.scheduling")
            if decision.get("allowed") is not True:
                return {
                    "ok": False,
                    "error": {
                        "code": "plan-capability-required",
                        "message": "Personal Pro is required to create a schedule.",
                        "capability": "work.scheduling",
                        "plan_id": decision.get("plan_id", "free"),
                        "state": decision.get("state", "needs_attention"),
                    },
                }
        result = await self._invoke(self.provider.create, prompt, schedule, name, deliver,
                                    skills, model, provider)
        if result.get("ok") is False:
            return result
        job_id = str(result.get("id") or "")
        if not job_id:
            return {"ok": False, "error": {"code": "schedule-provider-invalid",
                    "message": "provider returned no job id"}}
        await asyncio.to_thread(self.ownership.claim, job_id, principal)
        return {"ok": True, "job": result}

    async def update_schedule(self, job_id: str, updates: dict) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.update, job_id, updates)
        return result if result.get("ok") is False else {"ok": True, "job": result}

    async def delete_schedule(self, job_id: str) -> dict:
        principal = self._owned(job_id)
        result = await self._invoke(self.provider.delete, job_id)
        if result.get("ok") is False:
            return result
        await asyncio.to_thread(self.ownership.release, job_id, expected_owner=principal)
        return {"ok": True, **result}

    async def pause_schedule(self, job_id: str, reason: str | None = None) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.pause, job_id, reason)
        return result if result.get("ok") is False else {"ok": True, "job": result}

    async def resume_schedule(self, job_id: str) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.resume, job_id)
        return result if result.get("ok") is False else {"ok": True, "job": result}

    async def run_schedule_now(self, job_id: str) -> dict:
        self._owned(job_id)
        result = await self._invoke(self.provider.run_now, job_id)
        return result if result.get("ok") is False else {"ok": True, **result}

    async def schedule_status(self, job_id: str | None = None) -> dict:
        if job_id:
            self._owned(job_id)
        result = await self._invoke(self.provider.status, job_id)
        return result if result.get("ok") is False else {"ok": True, **result}


__all__ = ["ScheduleApplication"]
