"""Exercise Activity's public Contexture write controllers against Object DB."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import Refused, SystemAPI
from mcp.server.mcpserver.exceptions import ToolError
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.activity import ActivityRole


NOW = "2026-08-22T08:00:00Z"


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-activity-domain-") as directory:
        path = Path(directory) / "oc.db"
        compiled = compile_parts(
            name="activity-domain", roots=(ActivityRole,),
            channels=OneCreatorChannels(
                activity_db_path=path, activity_clock=lambda: NOW,
                principal="activity-probe",
                activity_panorama_facts=lambda: {
                    "seats": [{"hand_ref": "hand://core", "machine_ref": "machine://host", "title": "Core"}],
                    "work": [{"node_id": "host:automatic", "role": "builder", "project": "alpha"}],
                    "roles": {"builder": ["automatic"]},
                },
            ),
        )
        api = SystemAPI(compiled.disclosure)
        node = await api.invoke("activity/activity-beat", {
            "node_id": "host:automatic", "kind": "automatic", "driver": "omnigent",
            "hand_ref": "hand://core", "projects": ["alpha", "alpha"], "capacity": 2, "active": 1, "health": "ok",
        })
        assert node["last_seen"] == NOW and node["projects"] == ["alpha"]
        machine = await api.invoke("activity/activity-scan", {
            "machine": "host", "machine_ref": "machine://host", "sightings": [{
                "session_id": "s1", "engine": "codex", "cwd": "/work/a", "repo_root": "/work/a",
                "first_at": "2026-08-22T07:00:00Z", "last_at": "2026-08-22T07:59:00Z",
                "turns": 2, "size_bytes": 12,
            }],
        })
        assert machine["scanned_at"] == NOW and machine["sightings"][0]["session_id"] == "s1"
        dismissed = await api.invoke("activity/activity-dismiss", {
            "machine": "host", "entries": [{"repo_root": "/other", "reason": "not ours"}],
        })
        assert dismissed["dismissals"] == [{"repo_root": "/other", "reason": "not ours", "at": NOW}]
        presence = await api.invoke_read_only("activity/activity-query", {"view": "presence", "kind": "automatic"})
        assert presence["presence"][0]["node_id"] == "host:automatic"
        panorama = await api.invoke_read_only("activity/activity-query", {"view": "panorama"})
        assert panorama["seats"][0]["doing"][0]["placements"] == ["automatic"]
        try:
            await api.invoke_read_only("activity/activity-beat", {"node_id": "host:automatic"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted an Activity write")
        unbound = compile_parts(
            name="activity-panorama-unbound", roots=(ActivityRole,),
            channels=OneCreatorChannels(activity_db_path=path, activity_clock=lambda: NOW,
                                       principal="activity-probe"),
        )
        try:
            await SystemAPI(unbound.disclosure).invoke_read_only("activity/activity-query", {"view": "panorama"})
        except ToolError as error:
            assert "activity_panorama_facts" in str(error)
        else:
            raise AssertionError("Activity panorama accepted an unbound host-facts port")


def main() -> int:
    asyncio.run(check())
    print("oc_app Activity: Contexture write controllers and server clock pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
