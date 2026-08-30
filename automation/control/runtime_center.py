"""Bounded federated Runtime Center read model; no copied runtime truth."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from hands.control.domain import RuntimeProviderError, RuntimeSessionQuery
from hands.task_sessions.repository import TaskSessionRepository

from ..repository import AutomationAttemptRepository
from .application import AutomationControlApplication


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class PrefectRuntimeProbe:
    """Small sanitized read adapter for the internal Prefect API."""

    def __init__(self, base_url: str | None = None, *, timeout: float = 3.0,
                 clock: Callable[[], str] = _now) -> None:
        raw = str(base_url or os.environ.get("PREFECT_API_URL", "http://oc-prefect:4200/api"))
        parts = urlsplit(raw)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ValueError("PREFECT_API_URL must be an absolute HTTP URL")
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("PREFECT_API_URL must not contain credentials")
        self.base_url = urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))
        self.timeout = max(0.1, min(float(timeout), 10.0))
        self.clock = clock

    def _request(self, path: str, body: dict | None = None):
        encoded = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
        request = Request(
            self.base_url + path, data=encoded, method="POST" if encoded else "GET",
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - validated config
            payload = response.read(1_048_577)
            if len(payload) > 1_048_576:
                raise RuntimeError("Prefect response exceeded the bound")
        return json.loads(payload or b"null")

    def __call__(self) -> dict:
        observed_at = self.clock()
        try:
            self._request("/health")
            deployments = self._request("/deployments/filter", {"limit": 100})
            names = {
                str(row.get("name")): {
                    "id": str(row.get("id") or ""), "name": str(row.get("name") or ""),
                    "paused": bool(row.get("paused")),
                }
                for row in deployments if isinstance(row, dict)
            } if isinstance(deployments, list) else {}
            expected = ("execute-task", "scan-ready", "resume-human-waits")
            rows = [{"name": name, **names.get(name, {}),
                     "availability": "available" if name in names else "unknown"}
                    for name in expected]
            latest = self._request("/flow_runs/filter", {
                "flow_runs": {"tags": {"all_": ["oc-work-dispatcher"]}},
                "sort": "START_TIME_DESC", "limit": 1,
            })
            run = latest[0] if isinstance(latest, list) and latest else {}
            return {
                "availability": "available", "observed_at": observed_at,
                "deployments": rows,
                "last_scan": ({
                    "flow_run_ref": str(run.get("id") or ""),
                    "state": str((run.get("state") or {}).get("type") or "unknown").lower(),
                    "started_at": run.get("start_time"), "ended_at": run.get("end_time"),
                } if run else None),
            }
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as error:
            return {
                "availability": "unavailable", "observed_at": observed_at,
                "deployments": [], "last_scan": None,
                "error": {"code": "prefect-unavailable", "message": type(error).__name__},
            }


@dataclass(slots=True)
class RuntimeCenterApplication:
    control: AutomationControlApplication
    provider: object
    task_sessions: TaskSessionRepository
    attempts: AutomationAttemptRepository
    prefect_probe: Callable[[], dict]
    clock: Callable[[], str] = _now
    project_slugs: Callable[[], tuple[str, ...]] | None = None

    def runtime_center(self, session_limit: int = 200) -> dict:
        actor = self.control.actor()
        observed_at = self.clock()
        policies = self.control.list_project_policies()
        if self.project_slugs is not None:
            configured_projects = {row["project"] for row in policies["policies"]}
            known_projects = self.project_slugs()
            if not actor.founder:
                allowed = set(actor.allowed_projects)
                known_projects = tuple(project for project in known_projects if project in allowed)
            for project in known_projects:
                if project not in configured_projects:
                    policies["policies"].append({
                        "project": project, "enabled": False,
                        "default_lane_ref": None, "allowed_lane_refs": [],
                        "max_concurrency": 1, "revision": 0,
                    })
            policies["policies"].sort(key=lambda row: row["project"])
            policies["count"] = len(policies["policies"])
        lanes = self.control.list_lanes()
        prefect = self.prefect_probe()
        agents: list[dict] = []
        hosts: list[dict] = []
        harnesses: list[dict] = []
        sessions: list[dict] = []
        if not actor.founder:
            provider_source = {
                "availability": "unsupported", "observed_at": observed_at,
                "error": {"code": "delegation-required",
                          "message": "global Omnigent inventory requires founder scope"},
            }
        else:
            provider_errors: dict[str, dict[str, str]] = {}
            successful_resources: list[str] = []
            provider_observed_at = observed_at

            def capture(resource: str, operation: Callable[[], object]) -> object | None:
                nonlocal provider_observed_at
                try:
                    value = operation()
                    successful_resources.append(resource)
                    if resource == "capabilities":
                        provider_observed_at = value.as_dict()["observed_at"]  # type: ignore[attr-defined]
                    return value
                except RuntimeProviderError as error:
                    provider_errors[resource] = {
                        "availability": error.availability,
                        "code": error.code,
                        "message": str(error),
                    }
                    return None

            capture("capabilities", self.provider.capabilities)
            agent_rows = capture("agents", self.provider.list_agents)
            if agent_rows is not None:
                agents = [row.as_dict() for row in agent_rows]  # type: ignore[union-attr]
            host_rows = capture("hosts", self.provider.list_hosts)
            if host_rows is not None:
                hosts = [row.as_dict() for row in host_rows]  # type: ignore[union-attr]
            harness_rows = capture("harnesses", self.provider.list_harnesses)
            if harness_rows is not None:
                harnesses = [row.as_dict() for row in harness_rows]  # type: ignore[union-attr]
            session_result = capture("sessions", lambda: self.provider.list_sessions(
                RuntimeSessionQuery(
                    limit=max(1, min(int(session_limit), 200)), include_archived=False,
                )
            ))
            if session_result is not None:
                values, _cursor = session_result  # type: ignore[misc]
                sessions = [row.as_dict() for row in values]

            if not provider_errors:
                provider_source = {
                    "availability": "available", "observed_at": provider_observed_at,
                }
            elif successful_resources:
                provider_source = {
                    "availability": "partial", "observed_at": provider_observed_at,
                    "error": {
                        "code": "provider_partial",
                        "message": "some Omnigent inventories are unavailable",
                    },
                    "resources": {
                        resource: "available" for resource in successful_resources
                    } | {
                        resource: detail["availability"]
                        for resource, detail in provider_errors.items()
                    },
                    "errors": provider_errors,
                }
            else:
                first = next(iter(provider_errors.values()))
                provider_source = {
                    "availability": first["availability"], "observed_at": observed_at,
                    "error": {"code": first["code"], "message": first["message"]},
                    "errors": provider_errors,
                }

        visible_projects = None if actor.founder else tuple(actor.allowed_projects)
        bindings = self.task_sessions.active(visible_projects, limit=200)
        attempt_rows = self.attempts.recent(visible_projects, limit=200)
        binding_by_session = {row.provider_session_ref: row for row in bindings}
        attempt_by_binding = {
            row.task_session_binding_id: row for row in attempt_rows
            if row.task_session_binding_id is not None
        }
        active_sessions = []
        recent_idle = 0
        for session in sessions:
            status = str(session.get("status") or "unknown").lower()
            pending = int(session.get("pending_elicitations") or 0)
            if pending:
                category = "waiting_human"
            elif status in {"failed", "cancelled", "canceled", "error"}:
                category = "failed"
            elif status == "idle":
                if recent_idle >= 20:
                    continue
                recent_idle += 1
                # Idle is not completion evidence for a manual Session, and
                # automatic completion additionally requires non-zero usage.
                category = "idle"
            else:
                category = "running"
            binding = binding_by_session.get(str(session.get("ref") or ""))
            attempt = attempt_by_binding.get(binding.binding_id) if binding else None
            active_sessions.append({
                **session, "category": category,
                "binding": binding.model_dump(mode="json") if binding else None,
                "attempt": attempt.model_dump(mode="json") if attempt else None,
            })

        lane_views = self._lane_views(lanes["lanes"], agents, hosts, active_sessions)
        routable_agents = {
            str(row.get("agent_ref") or "").removeprefix("agent://")
            for row in lane_views if row.get("status") == "enabled"
        }
        active_agents = {str(row.get("agent_ref") or "") for row in active_sessions
                         if row.get("category") in {"running", "waiting_human"}}
        agent_views = [{**row, "registered": True,
                        "routable": str(row.get("ref")) in routable_agents,
                        "active": str(row.get("ref")) in active_agents}
                       for row in agents]
        host_views = [{
            **row,
            "active_sessions": sum(1 for session in active_sessions
                                   if session.get("host_ref") == row.get("ref")
                                   and session.get("category") in {"running", "waiting_human"}),
            "waiting_human": sum(1 for session in active_sessions
                                 if session.get("host_ref") == row.get("ref")
                                 and session.get("category") == "waiting_human"),
        } for row in hosts]
        summary = {
            "automation_worker": prefect.get("availability", "unknown"),
            "prefect": prefect.get("availability", "unknown"),
            "automation_projects": sum(1 for row in policies["policies"] if row["enabled"]),
            "available_lanes": sum(1 for row in lane_views if row["availability"] == "ready"),
            "total_lanes": len(lane_views),
            "online_hosts": sum(1 for row in hosts if row.get("online") is True),
            "running_sessions": sum(1 for row in active_sessions if row["category"] == "running"),
            "waiting_human": sum(1 for row in active_sessions if row["category"] == "waiting_human"),
            "failed": sum(1 for row in active_sessions if row["category"] == "failed"),
        }
        sources = {"prefect": prefect, "omnigent": provider_source,
                   "automation": {"availability": "available", "observed_at": observed_at}}
        return {
            "schema_version": "oc.runtime-center/1", "observed_at": observed_at,
            "partial": any(row.get("availability") != "available" for row in sources.values()),
            "summary": summary, "worker": prefect, "sources": sources,
            "projects": policies["policies"], "lanes": lane_views,
            "resources": {"agents": agent_views, "hosts": host_views, "harnesses": harnesses},
            "sessions": active_sessions,
        }

    def probe_lane(self, lane_ref: str) -> dict:
        lane = self.control.get_lane(lane_ref)
        observed_at = self.clock()
        try:
            agents = [row.as_dict() for row in self.provider.list_agents()]
            hosts = [row.as_dict() for row in self.provider.list_hosts()]
            view = self._lane_views([lane], agents, hosts, [])[0]
            return {"observed_at": observed_at, "lane": view,
                    "ready": view["availability"] == "ready"}
        except RuntimeProviderError as error:
            return {"observed_at": observed_at, "lane": lane, "ready": False,
                    "availability": error.availability,
                    "error": {"code": error.code, "message": str(error)}}

    @staticmethod
    def _lane_views(lanes: list[dict], agents: list[dict], hosts: list[dict],
                    sessions: list[dict]) -> list[dict]:
        agent_ids = {str(row.get("ref")) for row in agents}
        placements = RuntimeCenterApplication._placements()
        online_hosts = {str(row.get("ref")) for row in hosts if row.get("online") is True}
        result = []
        for lane in lanes:
            agent = str(lane.get("agent_ref") or "").removeprefix("agent://")
            placement = placements.get(str(lane.get("placement_selector") or ""), {})
            host_ref = str(placement.get("provider_host_ref") or "")
            if lane.get("status") != "enabled":
                availability = str(lane.get("status"))
            elif agent not in agent_ids or not host_ref or host_ref not in online_hosts:
                availability = "unavailable"
            else:
                availability = "ready"
            active = sum(1 for row in sessions
                         if (row.get("binding") or {}).get("lane_ref") == lane.get("lane_ref")
                         and row.get("category") in {"running", "waiting_human"})
            result.append({**lane, "availability": availability,
                           "resolved_host_ref": host_ref or None, "active_count": active})
        return result

    @staticmethod
    def _placements() -> dict:
        try:
            value = json.loads(os.environ.get("OC_AUTOMATION_PLACEMENTS_JSON", "{}"))
        except json.JSONDecodeError:
            return {}
        return value if isinstance(value, dict) else {}


__all__ = ["PrefectRuntimeProbe", "RuntimeCenterApplication"]
