"""Notebook Controller contract with an explicitly injected Vault."""

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.notebook import NotebookRole
from oc_app.modules.notebook.adapters import MarkdownGitNotebook
from oc_app.modules.notebook.application import NotebookApplication


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-notebook-domain-") as directory:
        root = Path(directory); (root / "notes").mkdir(); (root / "notes" / "one.md").write_text("needle", encoding="utf-8")
        from storage import FileStore
        FileStore(root).initialize()  # fixture's explicit writer lifecycle
        channels = OneCreatorChannels(storage_root=root / "storage")
        channels.notebook_api = NotebookApplication(MarkdownGitNotebook(str(root)))
        api = SystemAPI(compile_parts(name="notebook-domain", roots=(NotebookRole,), channels=channels).disclosure)
        listed = await api.invoke_read_only("notebook/list-metadata", {})
        assert listed["count"] == 1 and (await api.invoke_read_only("notebook/search", {"query": "needle"}))["hits"]
        assert (await api.invoke_read_only("notebook/read", {"ref": listed["entries"][0]["ref"]}))["body"] == "needle"
        created = await api.invoke("notebook/create", {
            "path": "knowledge/new.md", "body": "# New\n\nA [[link]].\n",
        })
        edited = await api.invoke("notebook/edit", {
            "ref": created["ref"], "old_text": "A [[link]].",
            "new_text": "A [[better link]].", "expected_mtime_ns": created["mtime_ns"],
        })
        moved = await api.invoke("notebook/move", {
            "ref": edited["ref"], "destination": "growth/new.md",
            "expected_mtime_ns": edited["mtime_ns"],
        })
        removed = await api.invoke("notebook/delete", {
            "ref": moved["ref"], "confirm_ref": moved["ref"],
            "expected_mtime_ns": moved["mtime_ns"],
        })
        assert removed["recoverable"] and not (root / "growth/new.md").exists()
        captured = await api.invoke("notebook/capture", {
            "note_kind": "deposit", "body": "durable", "title": "A title",
            "source_ref": "project://ship", "author": "founder", "inbox_scope": "project",
            "origin": "cockpit", "context_view": "project", "context_selection": "ship",
        })
        body = (root / captured["path"]).read_text(encoding="utf-8")
        assert "author: \"founder\"" in body and "context: { view: \"project\", selection: \"ship\" }" in body


def main() -> int:
    asyncio.run(check()); print("oc_app Notebook: Contexture read and capture controllers pass"); return 0


if __name__ == "__main__": raise SystemExit(main())
