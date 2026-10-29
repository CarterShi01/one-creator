"""Bounded federated Runtime Center read model; no copied runtime truth."""

from __future__ import annotations

import hashlib
import json
import os
import re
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


def _harness_capability_refs(value: object) -> tuple[str, ...]:
    """Return the integration harness id and its Omnigent family alias.

    Agent and Host inventory uses UI integration ids such as
    ``codex-native`` while the harness-capability endpoint reports the family
    as ``codex``. They describe the same interrupt-capable runtime. Preserve
    exact matching first and only then try the mechanically related family id.
    """

    ref = str(value or "").strip()
    if not ref:
        return ()
    aliases = [ref]
    if ref.endswith("-native") and len(ref) > len("-native"):
        aliases.append(ref.removesuffix("-native"))
    elif ref.startswith("native-") and len(ref) > len("native-"):
        aliases.append(ref.removeprefix("native-"))
    return tuple(dict.fromkeys(aliases))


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
    task_getter: Callable[[str, str], dict] | None = None
    progress_getter: Callable[..., dict] | None = None
    questions_getter: Callable[[str], dict] | None = None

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
        if slug not in set(actor.allowed_projects):
            raise PermissionError("Project Session is outside the authorized Project scope")
        self.control.require_project_access(slug, "execute")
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
            # title from the first user message. Project identity belongs to
            # labels/context, not the mutable human-facing Session title.
            title=None,
            provider_host_ref=host_ref,
            workspace=str(workspace["workspace"]),
            # Keep the interactive Cockpit route independent from the user's
            # global Codex default. A model can be healthy in this process yet
            # rejected on the subscription-backed native CLI path; Operations
            # owns the last-known-good model for newly created remote Sessions.
            model_override=(
                os.environ.get("OC_CODEX_PROJECT_SESSION_MODEL", "").strip() or None
                if agent.harness == "codex-native" else None
            ),
            labels={
                "oc.origin": "manual",
                "oc.project": slug,
                "oc.workspace": workspace_key,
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
            "site_ref": f"session://omnigent/{live.ref}",
            "session": live.as_dict(),
            "context": {
                "kind": "project", "project": slug, "task_id": None,
                "workspace_ref": workspace_key,
                "machine_ref": workspace["machine_ref"],
                "agent_ref": agent.ref,
                "model_override": intent.model_override,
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
                       session_cursor: str | None = None,
                       project_filter: str | None = None) -> dict:
        actor = self.control.actor()
        require_permission(actor.permissions, "runtime.workbench")
        selected_project = str(project_filter or "").removeprefix("project://").strip()
        if selected_project:
            self.control.require_project_access(selected_project, "read")
        observed_at = self.clock()
        policies = self.control.observe_project_policies()
        workspace_page = self.project_workspaces.list_workspaces()
        workspaces = {row["project"]: row for row in workspace_page["workspaces"]}
        def session_ready(project: str) -> bool:
            page = self.project_workspaces.list_workspace_instances(
                project=project, limit=100,
            )
            return any(row.get("eligible") is True for row in page.get("workspaces", []))
        if self.project_slugs is not None:
            configured_projects = {row["project"] for row in policies["policies"]}
            known_projects = tuple(
                project for project in self.project_slugs()
                if project in set(actor.allowed_projects)
            )
            for project in known_projects:
                if selected_project and project != selected_project:
                    continue
                if project not in configured_projects:
                    policies["policies"].append({
                        "project": project, "enabled": False,
                        "max_concurrency": 1, "default_runner_ref": None,
                        "revision": 0,
                    })
            policies["policies"].sort(key=lambda row: row["project"])
            policies["count"] = len(policies["policies"])
        if selected_project:
            policies["policies"] = [
                row for row in policies["policies"]
                if row["project"] == selected_project
            ]
            policies["count"] = len(policies["policies"])
        runners = self.control.observe_runners()
        agents: list[dict] = []
        hosts: list[dict] = []
        harnesses: list[dict] = []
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
        with ThreadPoolExecutor(max_workers=6, thread_name_prefix="runtime-center") as pool:
            futures = {
                "capabilities": pool.submit(self.provider.capabilities),
                "agents": pool.submit(self.provider.list_agents),
                "hosts": pool.submit(self.provider.list_hosts),
                "harnesses": pool.submit(self.provider.list_harnesses),
                "sessions": pool.submit(self.provider.list_sessions, query),
            }
            prefect_future = pool.submit(self.prefect_probe)
            capture("capabilities", futures["capabilities"])
            agent_rows = capture("agents", futures["agents"])
            host_rows = capture("hosts", futures["hosts"])
            harness_rows = capture("harnesses", futures["harnesses"])
            session_result = capture("sessions", futures["sessions"])
            prefect = prefect_future.result()
        if agent_rows is not None:
            agents = [row.as_dict() for row in agent_rows]  # type: ignore[union-attr]
        if host_rows is not None:
            hosts = [row.as_dict() for row in host_rows]  # type: ignore[union-attr]
        if harness_rows is not None:
            harnesses = [row.as_dict() for row in harness_rows]  # type: ignore[union-attr]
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

        # Tenant administration never implies Project visibility. An empty
        # membership set must remain empty, not degrade into provider-global.
        visible_projects = frozenset(
            {selected_project} if selected_project else actor.allowed_projects
        )
        # Repository filters are an optimization, never the authorization
        # boundary.  Re-check every returned row so an adapter regression (or
        # an empty-list-as-all implementation) cannot widen visibility.
        bindings = [
            row for row in self.task_sessions.active(tuple(visible_projects), limit=200)
            if row.project in visible_projects
        ]
        attempt_rows = [
            row for row in self.attempts.recent(tuple(visible_projects), limit=200)
            if row.project in visible_projects
        ]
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
        owned_host_refs = {
            str(row["provider_host_ref"]) for row in session_host_links
        }
        hosts = [row for row in hosts if str(row.get("ref") or "") in owned_host_refs]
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
        harness_by_ref = {
            str(row.get("ref") or ""): row
            for row in harnesses
            if str(row.get("ref") or "")
        }
        active_sessions = []
        recent_idle = 0
        for session in sessions:
            session_ref = str(session.get("ref") or "")
            binding = binding_by_session.get(session_ref)
            if binding is None and session_ref:
                # Do not reinterpret a Session bound to an inaccessible
                # Project as an unbound/personal Session merely because the
                # scoped bulk query correctly omitted its binding.
                actual_binding = self.task_sessions.by_session(
                    getattr(self.provider, "name", ""), session_ref,
                )
                if (actual_binding is not None
                        and actual_binding.project not in visible_projects):
                    continue
                binding = actual_binding
            attempt = attempt_by_binding.get(binding.binding_id) if binding else None
            historical_attempt = bool(
                attempt and latest_attempt_by_task.get(
                    (attempt.project, str(attempt.task_id))
                ) != attempt.attempt_id
            )
            category = self._category(
                session, attempt, historical=historical_attempt,
            )
            if category == "resumable":
                if recent_idle >= 20:
                    continue
                recent_idle += 1
            host_ref = str(session.get("host_ref") or "")
            if binding is None and host_ref not in owned_host_refs:
                # Provider inventory without an OC owner binding is
                # quarantined, never reinterpreted as a personal Session.
                continue
            agent = agent_by_ref.get(str(session.get("agent_ref") or ""), {})
            harness_ref = str(session.get("harness") or agent.get("harness") or "")
            harness = next((
                harness_by_ref[candidate]
                for candidate in _harness_capability_refs(harness_ref)
                if candidate in harness_by_ref
            ), {})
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
            if (context.get("project")
                    and context.get("project") not in actor.allowed_projects):
                continue
            active_sessions.append({
                **session, "category": category,
                # Omnigent's bounded Session list can omit fields that remain
                # authoritative in the Agent inventory fetched in this same
                # read.  Preserve explicit Session values and only fill gaps.
                "agent_name": session.get("agent_name") or agent.get("name"),
                "harness": session.get("harness") or agent.get("harness"),
                "runtime_capabilities": {
                    "interrupt": harness.get("interrupt")
                    if isinstance(harness.get("interrupt"), bool) else None,
                },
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

    @staticmethod
    def _session_ref(site_ref: str) -> str:
        value = str(site_ref or "").strip()
        matched = re.fullmatch(
            r"session://omnigent/([A-Za-z0-9][A-Za-z0-9._~-]{0,255})", value,
        )
        if matched is None:
            raise ValueError("site_ref must be a canonical Omnigent Session reference")
        return matched.group(1)

    @staticmethod
    def session_ref(site_ref: str) -> str:
        """Return the Provider Session id from one canonical execution-site ref."""

        return RuntimeCenterApplication._session_ref(site_ref)

    @staticmethod
    def _value(row: object | None, field: str, default=None):
        if isinstance(row, dict):
            return row.get(field, default)
        return getattr(row, field, default)

    @staticmethod
    def _category(session: dict, attempt: object | None, *, historical: bool = False) -> str:
        status = str(session.get("status") or "unknown").lower()
        pending = int(session.get("pending_elicitations") or 0)
        outcome = str(RuntimeCenterApplication._value(attempt, "outcome", "") or "")
        if historical or outcome == "succeeded":
            return "completed"
        if pending or outcome == "waiting_human":
            return "waiting_human"
        if status in {"failed", "cancelled", "canceled", "error"} or outcome == "blocked":
            return "failed"
        if status in {"stopped", "completed", "complete", "succeeded"}:
            return "completed"
        if status == "idle":
            return "resumable"
        if status in {"running", "active", "queued", "starting"}:
            return "running"
        return "unknown"

    @staticmethod
    def _supported_actions(session: dict, attempt: object | None,
                           category: str) -> tuple[str, ...]:
        actions = ["inspect", "progress"]
        archived = session.get("archived") is True
        pending = int(session.get("pending_elicitations") or 0)
        status = str(session.get("status") or "unknown").lower()
        session_active = status in {"running", "active", "queued", "starting"}
        if archived:
            return (*actions, "unarchive")
        if attempt is None:
            if session.get("harness") == "codex-native":
                actions.append("set_mode")
            if pending:
                actions.append("answer")
            if category not in {"completed", "failed"}:
                actions.extend(("send", "stop"))
                if (session.get("runtime_capabilities") or {}).get("interrupt") is True:
                    actions.append("interrupt")
            if category not in {"running", "waiting_human"}:
                actions.append("archive")
            return tuple(dict.fromkeys(actions))
        mode = str(RuntimeCenterApplication._value(attempt, "control_mode", "") or "")
        outcome = str(RuntimeCenterApplication._value(attempt, "outcome", "") or "")
        # A pending elicitation is not terminal even though the automation
        # Attempt is temporarily marked blocked while Prefect is suspended.
        # Keep answer/takeover/stop available and never expose archive/retry
        # until that human wait has actually cleared.
        if pending:
            actions.append("answer")
            if mode == "automation_control":
                actions.extend(("takeover", "stop"))
            elif mode == "human_control":
                actions.extend(("send", "stop"))
                if (session.get("runtime_capabilities") or {}).get("interrupt") is True:
                    actions.append("interrupt")
            return tuple(dict.fromkeys(actions))
        if outcome == "blocked":
            # A blocked Attempt can precede the asynchronous Session stop.
            # Neither archive nor retry may masquerade as stop or start a new
            # Attempt while the old Session is still live.
            if session_active:
                actions.append("stop")
            else:
                actions.extend(("retry", "archive"))
            return tuple(dict.fromkeys(actions))
        if outcome == "succeeded" or category == "completed":
            if not session_active:
                actions.append("archive")
            return tuple(dict.fromkeys(actions))
        if mode == "automation_control":
            actions.extend(("takeover", "stop"))
        elif mode == "human_control":
            actions.extend(("send", "stop", "return"))
            if (session.get("runtime_capabilities") or {}).get("interrupt") is True:
                actions.append("interrupt")
        return tuple(dict.fromkeys(actions))

    def _execution_site(self, session: dict, *, binding=None, attempt=None,
                        historical: bool = False, project: str | None = None,
                        workspace_ref: str | None = None) -> dict:
        session_ref = str(session.get("ref") or "").strip()
        if not session_ref:
            raise RuntimeError("Provider Session has no stable reference")
        category = self._category(session, attempt, historical=historical)
        kind = "task_automatic" if attempt is not None else (
            "task_manual" if binding is not None else "project_manual"
        )
        selected_project = (
            str(self._value(binding, "project", "") or "")
            or str(self._value(attempt, "project", "") or "")
            or str(project or "")
            or None
        )
        task_id = (
            str(self._value(binding, "task_id", "") or "")
            or str(self._value(attempt, "task_id", "") or "")
            or None
        )
        control_mode = (
            str(self._value(attempt, "control_mode", "") or "manual_control")
        )
        control_revision = int(self._value(attempt, "control_revision", 0) or 0)
        task_revision = None
        work_source = {
            "availability": "available" if task_id else "not_applicable",
            "observed_at": self.clock() if task_id else None,
        }
        if selected_project and task_id and self.task_getter is not None:
            try:
                task = self.task_getter(selected_project, task_id)
                task_revision = (
                    str(task.get("revision")) if task.get("revision") is not None else None
                )
            except (KeyError, PermissionError):
                raise
            except Exception as error:
                work_source = {
                    "availability": "unavailable", "observed_at": self.clock(),
                    "error": {"code": "work_unavailable", "message": type(error).__name__},
                }
        return {
            "schema_version": "oc.execution-site/1",
            "site_ref": f"session://omnigent/{session_ref}",
            "kind": kind,
            "title": session.get("title") or (
                f"Task #{task_id}" if task_id else f"Session {session_ref}"
            ),
            "category": category,
            "control": {
                "mode": control_mode,
                "revision": control_revision,
                "supported_actions": list(
                    self._supported_actions(session, attempt, category)
                ),
            },
            "context": {
                "project_ref": f"project://{selected_project}" if selected_project else None,
                "task_ref": (
                    f"kanban://{selected_project}/_work/{task_id}"
                    if selected_project and task_id else None
                ),
                "task_revision": task_revision,
                "attempt_ref": (
                    f"automation://attempt/{self._value(attempt, 'attempt_id')}"
                    if attempt is not None else None
                ),
                "binding_ref": self._value(binding, "binding_id"),
                "workspace_ref": workspace_ref,
            },
            "session": session,
            "sources": {
                "omnigent": {
                    "availability": session.get("availability", "available"),
                    "observed_at": session.get("observed_at") or self.clock(),
                },
                "automation": {
                    "availability": "available" if attempt is not None else "not_applicable",
                    "observed_at": self._value(attempt, "updated_at"),
                },
                "work": work_source,
            },
        }

    def _attempt_for_binding(self, binding) -> tuple[object | None, bool]:
        if binding is None:
            return None, False
        rows = self.attempts.list(binding.project, str(binding.task_id), limit=200)
        selected = next(
            (row for row in rows if row.task_session_binding_id == binding.binding_id),
            None,
        )
        return selected, bool(selected is not None and rows and rows[0].attempt_id != selected.attempt_id)

    def list_execution_sites(self, *, project: str | None = None,
                             category: str | None = None, limit: int = 50,
                             cursor: str | None = None) -> dict:
        bounded = max(1, min(int(limit), 100))
        selected_project = str(project or "").removeprefix("project://").strip()
        projection = self.runtime_center(
            session_limit=bounded, session_cursor=str(cursor) if cursor else None,
            project_filter=selected_project or None,
        )
        if selected_project:
            self.control.require_project_access(selected_project, "read")
        selected_category = str(category or "").strip().lower()
        sites = []
        for row in projection.get("sessions", []):
            context = row.get("context") if isinstance(row.get("context"), dict) else {}
            if selected_project and context.get("project") != selected_project:
                continue
            if selected_category and row.get("category") != selected_category:
                continue
            binding_row = row.get("binding") if isinstance(row.get("binding"), dict) else None
            attempt_row = row.get("attempt") if isinstance(row.get("attempt"), dict) else None
            session_ref = str(row.get("ref") or "")
            sites.append({
                "schema_version": "oc.execution-site/1",
                "site_ref": f"session://omnigent/{session_ref}",
                "kind": "task_automatic" if attempt_row else (
                    "task_manual" if binding_row else "project_manual"
                ),
                "title": row.get("title") or row.get("agent_name") or session_ref,
                "category": row.get("category", "unknown"),
                "control": {
                    "mode": (attempt_row or {}).get("control_mode", "manual_control"),
                    "revision": int((attempt_row or {}).get("control_revision") or 0),
                    "supported_actions": list(self._supported_actions(
                        row,
                        attempt_row,
                        str(row.get("category") or "unknown"),
                    )),
                },
                "context": {
                    "project_ref": (
                        f"project://{context['project']}" if context.get("project") else None
                    ),
                    "task_ref": (
                        f"kanban://{context['project']}/_work/{context['task_id']}"
                        if context.get("project") and context.get("task_id") else None
                    ),
                    "attempt_ref": (
                        f"automation://attempt/{attempt_row['attempt_id']}"
                        if attempt_row and attempt_row.get("attempt_id") else None
                    ),
                    "binding_ref": (binding_row or {}).get("binding_id"),
                    "workspace_ref": row.get("workspace_ref"),
                },
            })
        return {
            "schema_version": "oc.execution-sites/1",
            "observed_at": projection.get("observed_at"),
            "partial": projection.get("partial", False),
            "sites": sites,
            "next_cursor": projection.get("session_next_cursor"),
            "sources": projection.get("sources", {}),
        }

    def get_execution_site(self, site_ref: str) -> dict:
        actor = self.control.actor()
        require_permission(actor.permissions, "runtime.workbench")
        ref = self._session_ref(site_ref)
        binding = self.task_sessions.by_session(self.provider.name, ref)
        if binding is not None:
            self.control.require_project_access(binding.project, "read")
        session = self.provider.get_session(ref).as_dict()
        owned_host_refs = {
            str(row["provider_host_ref"])
            for row in self._session_host_links(actor.principal_id)
        }
        if binding is None and str(session.get("host_ref") or "") not in owned_host_refs:
            raise PermissionError("execution site is outside the current principal scope")
        try:
            harnesses = self.provider.list_harnesses()
            capability_refs = _harness_capability_refs(session.get("harness"))
            harness = next((row for row in harnesses if row.ref in capability_refs), None)
            session["runtime_capabilities"] = {
                "interrupt": harness.interrupt if harness is not None else None,
            }
        except RuntimeProviderError:
            session["runtime_capabilities"] = {"interrupt": None}
        attempt, historical = self._attempt_for_binding(binding)
        project = None
        workspace_ref = None
        if binding is None:
            machine_by_host = {
                str(row["provider_host_ref"]): str(row["machine_ref"])
                for row in self._session_host_links(actor.principal_id)
            }
            machine_ref = machine_by_host.get(str(session.get("host_ref") or ""))
            workspace = (
                self.project_workspaces.workspace_for_root(
                    machine_ref, str(session.get("workspace_fingerprint") or ""),
                )
                if machine_ref and session.get("workspace_fingerprint") else None
            )
            if workspace:
                project = str(workspace.get("project") or "") or None
                workspace_ref = str(workspace.get("workspace_ref") or "") or None
        if binding is not None and binding.project not in actor.allowed_projects:
            raise PermissionError("execution site is outside the authorized Project scope")
        if binding is None and project and project not in actor.allowed_projects:
            raise PermissionError("execution site is outside the authorized Project scope")
        if binding is None and project:
            self.control.require_project_access(project, "read")
        return self._execution_site(
            session, binding=binding, attempt=attempt, historical=historical,
            project=project, workspace_ref=workspace_ref,
        )

    def get_execution_progress(self, site_ref: str, *, after: str | None = None,
                               limit: int = 20) -> dict:
        site = self.get_execution_site(site_ref)
        if self.progress_getter is None or self.questions_getter is None:
            raise RuntimeError("execution progress projection is unavailable")
        session_ref = self._session_ref(site_ref)
        partial = False
        try:
            progress = self.progress_getter(
                session_ref, after=after, limit=max(1, min(int(limit), 20)),
            )
        except RuntimeProviderError as error:
            partial = True
            progress = {
                "availability": error.availability,
                "error": {"code": error.code, "message": str(error)},
                "items": [], "next_cursor": None,
            }
        try:
            questions = self.questions_getter(session_ref)
        except RuntimeProviderError as error:
            partial = True
            questions = {
                "availability": error.availability,
                "error": {"code": error.code, "message": str(error)},
                "elicitations": [],
            }
        return {
            "schema_version": "oc.execution-progress/1",
            "site": site,
            "partial": partial,
            "progress": progress,
            "questions": questions,
            "observed_at": self.clock(),
        }

    def set_session_archived(self, session_ref: str, archived: bool = True) -> dict:
        require_permission(self.control.actor().permissions, "runtime.workbench")
        ref = str(session_ref or "").strip()
        self.get_execution_site(f"session://omnigent/{ref}")
        binding = self.task_sessions.by_session(self.provider.name, ref)
        if binding is not None:
            self.control.require_project_access(binding.project, "update")
        current = self.provider.get_session(ref)
        if current.archived is bool(archived):
            return {"changed": False, "session": current.as_dict()}
        updated = self.provider.set_session_archived(ref, bool(archived))
        return {"changed": True, "session": updated.as_dict()}

    def probe_runner(self, runner_ref: str) -> dict:
        require_permission(self.control.actor().permissions, "runtime.workbench")
        runner = next((row for row in self.control.observe_runners()["runners"]
                       if row["runner_ref"] == runner_ref), None)
        if runner is None:
            raise KeyError(runner_ref)
        observed_at = self.clock()
        try:
            # Agent and Host inventories are independent. A focused
            # post-command readiness read must cost one provider timeout, not
            # two serial timeout windows.
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="runner-probe") as pool:
                agents_future = pool.submit(self.provider.list_agents)
                hosts_future = pool.submit(self.provider.list_hosts)
                agents = [row.as_dict() for row in agents_future.result()]
                hosts = [row.as_dict() for row in hosts_future.result()]
            view = self._runner_views([runner], agents, hosts, [])[0]
            return {"observed_at": observed_at, "runner": view,
                    "ready": view["availability"] == "ready"}
        except RuntimeProviderError as error:
            return {"observed_at": observed_at, "runner": runner, "ready": False,
                    "availability": error.availability,
                    "error": {"code": error.code, "message": str(error)}}

    def project_automation_readiness(self, project: str) -> dict:
        """Focused Project route read for Task creation.

        This deliberately excludes Prefect and Session inventories. Creating
        a Task needs only the persisted Project policy, its fixed Workspace,
        and the selected Runner's live placement.
        """

        actor = self.control.actor()
        require_permission(actor.permissions, "runtime.workbench")
        slug = str(project or "").removeprefix("project://").strip()
        if slug not in set(actor.allowed_projects):
            raise PermissionError("automation readiness is outside the authorized Project scope")
        self.control.require_project_access(slug, "read")
        selected = next((row for row in self.control.observe_project_policies()["policies"]
                         if row["project"] == slug), None)
        workspace = self.project_workspaces.get_workspace(slug)["workspace"]
        instances = self.project_workspaces.list_workspace_instances(
            project=slug, limit=100,
        )["workspaces"]
        policy = {
            **(selected or {
                "project": slug, "enabled": False, "max_concurrency": 1,
                "default_runner_ref": None, "revision": 0,
            }),
            "workspace": workspace,
            "session_ready": any(row.get("eligible") is True for row in instances),
        }
        runner_ref = policy.get("default_runner_ref")
        probe = self.probe_runner(str(runner_ref)) if runner_ref else None
        return {
            "schema_version": "oc.project-automation-readiness/1",
            "observed_at": self.clock(), "project": slug,
            "policy": policy,
            "runner": probe.get("runner") if probe else None,
            "ready": bool(
                policy["enabled"]
                and workspace
                and workspace.get("verification") == "confirmed"
                and workspace.get("lifecycle_state", "active") == "active"
                and probe and probe.get("ready") is True
            ),
        }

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
