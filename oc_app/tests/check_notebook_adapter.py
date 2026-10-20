"""Notebook external-truth adapter contract."""

import tempfile
from pathlib import Path

from oc_app.modules.notebook.adapters import MarkdownGitNotebook


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-notebook-") as directory:
        root = Path(directory); (root / "ideas").mkdir(); (root / "ideas" / "one.md").write_text("# One\nneedle\n", encoding="utf-8")
        from storage import FileStore
        FileStore(root).initialize()  # explicit fixture writer lifecycle before reads
        adapter = MarkdownGitNotebook(str(root))
        assert adapter.list_metadata()["count"] == 1 and adapter.search("needle")[0]["path"] == "ideas/one.md"
        assert adapter.read("ideas/one.md", byte_budget=2)["truncated"]
        original = adapter.read("ideas/one.md")
        edited = adapter.edit(
            "ideas/one.md", "needle", "[[linked idea]]",
            expected_mtime_ns=original["mtime_ns"],
        )
        assert "[[linked idea]]" in adapter.read("ideas/one.md")["body"]
        try:
            adapter.edit("ideas/one.md", "linked", "stale", expected_mtime_ns=original["mtime_ns"])
        except RuntimeError:
            pass
        else:
            raise AssertionError("stale Notebook edit was accepted")
        created = adapter.create("knowledge/new.md", "---\ntags: [idea]\n---\n\n# New\n")
        moved = adapter.move(
            created["path"], "growth/new.md", expected_mtime_ns=created["mtime_ns"],
        )
        assert moved["previous_ref"] == created["ref"]
        removed = adapter.delete("growth/new.md", expected_mtime_ns=moved["mtime_ns"])
        assert removed["recoverable"] and (root / removed["trash_path"]).is_file()
        assert all(row["path"] != "growth/new.md" for row in adapter.list_metadata()["entries"])
        captured = adapter.capture(note_kind="deposit", body="a durable note", source_ref="project://ship", inbox_scope="project")
        assert captured["path"].startswith("inbox/project/")
    print("oc_app Notebook: safe Markdown/Git adapter reads and capture pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
