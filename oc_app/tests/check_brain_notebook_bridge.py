"""Brain's default notebook resource route uses the migrated oc_app adapter."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path


class FakeMcp:
    def __init__(self) -> None:
        self.resources = {}

    def resource(self, uri: str):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import notebook_tools
    import notebook_resources_api

    original = os.environ.get("OC_NOTEBOOK_DIR")
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-notebook-") as directory:
        root = Path(directory)
        (root / "notes").mkdir()
        (root / "notes" / "migration.md").write_text("new notebook resource", encoding="utf-8")
        os.environ["OC_NOTEBOOK_DIR"] = str(root)
        mcp = FakeMcp()
        result = notebook_resources_api.register(mcp, io=direct_io, principal="founder", role="cockpit", cockpit_principals={"founder"})
        body = asyncio.run(mcp.resources["notebook://{path}"]("notes/migration.md"))
        assert body == "new notebook resource" and result["templates"] == 1
        # The tool facade has a distinct legacy wire shape from the Resource:
        # this proves Cockpit's recall/capture route is now backed by the same
        # oc_app repository and use cases without changing its public fields.
        listed = notebook_tools.list_()
        assert listed == {"count": 1, "files": ["notes/migration.md"], "truncated": False}
        searched = notebook_tools.search("new notebook")
        assert searched["query"] == "new notebook" and searched["count"] == 1
        assert searched["hits"][0]["file"] == "notes/migration.md"
        read = notebook_tools.read("notes/migration.md", limit=3)
        assert read == {"file": "notes/migration.md", "content": "new\n…(truncated)",
                        "truncated": True, "bytes": len("new notebook resource".encode("utf-8"))}
        captured = notebook_tools.capture(body="bridge capture", author="founder")
        assert captured["ok"] is True and captured["relpath"].startswith("inbox/")
    if original is None:
        os.environ.pop("OC_NOTEBOOK_DIR", None)
    else:
        os.environ["OC_NOTEBOOK_DIR"] = original
    print("oc_app Brain Notebook bridge: default resource read contract passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
