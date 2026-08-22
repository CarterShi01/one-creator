"""Brain's read-only Activity route uses the oc_app repository and projections."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository
from oc_app.domains.activity.use_cases import beat, scan


class FakeMcp:
    def __init__(self) -> None:
        self.tools = {}

    def tool(self):
        def decorate(function):
            self.tools[function.__name__] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import activity_api
    import activity_runtime
    import oc_app_bridge
    import principal_ctx
    from adapters import activity_panorama

    activity_runtime.configure(query=oc_app_bridge.activity_query,
                               schedulable=oc_app_bridge.activity_schedulable,
                               beat_port=oc_app_bridge.activity_beat)

    previous_root = os.environ.get("OC_STORAGE_ROOT")
    previous_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-activity-") as directory:
        os.environ["OC_STORAGE_ROOT"] = directory
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(Path(directory) / "mutations.jsonl")
        repository = ObjectDbActivityRepository(owner_ref="founder")
        stamp = "2026-08-22T08:00:00Z"
        beat(repository, "core-host:runner", at=stamp, kind="runner", capacity=1, health="ok")
        scan(repository, "core-host", at=stamp, machine_ref="machine://core-host", sightings=[], policy_document={"presence": {"runner_seconds": 90, "interactive_seconds": 90}, "scan": {"retention_days": 14, "ignore_path_globs": []}, "candidates": {"window_days": 7, "min_turns": 1, "max_open": 20}})
        token = principal_ctx.set_current("founder")
        try:
            result = oc_app_bridge.activity_query(view="presence")
            # The Cockpit snapshot's panorama adapter must use the same bridge
            # rather than resurrecting ActivityManager behind the MCP cutover.
            legacy_manager = activity_panorama._repo.activity_manager
            activity_panorama._repo.activity_manager = lambda: (_ for _ in ()).throw(
                AssertionError("legacy ActivityManager must not serve Cockpit panorama"))
            try:
                cockpit_panorama = activity_panorama.panorama("founder")
            finally:
                activity_panorama._repo.activity_manager = legacy_manager
            expected_panorama = oc_app_bridge.activity_query(view="panorama")
            # Legacy Runner clients retain the old operation name for one
            # release, but its Activity write must use the same bridge.
            original_compatibility_beat = oc_app_bridge.activity_beat
            compatibility_calls = []
            def observed_compatibility_beat(*args, **kwargs):
                compatibility_calls.append((args, kwargs))
                return original_compatibility_beat(*args, **kwargs)
            oc_app_bridge.activity_beat = observed_compatibility_beat
            activity_runtime.configure(beat_port=observed_compatibility_beat)
            try:
                compatibility_beat = activity_runtime.heartbeat(
                    owner="founder", runner_id="compat:runner",
                )
            finally:
                oc_app_bridge.activity_beat = original_compatibility_beat
                activity_runtime.configure(beat_port=original_compatibility_beat)
            mcp = FakeMcp()
            registered = activity_api.register(mcp, io=direct_io, tools={"activity_query"})
            exposed = asyncio.run(mcp.tools["activity_query"](view="presence"))
            writes = FakeMcp()
            write_registered = activity_api.register(
                writes, io=direct_io,
                tools={"activity_beat", "activity_scan", "activity_dismiss"},
            )
            written_node = asyncio.run(writes.tools["activity_beat"](
                "host:interactive", kind="interactive", driver="codex", health="ok",
            ))
            written_machine = asyncio.run(writes.tools["activity_scan"](
                "writer-host", machine_ref="machine://writer-host", sightings=[],
            ))
            dismissed = asyncio.run(writes.tools["activity_dismiss"](
                "writer-host", [{"repo_root": "/tmp/not-a-project", "reason": "fixture"}],
            ))
        finally:
            principal_ctx.reset(token)
        result_presence = {row["node_id"]: row for row in result["presence"]}
        exposed_presence = {row["node_id"]: row for row in exposed["presence"]}
        assert result_presence["core-host:runner"]["known"] is True
        assert exposed_presence["core-host:runner"]["known"] is True
        cockpit_node_ids = [row["node_id"] for row in cockpit_panorama["seats"]]
        expected_node_ids = [row["node_id"] for row in expected_panorama["seats"]]
        assert cockpit_node_ids == expected_node_ids
        assert "core-host:runner" in cockpit_node_ids
        assert compatibility_beat["ok"] is True
        assert compatibility_calls[0][0] == ("compat:runner",)
        assert registered == {"activity_query"}
        assert write_registered == {"activity_beat", "activity_scan", "activity_dismiss"}
        assert written_node["node_id"] == "host:interactive"
        assert written_machine["machine"] == "writer-host"
        assert dismissed["dismissals"][0]["repo_root"] == "/tmp/not-a-project"
        assert "activity_beat" in Path(os.environ["OC_MUTATION_AUDIT_LOG"]).read_text(encoding="utf-8")
    if previous_root is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = previous_root
    if previous_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = previous_audit
    print("oc_app Brain Activity bridge: read query and selective registration pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
