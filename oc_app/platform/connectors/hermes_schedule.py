"""Private HTTP connector for the resident Hermes Schedule Provider.

OC App deliberately does not carry the Hermes runtime.  Physical cron state and
execution stay in the Provider process; this connector is the narrow transport
seam used by Schedule and AgentRun adapters.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request


class HermesScheduleError(RuntimeError):
    code = "schedule-provider-unavailable"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


def base_url() -> str:
    raw = os.environ.get("OC_HERMES_SCHEDULE_URL", "").strip()
    if not raw:
        raise HermesScheduleError(
            "Hermes Schedule Provider is not configured",
            code="schedule-provider-not-configured",
        )
    url = raw.rstrip("/")
    if urllib.parse.urlsplit(url).scheme.lower() not in {"http", "https"}:
        raise HermesScheduleError(
            "Hermes Schedule Provider URL must be http(s)",
            code="schedule-provider-not-configured",
        )
    return url


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "oc-app-hermes-schedule",
    }
    key = str(
        os.environ.get("OC_HERMES_SCHEDULE_KEY")
        or os.environ.get("API_SERVER_KEY")
        or ""
    ).strip()
    if key:
        headers["Authorization"] = "Bearer " + key
    return headers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _decode(raw: str) -> dict:
    try:
        body = json.loads(raw or "{}")
    except json.JSONDecodeError as error:
        raise HermesScheduleError("Schedule Provider returned invalid JSON") from error
    if not isinstance(body, dict):
        raise HermesScheduleError("Schedule Provider returned a non-object response")
    return body


def _request(method: str, path: str, payload=None, *, timeout: int = 30):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        base_url() + path,
        data=data,
        headers=_headers(),
        method=method,
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            body = _decode(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as error:
        body = _decode(error.read().decode("utf-8", errors="replace"))
        detail = body.get("error") if isinstance(body.get("error"), dict) else {}
        raise HermesScheduleError(
            str(detail.get("message") or f"Schedule Provider returned HTTP {error.code}"),
            code=str(detail.get("code") or "schedule-provider-unavailable"),
        ) from error
    except urllib.error.URLError as error:
        raise HermesScheduleError(
            f"Schedule Provider is unreachable: {type(error.reason).__name__}"
        ) from error
    if body.get("ok") is not True:
        detail = body.get("error") if isinstance(body.get("error"), dict) else {}
        raise HermesScheduleError(
            str(detail.get("message") or "Schedule Provider rejected the request"),
            code=str(detail.get("code") or "schedule-provider-unavailable"),
        )
    return body.get("result")


def _job_path(job_id: str) -> str:
    return "/v1/schedules/" + urllib.parse.quote(str(job_id), safe="")


def list_jobs() -> list[dict]:
    result = _request("GET", "/v1/schedules")
    return result if isinstance(result, list) else []


def detail(job_id: str) -> dict:
    return _request("GET", _job_path(job_id))


def runs(job_id: str, offset: int, limit: int) -> dict:
    query = urllib.parse.urlencode({"offset": offset, "limit": limit})
    return _request("GET", _job_path(job_id) + "/runs?" + query)


def run_output(job_id: str, filename: str) -> dict:
    name = urllib.parse.quote(str(filename), safe="")
    return _request("GET", _job_path(job_id) + "/outputs/" + name)


def create(prompt: str, schedule: str, name=None, deliver=None, skills=None,
           model=None, provider=None) -> dict:
    return _request("POST", "/v1/schedules", {
        "prompt": prompt,
        "schedule": schedule,
        "name": name,
        "deliver": deliver,
        "skills": list(skills or []),
        "model": model,
        "provider": provider,
    })


def update(job_id: str, updates: dict) -> dict:
    return _request("PATCH", _job_path(job_id), {"updates": dict(updates or {})})


def delete(job_id: str) -> dict:
    return _request("DELETE", _job_path(job_id))


def pause(job_id: str, reason=None) -> dict:
    return _request("POST", _job_path(job_id) + "/pause", {"reason": reason})


def resume(job_id: str) -> dict:
    return _request("POST", _job_path(job_id) + "/resume", {})


def run_now(job_id: str) -> dict:
    return _request("POST", _job_path(job_id) + "/run", {})


def status(job_id: str | None = None) -> dict:
    query = "" if job_id is None else "?" + urllib.parse.urlencode({"job_id": job_id})
    return _request("GET", "/v1/schedules/status" + query)


__all__ = [
    "HermesScheduleError", "base_url", "create", "delete", "detail", "list_jobs",
    "pause", "resume", "run_now", "run_output", "runs", "status", "update",
]
