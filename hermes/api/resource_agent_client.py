"""Transport shared by isolated Hermes resource-agent instances.

The client owns only HTTP, native Session/Run control and schedule transport.
Resource identifiers, prompts, toolsets and identity expectations stay in the
instance binding.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlsplit


_RUN = re.compile(r"run_[a-f0-9]{32}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ResourceAgentClient:
    def __init__(self, *, base_url: str, api_key: str, user_agent: str,
                 unavailable_detail: str, opener=None) -> None:
        self.base_url = str(base_url).rstrip("/")
        self.api_key = str(api_key)
        self.user_agent = str(user_agent)
        self.unavailable_detail = str(unavailable_detail)
        if self.base_url:
            parts = urlsplit(self.base_url)
            if (parts.scheme not in {"http", "https"} or not parts.hostname
                    or parts.username or parts.password or parts.query or parts.fragment):
                raise ValueError("resource agent URL must be credential-free absolute http(s)")
        self.opener = opener or urllib.request.build_opener(_NoRedirect)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def json(self, method: str, path: str, payload=None, *, timeout=30,
             missing: bool = False, extra_headers: dict[str, str] | None = None) -> dict | None:
        if not self.configured:
            raise RuntimeError(self.unavailable_detail)
        request = urllib.request.Request(
            self.base_url + path,
            method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
                "User-Agent": self.user_agent,
                **(extra_headers or {}),
            },
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
        except urllib.error.HTTPError as error:
            if missing and error.code == 404:
                return None
            raise RuntimeError(f"resource agent returned HTTP {error.code}") from error
        except (OSError, urllib.error.URLError) as error:
            raise RuntimeError("resource agent is temporarily unreachable") from error
        if len(raw) > 2_000_000:
            raise ValueError("resource agent response exceeds 2 MB")
        value = json.loads(raw or b"{}")
        if not isinstance(value, dict):
            raise ValueError("resource agent returned an invalid result")
        return value

    def session(self, session_id: str) -> dict | None:
        encoded = urllib.parse.quote(session_id, safe="")
        value = self.json("GET", "/api/sessions/" + encoded, missing=True)
        if value is None:
            return None
        messages = self.json("GET", "/api/sessions/" + encoded + "/messages") or {}
        session = value.get("session") or {}
        return {**session, "messages": messages.get("data") or []}

    def ensure_session(self, *, session_id: str, title: str,
                       system_prompt: str) -> None:
        if ResourceAgentClient.session(self, session_id) is None:
            self.json("POST", "/api/sessions", {
                "id": session_id,
                "title": (title.strip() or "Resource operation")[:80],
                "system_prompt": system_prompt,
            })

    def start_run(self, payload: dict, *, idempotency_key: str = "") -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        value = self.json("POST", "/v1/runs", payload, extra_headers=headers)
        if not value or not value.get("run_id"):
            raise RuntimeError("resource agent did not create a run receipt")
        return value

    @staticmethod
    def run_id(value: str) -> str:
        if not _RUN.fullmatch(str(value)):
            raise ValueError("invalid resource agent run id")
        return str(value)

    def run(self, run_id: str) -> dict:
        return self.json("GET", "/v1/runs/" + self.run_id(run_id)) or {}

    def stop(self, run_id: str) -> dict:
        return self.json("POST", "/v1/runs/" + self.run_id(run_id) + "/stop", {}) or {}

    def approve(self, run_id: str, choice: str) -> dict:
        return self.json("POST", "/v1/runs/" + self.run_id(run_id) + "/approval",
                         {"choice": choice}) or {}

    def clarify(self, run_id: str, clarify_id: str, response: str) -> dict:
        return self.message(run_id, response, "steer")

    def message(self, run_id: str, message: str, mode: str) -> dict:
        return self.json("POST", "/v1/runs/" + self.run_id(run_id) + "/steer",
                         {"message": str(message).strip()}) or {}

    def create_job(self, payload: dict) -> dict:
        value = self.json("POST", "/api/jobs", payload) or {}
        job = value.get("job")
        if not isinstance(job, dict) or not job.get("id"):
            raise RuntimeError("resource agent did not create a schedule")
        return job

    def job(self, job_id: str) -> dict:
        return (self.json("GET", "/api/jobs/" + urllib.parse.quote(job_id, safe="")) or {})["job"]

    def control_job(self, job_id: str, action: str) -> dict:
        return (self.json("POST", f"/api/jobs/{urllib.parse.quote(job_id, safe='')}/"
                          f"{urllib.parse.quote(action, safe='')}", {}) or {})["job"]


__all__ = ["ResourceAgentClient"]
