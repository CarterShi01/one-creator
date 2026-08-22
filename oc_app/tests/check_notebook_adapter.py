"""Notebook external-truth adapter contract."""

import tempfile
from pathlib import Path

from oc_app.domains.notebook.infrastructure import MarkdownGitNotebook


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-notebook-") as directory:
        root = Path(directory); (root / "ideas").mkdir(); (root / "ideas" / "one.md").write_text("# One\nneedle\n", encoding="utf-8")
        adapter = MarkdownGitNotebook(str(root))
        assert adapter.list_metadata()["count"] == 1 and adapter.search("needle")[0]["path"] == "ideas/one.md"
        assert adapter.read("ideas/one.md", byte_budget=2)["truncated"]
        captured = adapter.capture(note_kind="deposit", body="a durable note", source_ref="goal://ship", inbox_scope="project")
        assert captured["path"].startswith("inbox/project/")
    print("oc_app Notebook: safe Markdown/Git adapter reads and capture pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
