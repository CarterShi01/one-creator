"""Application service for Team's internal operations plane."""

from __future__ import annotations

from dataclasses import dataclass

from .acquisition import TeamAcquisition


@dataclass(slots=True)
class TeamOpsApplication:
    acquisition: TeamAcquisition | None = None
    executions: object | None = None

    def _acquisition(self) -> TeamAcquisition:
        if self.acquisition is None:
            raise RuntimeError("Team discovery is not configured")
        return self.acquisition

    def acquisition_sources(self) -> dict:
        result = self._acquisition().acquisition_sources()
        return {**result, "executors": (
            self.executions.descriptors() if self.executions is not None else [])}

    def list_acquisitions(self) -> dict:
        return self._acquisition().list_acquisitions()

    def get_acquisition(self, task_id: str) -> dict:
        return self._acquisition().get_acquisition(task_id)

    def create_acquisition(self, *, brief: str, target_role: str = "",
                           goal: str = "introduce", title: str = "",
                           request_key: str = "") -> dict:
        return self._acquisition().create_acquisition(
            brief=brief, target_role=target_role, goal=goal, title=title,
            request_key=request_key)

    def refine_capability_construction(self, **command: object) -> dict:
        return self._acquisition().refine_goal(**command)

    async def control_acquisition(self, **command: object) -> dict:
        return self._acquisition().control(**command)

    async def search_capabilities(self, *, task_id: str, query: str, sources: list[str], kind: str = "any") -> dict:
        return await self._acquisition().search_capabilities(task_id=task_id, query=query, sources=sources, kind=kind)

    def import_capability(self, *, task_id: str, url: str, kind: str = "skill") -> dict:
        return self._acquisition().import_capability(task_id=task_id, url=url, kind=kind)

    async def stage_capability(self, *, task_id: str, candidate_id: str,
                               component_id: str = "") -> dict:
        return await self._acquisition().stage_capability(
            task_id=task_id, candidate_id=candidate_id, component_id=component_id)

    async def check_capability(self, *, task_id: str, candidate_id: str) -> dict:
        return await self._acquisition().check_capability(
            task_id=task_id, candidate_id=candidate_id)

    def prepare_capability_change(self, **command: object) -> dict:
        return self._acquisition().prepare_change(**command)

    def record_target_validation(self, **command: object) -> dict:
        return self._acquisition().record_target_validation(**command)

    def submit_capability_change(self, **command: object) -> dict:
        return self._acquisition().submit_change(**command)

    def close_capability_construction(self, **command: object) -> dict:
        return self._acquisition().close_without_change(**command)

    def promote_capability(self, *, task_id: str, candidate_id: str,
                           name: str, body: str, evidence: str) -> dict:
        return self._acquisition().promote_capability(
            task_id=task_id, candidate_id=candidate_id, name=name,
            body=body, evidence=evidence)


__all__ = ["TeamOpsApplication"]
