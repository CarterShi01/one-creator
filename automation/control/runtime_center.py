"""Bounded federated Runtime Center read model; no copied runtime truth."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from oc_app.platform.invocation.permissions import require_permission

from hands.control.domain import RuntimeCreateIntent, RuntimeProviderError, RuntimeSessionQuery
from hands.task_sessions.repository import TaskSessionRepository

from ..repository import AutomationAttemptRepository
from .application import AutomationControlApplication


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class PrefectRuntimeProbe:
    """Small sanitized read adapter for the internal Prefect API."""

    def __init__(self, base_url: str | None = None, *, timeout: float | None = None,
                 clock: Callable[[], str] = _now) -> None:
        raw = str(base_url or os.environ.get("PREFECT_API_URL", "http://oc-prefect:4200/api"))
        parts = urlsplit(raw)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ValueError("PREFECT_API_URL must be an absolute HTTP URL")
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("PREFECT_API_URL must not contain credentials")
        self.base_url = urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))
        configured_timeout = (
            timeout if timeout is not None
            else os.environ.get("OC_PREFECT_RUNTIME_TIMEOUT_SECONDS", "8")
        )
        self.timeout = max(0.1, min(float(configured_timeout), 15.0))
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
            # Health and both inventories are independent reads.  Start all of
            # them together so a cold Prefect pays one bounded timeout window,
            # rather than health latency plus another inventory window.
            with ThreadPoolExecutor(max_workers=3, thread_name_prefix="prefect-read") as pool:
                health_future = pool.submit(self._request, "/health")
                deployments_future = pool.submit(
                    self._request, "/deployments/filter", {"limit": 100},
                )
                latest_future = pool.submit(self._request, "/flow_runs/filter", {
                    "flow_runs": {"tags": {"all_": ["oc-work-dispatcher"]}},
                    "sort": "START_TIME_DESC", "limit": 1,
                })
                health_future.result()
                deployments = deployments_future.result()
                latest = latest_future.result()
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
    project_workspaces: object
    host_links: object
    provider: object
    task_sessions: TaskSessionRepository
    attempts: AutomationAttemptRepository
    prefect_probe: Callable[[], dict]
    clock: Callable[[], str] = _now
    project_slugs: Callable[[], tuple[str, ...]] | None = None
    project_allows_new_sessions: Callable[[str], bool] | None = None

    _project_session_lock = threading.Lock()

    def start_project_session(
        self, project: str, workspace_ref: str, provider_agent_ref: str,
        idempotency_key: str,
    ) -> dict:
        """Start one founder-controlled Project Session without creating a Task."""

        actor = self.control.actor()
        require_permission(actor.permissions, "runtime.workbench")
        slug = str(project or "").removeprefix("project://").strip()
        workspace_key = str(workspace_ref or "").strip()
        agent_key = str(provider_agent_ref or "").strip()
        request_key = str(idempotency_key or "").strip()
        if not slug or len(slug) > 128:
            raise ValueError("Project is required")
        if (self.project_allows_new_sessions is not None
                and not self.project_allows_new_sessions(slug)):
            raise PermissionError("archived Project cannot start a new Session")
        if not workspace_key or len(workspace_key) > 256:
            raise ValueError("workspace_ref is required")
        if not agent_key or len(agent_key) > 256:
            raise ValueError("provider_agent_ref is required")
        if not request_key or len(request_key) > 256:
            raise ValueError("idempotency_key is required")

        workspace_page = self.project_workspaces.list_workspace_instances(
            project=slug, limit=100,
        )
        workspace = next((
            row for row in workspace_page.get("workspaces", [])
            if str(row.get("workspace_ref") or "") == workspace_key
        ), None)
        if workspace is None:
            raise KeyError(workspace_key)
        if (workspace.get("project") != slug or workspace.get("verification") != "bound"
                or workspace.get("lifecycle_state", "active") != "active"
                or workspace.get("availability", "available") != "available"
                or workspace.get("eligible", True) is not True):
            raise PermissionError(
                "Project Session requires an active, recently observed Workspace "
                "bound to this Project"
            )

        links = [
            row for row in self._session_host_links(actor.principal_id)
            if row.get("machine_ref") == workspace.get("machine_ref")
        ]
        if len(links) != 1:
            raise RuntimeError(
                "the selected Workspace must resolve to one machine owned by this account"
            )
        host_ref = str(links[0]["provider_host_ref"])
        host = self.provider.get_host(host_ref)
        if host.online is not True:
            raise RuntimeError("the selected machine is offline")

        agents = [row for row in self.provider.list_agents() if row.ref == agent_key]
        if len(agents) != 1:
            raise KeyError(agent_key)
        agent = agents[0]
        readiness = host.harness_readiness or {}
        if not agent.harness or readiness.get(agent.harness) is not True:
            raise RuntimeError("the selected Agent is not ready on this machine")

        digest = hashlib.sha256(json.dumps({
            "schema": "oc.project-session-intent/1",
            "provider": self.provider.name,
            "principal": actor.principal_id,
            "project": slug,
            "workspace_ref": workspace_key,
            "provider_agent_ref": agent_key,
            "idempotency_key": request_key,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        intent = RuntimeCreateIntent(
            provider_agent_ref=agent.ref,
            executor_kind=agent.harness,
            # Keep a new Project Session untitled. Omnigent seeds its display
            # title from the first user message and may refine it in the
            # background. Project identity belongs to labels/context, not the
            # mutable human-facing Session title.
            title=None,
            provider_host_ref=host_ref,
            workspace=str(workspace["workspace"]),
            labels={
                "oc.origin": "manual",
                "oc.project": slug,
                "oc.workspace": workspace_key,
                # Project Sessions use the first user message as their stable
                # title. Omnigent keeps explicit user/agent renames available,
                # but must not replace this seed with a later semantic pass.
                "oc.title_policy": "first_message",
            },
        )
        with self._project_session_lock:
            live = self.provider.find_session_by_intent(digest)
            deduped = live is not None
            if live is None:
                live = self.provider.create_session(intent, digest)
        return {
            "schema_version": "oc.project-session-start/1",
            "deduped": deduped,
            "session": live.as_dict(),
            "context": {
                "kind": "project", "project": slug, "task_id": None,
                "workspace_ref": workspace_key,
                "machine_ref": workspace["machine_ref"],
                "agent_ref": agent.ref,
            },
        }

    def revoke_project_workspace(self, *, project: str, workspace_ref: str,
                                 expected_revision: int, reason: str) -> dict:
        """Revoke new-work admission and fail closed for Project automation."""
        result = self.project_workspaces.revoke_workspace(
            project=project, workspace_ref=workspace_ref,
            expected_revision=expected_revision, reason=reason,
        )
        policy = self.control.repository.policy(str(project).removeprefix("project://"))
        disabled = False
        if policy is not None and policy.enabled:
            self.control.set_project_policy(
                project=policy.project, enabled=False,
                max_concurrency=policy.max_concurrency,
                default_runner_ref=policy.default_runner_ref,
                expected_revision=policy.revision,
            )
            disabled = True
        return {**result, "automation_disabled": disabled}

    def runtime_center(self, session_limit: int = 50,
                       session_cursor: str | None = None) -> dict:
        actor = self.control.actor()
        require_permission(actor.permissions, "runtime.workbench")
        observed_at = self.clock()
        policies = self.control.list_project_policies()
        workspace_page = self.project_workspaces.list_workspaces()
        workspaces = {row["project"]: row for row in workspace_page["workspaces"]}
        def session_ready(project: str) -> bool:
            page = self.project_workspaces.list_workspace_instances(
                project=project, limit=100,
            )
            return any(row.get("eligible") is True for row in page.get("workspaces", []))
        if self.project_slugs is not None:
            configured_projects = {row["project"] for row in policies["policies"]}
            known_projects = self.project_slugs()
            for project in known_projects:
                if project not in configured_projects:
                    policies["policies"].append({
                        "project": project, "enabled": False,
                        "max_concurrency": 1, "default_runner_ref": None,
                        "revision": 0,
                    })
            policies["policies"].sort(key=lambda row: row["project"])
            policies["count"] = len(policies["policies"])
        runners = self.control.list_runners()
        agents: list[dict] = []
        hosts: list[dict] = []
        sessions: list[dict] = []
        provider_errors: dict[str, dict[str, str]] = {}
        successful_resources: list[str] = []
        provider_observed_at = observed_at

        def capture(resource: str, future) -> object | None:
            nonlocal provider_observed_at
            try:
                value = future.result()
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

        query = RuntimeSessionQuery(
            limit=max(1, min(int(session_limit), 100)), cursor=session_cursor,
            include_archived=False,
        )
        # These are federated read-only inventories. Run them together so
        # one slow upstream endpoint costs one timeout window, not six.
        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="runtime-center") as pool:
            futures = {
                "capabilities": pool.submit(self.provider.capabilities),
                "agents": pool.submit(self.provider.list_agents),
                "hosts": pool.submit(self.provider.list_hosts),
                "sessions": pool.submit(self.provider.list_sessions, query),
            }
            prefect_future = pool.submit(self.prefect_probe)
            capture("capabilities", futures["capabilities"])
            agent_rows = capture("agents", futures["agents"])
            host_rows = capture("hosts", futures["hosts"])
            session_result = capture("sessions", futures["sessions"])
            prefect = prefect_future.result()
        if agent_rows is not None:
            agents = [row.as_dict() for row in agent_rows]  # type: ignore[union-attr]
        if host_rows is not None:
            hosts = [row.as_dict() for row in host_rows]  # type: ignore[union-attr]
        if session_result is not None:
            values, session_next_cursor = session_result  # type: ignore[misc]
            sessions = [row.as_dict() for row in values]
        else:
            session_next_cursor = None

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

        visible_projects = None
        bindings = self.task_sessions.active(visible_projects, limit=200)
        attempt_rows = self.attempts.recent(visible_projects, limit=200)
        binding_by_session = {row.provider_session_ref: row for row in bindings}
        attempt_by_binding = {
            row.task_session_binding_id: row for row in attempt_rows
            if row.task_session_binding_id is not None
        }
        # One Task can retain many immutable Attempts/Sessions across retries.
        # `recent()` is newest-first, so only the first Attempt for a Task is
        # its current execution fact; older Attempts are history even when
        # their own terminal outcome was blocked or their Provider Session
        # still reports failed/pending.
        latest_attempt_by_task: dict[tuple[str, str], str] = {}
        for row in attempt_rows:
            latest_attempt_by_task.setdefault(
                (row.project, str(row.task_id)), row.attempt_id,
            )
        current_attempt_rows = [
            row for row in attempt_rows
            if latest_attempt_by_task.get(
                (row.project, str(row.task_id))
            ) == row.attempt_id
        ]
        # Manual Sessions are not required to have a Runner or Task.  Their
        # Machine is still a first-class OC fact whenever the current account
        # has explicitly linked the Provider Host to an OC Machine.
        session_host_links = self._session_host_links(actor.principal_id)
        machine_by_host = {
            str(row["provider_host_ref"]): str(row["machine_ref"])
            for row in session_host_links
        }
        host_name_by_ref = {
            str(row.get("ref") or ""): str(row.get("name") or "").strip() or None
            for row in hosts
        }
        agent_by_ref = {
            str(row.get("ref") or ""): row
            for row in agents
            if str(row.get("ref") or "")
        }
        active_sessions = []
        recent_idle = 0
        for session in sessions:
            status = str(session.get("status") or "unknown").lower()
            pending = int(session.get("pending_elicitations") or 0)
            binding = binding_by_session.get(str(session.get("ref") or ""))
            attempt = attempt_by_binding.get(binding.binding_id) if binding else None
            historical_attempt = bool(
                attempt and latest_attempt_by_task.get(
                    (attempt.project, str(attempt.task_id))
                ) != attempt.attempt_id
            )
            if historical_attempt or attempt and attempt.outcome == "succeeded":
                category = "completed"
            elif pending or attempt and attempt.outcome == "waiting_human":
                category = "waiting_human"
            elif status in {"failed", "cancelled", "canceled", "error"} or attempt and attempt.outcome == "blocked":
                category = "failed"
            elif status == "idle":
                if recent_idle >= 20:
                    continue
                recent_idle += 1
                # Idle is not completion evidence for a manual Session, and
                # automatic completion additionally requires non-zero usage.
                category = "resumable"
            else:
                category = "running"
            host_ref = str(session.get("host_ref") or "")
            agent = agent_by_ref.get(str(session.get("agent_ref") or ""), {})
            machine_ref = machine_by_host.get(host_ref)
            workspace = (
                self.project_workspaces.workspace_for_root(
                    machine_ref, str(session.get("workspace_fingerprint") or ""),
                )
                if machine_ref and session.get("workspace_fingerprint") else None
            )
            if binding:
                context = {
                    "kind": "task", "project": binding.project,
                    "task_id": binding.task_id, "origin": binding.origin,
                }
            else:
                context = {
                    "kind": "project" if workspace and workspace.get("project") else "temporary",
                    "project": workspace.get("project") if workspace else None,
                    "task_id": None, "origin": "manual",
                }
            active_sessions.append({
                **session, "category": category,
                # Omnigent's bounded Session list can omit fields that remain
                # authoritative in the Agent inventory fetched in this same
                # read.  Preserve explicit Session values and only fill gaps.
                "agent_name": session.get("agent_name") or agent.get("name"),
                "harness": session.get("harness") or agent.get("harness"),
                "machine_ref": machine_ref,
                "machine_name": host_name_by_ref.get(host_ref) if machine_ref else None,
                "workspace_ref": workspace.get("workspace_ref") if workspace else None,
                "workspace_name": (
                    str(workspace.get("workspace") or "").rstrip("/").rsplit("/", 1)[-1]
                    if workspace else None
                ),
                "context": context,
                "binding": binding.model_dump(mode="json") if binding else None,
                "attempt": attempt.model_dump(mode="json") if attempt else None,
            })

        runner_views = self._runner_views(
            runners["runners"], agents, hosts, active_sessions,
        )
        routable_agents = {
            str(row.get("agent_ref") or "").removeprefix("agent://")
            for row in runner_views if row.get("availability") == "ready"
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
        failed_bindings = {
            str((row.get("binding") or {}).get("binding_id") or "")
            for row in active_sessions if row.get("category") == "failed"
        }
        business_blocked = sum(
            1 for row in current_attempt_rows
            if row.outcome == "blocked"
            and (row.task_session_binding_id or "") not in failed_bindings
        )
        summary = {
            "automation_worker": prefect.get("availability", "unknown"),
            "prefect": prefect.get("availability", "unknown"),
            "automation_projects": sum(1 for row in policies["policies"] if row["enabled"]),
            "confirmed_workspaces": sum(
                1 for row in workspaces.values()
                if row.get("verification") == "confirmed"
                and row.get("lifecycle_state", "active") == "active"
            ),
            "available_runners": sum(
                1 for row in runner_views if row["availability"] == "ready"
            ),
            "total_runners": len(runner_views),
            "online_hosts": sum(1 for row in hosts if row.get("online") is True),
            "running_sessions": sum(1 for row in active_sessions if row["category"] == "running"),
            "waiting_human": sum(1 for row in active_sessions if row["category"] == "waiting_human"),
            "failed": (
                sum(1 for row in active_sessions if row["category"] == "failed")
                + business_blocked
            ),
        }
        sources = {"prefect": prefect, "omnigent": provider_source,
                   "automation": {"availability": "available", "observed_at": observed_at}}
        return {
            "schema_version": "oc.runtime-center/3", "observed_at": observed_at,
            "partial": any(row.get("availability") != "available" for row in sources.values()),
            "summary": summary, "worker": prefect, "sources": sources,
            "projects": [
                {**policy, "workspace": workspaces.get(policy["project"]),
                 "session_ready": session_ready(policy["project"])}
                for policy in policies["policies"]
            ],
            "runners": runner_views,
            "team": {
                "profiles": self.control.team.list_roster().get("roles", []),
                "hands": self.control.team.list_hands().get("hands", []),
            },
            "resources": {"agents": agent_views, "hosts": host_views},
            # This top-level collection drives current assigning/attention UI.
            # Older Attempts remain available through their Session join and
            # the Task execution history; they must not look actionable here.
            "attempts": [row.model_dump(mode="json") for row in current_attempt_rows],
            "sessions": active_sessions,
            "session_next_cursor": session_next_cursor,
        }

    def set_session_archived(self, session_ref: str, archived: bool = True) -> dict:
        require_permission(self.control.actor().permissions, "runtime.workbench")
        ref = str(session_ref or "").strip()
        current = self.provider.get_session(ref)
        if current.archived is bool(archived):
            return {"changed": False, "session": current.as_dict()}
        updated = self.provider.set_session_archived(ref, bool(archived))
        return {"changed": True, "session": updated.as_dict()}

    def probe_runner(self, runner_ref: str) -> dict:
        require_permission(self.control.actor().permissions, "runtime.workbench")
        runner = self.control.get_runner(runner_ref)
        observed_at = self.clock()
        try:
            agents = [row.as_dict() for row in self.provider.list_agents()]
            hosts = [row.as_dict() for row in self.provider.list_hosts()]
            view = self._runner_views([runner], agents, hosts, [])[0]
            return {"observed_at": observed_at, "runner": view,
                    "ready": view["availability"] == "ready"}
        except RuntimeProviderError as error:
            return {"observed_at": observed_at, "runner": runner, "ready": False,
                    "availability": error.availability,
                    "error": {"code": error.code, "message": str(error)}}

    def _runner_views(self, runners: list[dict], agents: list[dict], hosts: list[dict],
                      sessions: list[dict]) -> list[dict]:
        agent_by_ref = {str(row.get("ref")): row for row in agents}
        host_by_ref = {str(row.get("ref")): row for row in hosts}
        compatible = {
            str(row.name): set(str(value) for value in row.harnesses)
            for row in self.control.team.hand_descriptors()
        }
        links = self._runtime_host_links()
        result = []
        for runner in runners:
            agent_ref = str(runner.get("agent_ref") or "").removeprefix("agent://")
            agent = agent_by_ref.get(agent_ref)
            machine_ref = str(runner.get("machine_ref") or "")
            machine_links = links.get(machine_ref, [])
            host_ref = (str(machine_links[0].get("provider_host_ref") or "")
                        if len(machine_links) == 1 else "")
            host = host_by_ref.get(host_ref)
            agent_harness = str((agent or {}).get("harness") or "")
            reasons = []
            if runner.get("status") != "enabled":
                availability = str(runner.get("status"))
            else:
                if len(machine_links) == 0:
                    reasons.append("missing-host-link")
                elif len(machine_links) > 1:
                    reasons.append("ambiguous-host-link")
                if agent is None:
                    reasons.append("agent-missing")
                if agent_harness not in compatible.get(str(runner.get("hand") or ""), set()):
                    reasons.append("agent-harness-incompatible")
                if host is None or host.get("online") is not True:
                    reasons.append("host-offline-or-unknown")
                configured = set(str(value) for value in (host or {}).get("configured_harnesses") or ())
                if agent_harness and configured and agent_harness not in configured:
                    reasons.append("host-harness-unavailable")
                availability = "ready" if not reasons else "unavailable"
            active = sum(1 for row in sessions
                         if ((row.get("binding") or {}).get("runner_ref") == runner.get("runner_ref")
                             or (row.get("attempt") or {}).get("runner_ref") == runner.get("runner_ref"))
                         and row.get("category") in {"running", "waiting_human"})
            result.append({**runner, "availability": availability,
                           "availability_reasons": reasons,
                           "resolved_host_ref": host_ref or None,
                           "resolved_agent_harness": agent_harness or None,
                           "active_count": active})
        return result

    def _runtime_host_links(self) -> dict[str, list[dict]]:
        owner = os.environ.get("OC_AUTOMATION_RUNTIME_OWNER", "").strip()
        owner_ref = (owner if owner.startswith("principal://") else f"principal://{owner}") if owner else None
        rows: list[dict] = []
        # The repository has no global list by design. Resolve only Machines
        # named by current Runners, then optionally narrow the Omnigent owner.
        for machine in {row.machine_ref for row in self.control.repository.runners()}:
            selected = self.host_links.host_links_for_machine("omnigent", machine)
            for link in selected:
                if owner_ref is None or link.owner_ref == owner_ref:
                    rows.append(link.model_dump(mode="json"))
        result: dict[str, list[dict]] = {}
        for row in rows:
            result.setdefault(str(row["machine_ref"]), []).append(row)
        return result

    def _session_host_links(self, principal_id: str) -> list[dict]:
        """Read only the signed-in account's explicit Host identities.

        Runner placement may use a separately configured automation owner;
        interactive Session placement must never borrow that service identity.
        """
        owner = str(principal_id or "").strip()
        owner_ref = owner if owner.startswith("principal://") else f"principal://{owner}"
        return [
            row.model_dump(mode="json")
            for row in self.host_links.host_links(owner_ref)
            if row.provider == getattr(self.provider, "name", "")
        ]


__all__ = ["PrefectRuntimeProbe", "RuntimeCenterApplication"]
