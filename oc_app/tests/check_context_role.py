"""Context is one small Role whose four tools operate durable storage."""

import asyncio
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from storage.api import StorageCatalog

from oc_app.capabilities.goal.context_role import GoalContextRole
from oc_app.modules.goal.application import GoalApplication
from oc_app.modules.goal.context_storage import GoalContextStorage
from oc_app.modules.goal.domain import Goal


def _goal(status: str = "active") -> Goal:
    return Goal(slug="ship-release", area="product", title="Ship release",
                why="A real release lets outside users validate the product.", horizon="2026-Q4",
                success=["Outside users install the release without live help."], status=status,
                owner_ref="principal://founder", revision=1,
                created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-context-role-") as directory:
        state = {"goal": _goal()}
        application = GoalApplication(
            SimpleNamespace(goal=lambda _key: state["goal"]),
            context_storage=GoalContextStorage(StorageCatalog(storage_root=Path(directory))),
        )
        role = GoalContextRole()
        tools = {tool.name: tool for tool in role.tools}
        assert set(tools) == {"list", "read", "write", "append"}
        assert tools["list"].read_only and tools["read"].read_only
        assert not tools["write"].read_only and not tools["append"].read_only
        for tool in tools.values():
            tool.channels = SimpleNamespace(goal_api=application)

        written = asyncio.run(tools["write"].invoke(
            "goal://ship-release", "summary.md", "Current summary.\n"))
        listing = asyncio.run(tools["list"].invoke("goal://ship-release"))
        assert [entry["name"] for entry in listing["entries"]] == ["summary.md"]
        read = asyncio.run(tools["read"].invoke(
            "goal://ship-release", written["ref"]))
        assert read["content"] == "Current summary.\n" and read["etag"] == written["etag"]
        appended = asyncio.run(tools["append"].invoke(
            "goal://ship-release", "journal.md", "Evidence arrived.", title="2026-08-26"))
        assert appended["ref"].endswith("/journal.md")
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(
                lambda index: application.append_context(
                    "goal://ship-release", destination="journal.md",
                    body=f"Concurrent entry {index}."),
                range(12),
            ))
        journal = application.read_context(
            "goal://ship-release", ref="journal.md", byte_budget=262_144)["content"]
        assert all(f"Concurrent entry {index}." in journal for index in range(12))
        for unsafe in ("../escape.md", "project://other/context/summary.md"):
            try:
                asyncio.run(tools["write"].invoke(
                    "goal://ship-release", unsafe, "should fail"))
            except (ValueError, PermissionError):
                pass
            else:
                raise AssertionError(f"unsafe context ref was accepted: {unsafe}")
        goal_root = Path(directory) / "durable/git/goals/ship-release"
        (goal_root / "linked").symlink_to(Path(directory))
        try:
            application.write_context(
                "goal://ship-release", ref="linked/escape.md", body="should fail")
        except ValueError as error:
            assert "symlink" in str(error)
        else:
            raise AssertionError("a symlinked context path was accepted")

        state["goal"] = _goal("done")
        try:
            asyncio.run(tools["write"].invoke(
                "goal://ship-release", "summary.md", "should fail", written["etag"]))
        except PermissionError:
            pass
        else:
            raise AssertionError("terminal Goal context accepted a write")

    print("oc_app Context Role: progressive list/read and storage-backed CAS writes pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
