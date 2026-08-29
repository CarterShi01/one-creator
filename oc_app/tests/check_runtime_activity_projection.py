"""Runtime-backed Activity truth partition and shadow migration checks."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.activity.adapters import (
    ObjectDbActivityRepository, RuntimeActivityProjection,
)
from oc_app.modules.activity.application import ActivityApplication
from oc_app.modules.activity.api import ActivityActor
from oc_app.modules.activity.domain import beat
from oc_app.modules.runtime_session.adapters import ObjectDbRuntimeRepository
from oc_app.modules.runtime_session.domain import (
    ManagedSessionBinding, RuntimeCapabilities, RuntimeHarnessView, RuntimeHostLink,
    RuntimeHostView, RuntimeProviderUnavailable, RuntimeSessionView,
)


NOW = "2026-08-29T14:00:00Z"
POLICY = {
    "presence": {"runner_seconds": 90, "interactive_seconds": 300},
    "scan": {"retention_days": 90, "ignore_path_globs": []},
    "candidates": {"min_turns": 10, "window_days": 90, "max_open": 5},
}


class Policy:
    def document(self):
        return POLICY


class Provider:
    name = "omnigent"

    def capabilities(self):
        return RuntimeCapabilities(
            "omnigent", "available", NOW,
            inventory=("hosts", "harnesses", "sessions"),
        )

    def list_hosts(self):
        return [RuntimeHostView(
            "omnigent", "host_core", "core", "online", True, None,
            ("h_codex", "h_claude_native", "h_claude_sdk"), NOW,
        )]

    def list_harnesses(self, host_ref=None):
        return [
            RuntimeHarnessView(
                "omnigent", "h_codex", "codex", None, "cli-subprocess",
                None, None, None, True, None, NOW,
            ),
            RuntimeHarnessView(
                "omnigent", "h_claude_native", "claude-native", None, "cli-subprocess",
                None, None, None, True, None, NOW,
            ),
            RuntimeHarnessView(
                "omnigent", "h_claude_sdk", "claude-sdk", None, "in-process",
                None, None, None, True, None, NOW,
            ),
        ]

    def list_sessions(self, query):
        return ([
            RuntimeSessionView(
                "omnigent", "sess_managed", "private title", "completed",
                "agent", "Codex", "codex", "host_core", None, None, True,
                False, None, "sess_managed", None, 0, 1, 2, NOW,
            ),
            RuntimeSessionView(
                "omnigent", "sess_adhoc", "private title", "idle",
                "agent", "Codex", "codex", "host_core", None, None, True,
                False, None, "sess_adhoc", None, 0, 1, 2, NOW,
            ),
            RuntimeSessionView(
                "omnigent", "sess_claude_sdk", "private claude title", "running",
                "agent", "Claude", "claude-sdk", "host_core", None, None, True,
                False, None, "sess_claude_sdk", None, 0, 1, 2, NOW,
            ),
        ], None)


class UnavailableProvider(Provider):
    def capabilities(self):
        raise RuntimeProviderUnavailable("runtime is down")


class PaginatedProvider(Provider):
    def __init__(self):
        self.calls = 0

    def list_sessions(self, query):
        rows, _cursor = super().list_sessions(query)
        self.calls += 1
        return rows, f"page-{self.calls}"


def _runtime_repository(path: Path) -> ObjectDbRuntimeRepository:
    repository = ObjectDbRuntimeRepository(path)
    if repository.host_link("principal://founder", "omnigent", "host_core") is None:
        repository.put_host_link(RuntimeHostLink(
            owner_ref="principal://founder", provider_host_ref="host_core",
            machine_ref="machine://core-host", paired_by="principal://founder",
            created_at=NOW,
        ))
    if repository.binding_by_idempotency("principal://founder", "intent-1") is None:
        repository.put_binding(ManagedSessionBinding(
            binding_id="rtb_" + "a" * 32, owner_ref="principal://founder",
            provider_session_ref="sess_managed", origin="automated",
            project_ref="project://alpha", workitem_ref="workitem://alpha/wi-1",
            card_ref="card://alpha/1", role_ref="agent://dev", executor_kind="codex",
            idempotency_key="intent-1", created_at=NOW,
        ))
    return repository


def _application(path: Path, provider, source: str) -> ActivityApplication:
    activity = ObjectDbActivityRepository(path)
    runtime = _runtime_repository(path)
    projection = RuntimeActivityProjection(
        provider, runtime, owner_ref=lambda: "principal://founder", clock=lambda: NOW,
    )
    return ActivityApplication(
        activity, Policy(), actor=lambda: ActivityActor("founder"), clock=lambda: NOW,
        panorama_facts={
            "seats": [
                {"hand_ref": "hand://codex-core", "machine_ref": "machine://core-host",
                 "engine": "codex", "title": "Core Codex"},
                {"hand_ref": "hand://remote", "machine_ref": "machine://remote",
                 "engine": "codex", "title": "Remote"},
            ],
            "work": [], "roles": {"dev": ["codex"]},
        },
        runtime_projection=projection, inventory_source=source,
    )


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-runtime-activity-") as directory:
        path = Path(directory) / "object.sqlite3"
        activity = ObjectDbActivityRepository(path)
        beat(activity, "legacy:linked", at=NOW, executor="codex", hand_ref="hand://codex-core",
             machine_ref="machine://core-host", projects=["alpha"], capacity=4, health="ok")
        beat(activity, "legacy:remote", at=NOW, executor="codex", hand_ref="hand://remote",
             machine_ref="machine://remote", projects=["alpha"], capacity=1, health="ok")

        app = _application(path, Provider(), "omnigent")
        try:
            app.beat(
                "legacy:linked", executor="codex", machine_ref="machine://core-host",
            )
        except ValueError as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("linked Host accepted a duplicate Activity heartbeat")
        try:
            app.scan("core-host", [], machine_ref="machine://core-host")
        except ValueError as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("linked Host accepted a duplicate Activity scanner write")
        presence = app.query(view="presence")["presence"]
        assert not any(row["node_id"] == "legacy:linked" for row in presence)
        runtime = next(row for row in presence if row["machine_ref"] == "machine://core-host")
        assert runtime["source"] == "omnigent" and runtime["availability"] == "available"
        claude_rows = [row for row in presence if row["machine_ref"] == "machine://core-host"
                       and row["executor"] == "claude-code"]
        assert len(claude_rows) == 2
        assert sum(row["active"] for row in claude_rows) == 1, (
            "one claude-sdk Session must not be counted again on claude-native"
        )
        assert any(row["node_id"] == "legacy:remote" and row["source"] == "legacy-probe"
                   for row in presence)
        panorama = app.query(view="panorama")
        core = next(row for row in panorama["seats"] if row["title"] == "Core Codex")
        assert core["source"] == "omnigent"
        assert core["doing"][0]["card_ref"] == "card://alpha/1"
        assert core["doing"][0]["placements"] == ["codex"]
        candidates = app.query(view="candidates")["candidates"]
        assert any(row.get("provider_session_ref") == "sess_adhoc" for row in candidates)
        assert not any(row.get("provider_session_ref") == "sess_managed" for row in candidates)
        assert "private title" not in str(candidates)

        shadow = _application(path, Provider(), "shadow").query(view="presence")
        assert any(row["node_id"] == "legacy:linked" for row in shadow["presence"])
        assert shadow["runtime_shadow"]["source"] == "shadow"

        unavailable = _application(path, UnavailableProvider(), "omnigent")
        projected = unavailable.query(view="presence")
        unknown = next(row for row in projected["presence"]
                       if row["machine_ref"] == "machine://core-host")
        assert unknown["known"] is False and unknown["freshness"] == "unknown"
        assert unknown["availability"] == "unavailable"
        schedulable = unavailable.schedulable()
        assert [row["node_id"] for row in schedulable] == ["legacy:remote"], (
            "linked Host must fail closed while an unlinked Host keeps explicit legacy fallback"
        )

        paginated_provider = PaginatedProvider()
        paginated = _application(path, paginated_provider, "omnigent")
        bounded = paginated.query(view="presence")
        assert paginated_provider.calls == 4
        assert bounded["availability"] == "unknown" and "four-page" in bounded["detail"]
        bounded_runtime = [
            row for row in bounded["presence"]
            if row["machine_ref"] == "machine://core-host"
        ]
        assert bounded_runtime and all(row["known"] is False for row in bounded_runtime)
        assert [row["node_id"] for row in paginated.schedulable()] == ["legacy:remote"], (
            "a truncated Runtime inventory must never expose spare linked capacity"
        )


if __name__ == "__main__":
    check()
    print("runtime Activity: linked truth partition and bounded inventory fail-closed pass")
