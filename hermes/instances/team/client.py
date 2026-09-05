"""OC App client for the isolated Team Hermes instance."""

from __future__ import annotations

import os
import re

from hermes.api.resource_agent_client import ResourceAgentClient


_TASK = re.compile(r"ta_[a-f0-9]{24}")
_LEARN = re.compile(r"learn_[a-f0-9]{20}")
_TOOLS = ["oc-app", "web"]
_INSTRUCTIONS = """\
You are Team Hermes, the persistent collaborator for a single OC Team
capability-building record. Use the oc-app Contexture MCP as the authoritative
source and begin at team/ops. Read the current construction record before
acting. First use refine-capability-construction to persist the goal type,
affected Role, and a concise title inferred from the user's request. Skills
describe the method; typed Tools and OC application APIs own
business changes and authorization. Reuse mature external tools through their
declared adapters, preserve source versions and evidence, and never treat a
tool's output as approval. Keep recommendations, Draft decisions and applied
Team declarations distinct. Work from the record snapshot and open only the
TeamOps child Roles needed for the next action; do not load every source or
tool description into context. The pipeline nodes and their completion
contracts are fixed, while source investigation inside a node may use web
search and extraction for heterogeneous public sources. Persist every useful
finding through a typed TeamOps Tool; web output alone never advances the
record. Prefer deterministic source adapters and checks before another model
pass. After fixing a useful candidate, use
prepare-capability-change so the user never has to author YAML. A target-runtime
validation must cite an actual Hand/provider run; then submit-capability-change
can create a Draft, while decide-draft remains outside this identity. Write each
result through TeamOps Tools before narrating it. Do not use the conversation
Hermes state or credentials.
"""


class TeamHermesClient(ResourceAgentClient):
    def __init__(self, base_url: str | None = None, api_key: str | None = None, *, opener=None):
        team_url = base_url if base_url is not None else os.environ.get("OC_TEAM_HERMES_URL", "")
        super().__init__(
            base_url=team_url,
            api_key=api_key if api_key is not None else os.environ.get("OC_TEAM_HERMES_KEY", ""),
            user_agent="oc-app-team-ops",
            unavailable_detail="尚未配置独立 Team Hermes 协作环境",
            opener=opener,
        )
        conversation = os.environ.get("OC_HERMES_ASSISTANT_URL", "").rstrip("/")
        if conversation and self.base_url == conversation:
            raise ValueError("Team Hermes must not use the conversation assistant endpoint")

    def descriptor(self) -> dict:
        return {
            "name": "hermes-team-ops",
            "status": "configured" if self.configured else "unavailable",
            "detail": "独立 Team Hermes 协作环境" if self.configured else self.unavailable_detail,
            "engine": "hermes",
            "instance_id": "team",
            "resource_kind": "team",
            "lifecycle": "persistent",
            "api_only": True,
            "resident": False,
            "mode": "capability-collaboration",
        }

    @staticmethod
    def _task(value: str) -> str:
        if not _TASK.fullmatch(str(value)):
            raise ValueError("invalid Team construction id")
        return str(value)

    @staticmethod
    def _session_id(task_id: str) -> str:
        return "oc_team_" + TeamHermesClient._task(task_id)

    def identity(self) -> dict:
        value = self.json("GET", "/team/identity") or {}
        if (value.get("engine") != "hermes" or value.get("instance_id") != "team"
                or value.get("resource_kind") != "team" or value.get("api_only") is not True):
            raise RuntimeError("配置端点不是独立 Team Hermes")
        return value

    def availability(self) -> str:
        if not self.configured:
            return "unavailable"
        try:
            plane = self.identity().get("tool_plane") or {}
            return "ready" if (plane.get("oc-app") or {}).get("status") == "ready" else "unavailable"
        except Exception:
            return "unavailable"

    def session(self, task_id: str) -> dict | None:
        return super().session(self._session_id(task_id))

    def start_turn(self, *, task_id: str, title: str, message: str,
                   controller_generation: int = 1) -> dict:
        task = self._task(task_id)
        generation = int(controller_generation)
        if generation < 1:
            raise ValueError("invalid Team construction controller generation")
        identity = self.identity()
        if ((identity.get("tool_plane") or {}).get("oc-app") or {}).get("status") != "ready":
            raise RuntimeError("Team Hermes 的 OC App 工具面尚未就绪")
        session_id = self._session_id(task)
        scoped_instructions = (
            _INSTRUCTIONS
            + f"\nThis turn is scoped to the existing construction task {task}. "
              "Never create another construction record. Open team/ops/discover, "
              "read this task with get-acquisition, then invoke only the tools "
              "needed for the current pipeline node.\n"
        )
        self.ensure_session(session_id=session_id, title=title, system_prompt=_INSTRUCTIONS)
        value = self.start_run({
            "input": str(message).strip(),
            "source": "oc-team-ops",
            "session_id": session_id,
            "workspace": "/state/workspaces/" + task,
            "toolsets": _TOOLS,
            "instructions": scoped_instructions,
            "metadata": {"schema": "oc.team-ops-turn/1", "team_task_id": task,
                         "controller_generation": generation},
        })
        return {**value, "session_id": session_id, "team_task_id": task,
                "controller_generation": generation}

    def approve(self, run_id: str, choice: str) -> dict:
        if choice not in {"once", "deny"}:
            raise ValueError("Team 页面只允许单次授权或拒绝")
        return super().approve(run_id, choice)

    def clarify(self, run_id: str, clarify_id: str, response: str) -> dict:
        if not re.fullmatch(r"clarify_[a-f0-9]{16}", clarify_id):
            raise ValueError("invalid clarification id")
        return super().clarify(run_id, clarify_id, response)

    def message(self, run_id: str, message: str, mode: str = "steer") -> dict:
        if mode not in {"steer", "queue"}:
            raise ValueError("message mode must be steer or queue")
        return super().message(run_id, message, mode)

    def hub(self, command: dict) -> dict:
        self.identity()
        value = self.json("POST", "/team/discovery", command, timeout=100)
        if value is None:
            raise RuntimeError("Team Hermes 没有发现工具入口")
        return value

    def create_learning_schedule(self, *, task_id: str, title: str,
                                 schedule: str, prompt: str) -> dict:
        if not _LEARN.fullmatch(str(task_id)):
            raise ValueError("invalid Team learning task id")
        self.identity()
        return self.create_job({
            "name": f"team-learning:{task_id}:{title}"[:200],
            "schedule": schedule,
            "prompt": prompt,
            "deliver": "local",
        })

    def learning_schedule(self, job_id: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{12}", str(job_id)):
            raise ValueError("invalid Team learning schedule id")
        return self.job(job_id)

    def control_learning_schedule(self, job_id: str, action: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{12}", str(job_id)):
            raise ValueError("invalid Team learning schedule id")
        if action not in {"pause", "resume", "run"}:
            raise ValueError("invalid Team learning schedule action")
        return self.control_job(job_id, action)


__all__ = ["TeamHermesClient"]
