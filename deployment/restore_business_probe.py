"""Run read-only Personal business probes without disclosing the session token."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import quote

from oc_app.bootstrap.storage import configure_storage
from oc_app.modules.account.adapters import session_tokens, users
from oc_app.modules.account.adapters.sql_store import AccountStore
from oc_app.modules.work.adapters.kanboard import KanboardWorkStore
from storage.providers.openviking.config import OpenVikingConfig
from storage.providers.openviking.store import OpenVikingStore

PROBE_SCHEMA = "contextoctopus.restore-business-probe/1"
_MAX_RESPONSE_BYTES = 1024 * 1024


class BusinessProbeError(RuntimeError):
    """The restored product cannot serve one of its minimum use cases."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _active_owner() -> dict[str, Any]:
    _, runtime = configure_storage()
    projection: Any = AccountStore(factory=runtime.relational).adapter(users).list_users()
    rows = projection.get("users") if isinstance(projection, dict) else None
    if not isinstance(rows, list):
        raise BusinessProbeError("account-projection-invalid")
    owners = [
        row for row in rows
        if isinstance(row, dict)
        and row.get("status") == "active"
        and row.get("role") == "owner"
        and isinstance(row.get("session_epoch"), int)
    ]
    if len(owners) != 1:
        raise BusinessProbeError("one-active-owner-required")
    return owners[0]


def _request(path: str, token: str | None = None) -> dict[str, Any]:
    request = urllib.request.Request(
        "http://127.0.0.1:8932" + path,
        headers={"authorization": "Bearer " + token} if token else {},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        response = opener.open(request, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise BusinessProbeError("oc-app-unreachable") from error
    try:
        status = response.status
        raw = response.read(_MAX_RESPONSE_BYTES + 1)
    finally:
        response.close()
    if status != 200 or len(raw) > _MAX_RESPONSE_BYTES:
        raise BusinessProbeError("oc-app-business-response-rejected")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BusinessProbeError("oc-app-business-response-invalid") from error
    if not isinstance(document, dict):
        raise BusinessProbeError("oc-app-business-response-invalid")
    return document


def _list(value: dict[str, Any], name: str) -> list[Any]:
    rows = value.get(name)
    if not isinstance(rows, list):
        raise BusinessProbeError("oc-app-business-response-invalid")
    return rows


def run_business_probes() -> dict[str, Any]:
    """Exercise Account, Project, Work, Experts and content through the App."""
    account = _active_owner()
    secret = session_tokens.secret_from_environment()
    token = session_tokens.issue(account, secret=secret, ttl_seconds=300)

    ready = _request("/health/live")
    projects = _list(_request("/v1/projects", token), "projects")
    roles = _list(_request("/v1/team/roster", token), "roles")

    # This direct read is required even for a valid empty Project catalog. The
    # human Work endpoint below then proves the OC application composition.
    kanboard: Any = KanboardWorkStore._client()
    try:
        kanboard_projects = kanboard.get_all_projects()
    finally:
        kanboard.close()
    if not isinstance(kanboard_projects, list):
        raise BusinessProbeError("kanboard-business-response-invalid")
    work = _request("/v1/work/board?status=todo&level=root&limit=1", token)
    _list(work, "tasks")

    content = OpenVikingStore(OpenVikingConfig.from_env())
    content.require_ready()
    if content.stat("", hash_content=False).get("kind") != "directory":
        raise BusinessProbeError("openviking-root-invalid")

    resource_checks = 0
    task_checks = 0
    for project in projects:
        slug = project.get("slug") if isinstance(project, dict) else None
        if not isinstance(slug, str) or not slug:
            raise BusinessProbeError("project-projection-invalid")
        tasks = _request(
            "/v1/work/tasks?project=" + quote(slug, safe="")
            + "&include_archived=true&limit=1",
            token,
        )
        _list(tasks, "tasks")
        task_checks += 1
        resources = _request(
            "/v1/project-resources/list?subject_ref="
            + quote("project://" + slug, safe="")
            + "&limit=1",
            token,
        )
        # Project Resource projection uses either `entries` or `resources`
        # across the supported data-format-1 release line.
        if not isinstance(resources.get("entries", resources.get("resources")), list):
            raise BusinessProbeError("project-resource-projection-invalid")
        resource_checks += 1

    if ready.get("ok") is not True:
        raise BusinessProbeError("oc-app-not-ready")
    return {
        "schema": PROBE_SCHEMA,
        "ok": True,
        "checks": {
            "account": {"passed": True, "active_owners": 1},
            "project": {"passed": True, "count": len(projects)},
            "work": {
                "passed": True,
                "provider_projects": len(kanboard_projects),
                "project_queries": task_checks,
            },
            "experts": {"passed": True, "count": len(roles)},
            "content": {
                "passed": True,
                "root_read": True,
                "project_queries": resource_checks,
            },
        },
        "credential_disclosed": False,
        "business_content_disclosed": False,
    }


def main() -> int:
    try:
        result = run_business_probes()
    except Exception:  # noqa: BLE001 - the process boundary must emit only fixed, redacted failure.
        # Fixed failure only: never serialize response bodies, names, paths,
        # credentials, provider errors or traceback material.
        result = {
            "schema": PROBE_SCHEMA,
            "ok": False,
            "reason": "business-probe-failed",
            "credential_disclosed": False,
            "business_content_disclosed": False,
        }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
