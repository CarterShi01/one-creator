"""Client for the independent Team Hermes endpoint; no Resident fallback."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlsplit


_TASK = re.compile(r"ta_[a-f0-9]{24}")
_LEARN = re.compile(r"learn_[a-f0-9]{20}")
_RUN = re.compile(r"run_[a-f0-9]{32}")
_TOOLS = ["browser", "code_execution", "file", "oc-app", "terminal", "vision", "web"]
_INSTRUCTIONS = """\
You are Team Hermes, the persistent collaborator for a single OC Team
capability-building record. Use the oc-app Contexture MCP as the authoritative
source and begin at team/ops. Read the current construction record before
acting. Skills describe the method; typed Tools and OC application APIs own
business changes and authorization. Reuse mature external tools through their
declared adapters, preserve source versions and evidence, and never treat a
tool's output as approval. Keep recommendations, Draft decisions and applied
Team declarations distinct. Do not use Resident Hermes state or credentials.
"""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None


class TeamHermesClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, *, opener=None):
        self.base_url = (base_url if base_url is not None else os.environ.get("OC_TEAM_HERMES_URL", "")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("OC_TEAM_HERMES_KEY", "")
        if self.base_url:
            parts = urlsplit(self.base_url)
            if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                raise ValueError("Team Hermes URL must be credential-free absolute http(s)")
            resident = os.environ.get("OC_HERMES_ASSISTANT_URL", "").rstrip("/")
            if resident and self.base_url == resident:
                raise ValueError("Team Hermes must not use the Resident assistant endpoint")
        self.opener = opener or urllib.request.build_opener(_NoRedirect)

    def descriptor(self) -> dict:
        ready = bool(self.base_url and self.api_key)
        return {"name": "hermes-team-ops", "status": "configured" if ready else "unavailable",
                "detail": "独立 Team Hermes 协作环境" if ready else "尚未配置独立 Team Hermes 协作环境",
                "resident": False, "mode": "capability-collaboration"}

    def _json(self, method: str, path: str, payload=None, *, timeout=30, missing=False):
        if self.descriptor()["status"] == "unavailable":
            raise RuntimeError(self.descriptor()["detail"])
        request = urllib.request.Request(self.base_url + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key,
                     "User-Agent": "oc-app-team-ops"})
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
        except urllib.error.HTTPError as error:
            if missing and error.code == 404:
                return None
            raise RuntimeError(f"Team Hermes 返回 HTTP {error.code}") from error
        except (OSError, urllib.error.URLError) as error:
            raise RuntimeError("Team Hermes 暂时不可达") from error
        if len(raw) > 2_000_000:
            raise ValueError("Team Hermes response exceeds 2 MB")
        value = json.loads(raw or b"{}")
        if not isinstance(value, dict):
            raise ValueError("Team Hermes returned an invalid result")
        return value

    @staticmethod
    def _task(value: str) -> str:
        if not _TASK.fullmatch(str(value)):
            raise ValueError("invalid Team construction id")
        return str(value)

    @staticmethod
    def _run(value: str) -> str:
        if not _RUN.fullmatch(str(value)):
            raise ValueError("invalid Team Hermes run id")
        return str(value)

    def identity(self) -> dict:
        value = self._json("GET", "/team/identity")
        if value.get("provider") != "hermes-team-ops" or value.get("resident") is not False:
            raise RuntimeError("配置端点不是独立 Team Hermes")
        return value

    def session(self, task_id: str) -> dict | None:
        task = self._task(task_id)
        ident = "oc_team_" + task
        value = self._json("GET", "/api/sessions/" + ident, missing=True)
        if value is None:
            return None
        messages = self._json("GET", "/api/sessions/" + ident + "/messages")
        session = value.get("session") or {}
        return {**session, "messages": messages.get("data") or []}

    def start_turn(self, *, task_id: str, title: str, message: str) -> dict:
        task = self._task(task_id)
        self.identity()
        ident = "oc_team_" + task
        if self.session(task) is None:
            self._json("POST", "/api/sessions", {"id": ident,
                "title": (title.strip() or "Team capability")[:80],
                "system_prompt": _INSTRUCTIONS})
        value = self._json("POST", "/v1/runs", {
            "input": str(message).strip(), "source": "oc-team-ops", "session_id": ident,
            "workspace": "/state/workspaces/" + task, "toolsets": _TOOLS,
            "instructions": _INSTRUCTIONS,
            "metadata": {"schema": "oc.team-ops-turn/1", "team_task_id": task},
        })
        if not value.get("run_id"):
            raise RuntimeError("Team Hermes 未建立执行回执")
        return {**value, "session_id": ident, "team_task_id": task}

    def run(self, run_id: str) -> dict:
        return self._json("GET", "/v1/runs/" + self._run(run_id))

    def stop(self, run_id: str) -> dict:
        return self._json("POST", "/v1/runs/" + self._run(run_id) + "/stop", {})

    def approve(self, run_id: str, choice: str) -> dict:
        if choice not in {"once", "deny"}:
            raise ValueError("Team 页面只允许单次授权或拒绝")
        return self._json("POST", "/v1/runs/" + self._run(run_id) + "/approval", {"choice": choice})

    def clarify(self, run_id: str, clarify_id: str, response: str) -> dict:
        if not re.fullmatch(r"clarify_[a-f0-9]{16}", clarify_id):
            raise ValueError("invalid clarification id")
        return self._json("POST", f"/v1/runs/{self._run(run_id)}/clarifications/{clarify_id}/respond",
                          {"response": str(response).strip()})

    def message(self, run_id: str, message: str, mode: str = "steer") -> dict:
        if mode not in {"steer", "queue"}:
            raise ValueError("message mode must be steer or queue")
        return self._json("POST", "/v1/runs/" + self._run(run_id) + "/messages",
                          {"message": str(message).strip(), "mode": mode})

    def hub(self, command: dict) -> dict:
        self.identity()
        value = self._json("POST", "/team/discovery", command, timeout=100)
        if value is None:
            raise RuntimeError("Team Hermes 没有发现工具入口")
        return value

    def create_learning_schedule(self, *, task_id: str, title: str,
                                 schedule: str, prompt: str) -> dict:
        if not _LEARN.fullmatch(str(task_id)):
            raise ValueError("invalid Team learning task id")
        task = str(task_id)
        self.identity()
        value = self._json("POST", "/api/jobs", {"name": f"team-learning:{task}:{title}"[:200],
            "schedule": schedule, "prompt": prompt, "deliver": "local"})
        job = value.get("job")
        if not isinstance(job, dict) or not job.get("id"):
            raise RuntimeError("Team Hermes 未创建后台学习日程")
        return job

    def learning_schedule(self, job_id: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{12}", str(job_id)):
            raise ValueError("invalid Team learning schedule id")
        return self._json("GET", "/api/jobs/" + job_id)["job"]

    def control_learning_schedule(self, job_id: str, action: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{12}", str(job_id)):
            raise ValueError("invalid Team learning schedule id")
        if action not in {"pause", "resume", "run"}:
            raise ValueError("invalid Team learning schedule action")
        return self._json("POST", f"/api/jobs/{job_id}/{action}", {})["job"]


__all__ = ["TeamHermesClient"]
