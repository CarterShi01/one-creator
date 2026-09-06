#!/usr/bin/env python3
"""Self-test the conflict-closed Context storage migration."""

from __future__ import annotations

import tempfile
from pathlib import Path

from migrate_context_storage import apply, plan


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-context-migration-") as temporary:
        root = Path(temporary)
        old_desk = root / "durable/desks/founder"
        old_docs = root / "durable/git/projects/demo/docs/design"
        old_desk.mkdir(parents=True)
        old_docs.mkdir(parents=True)
        (old_desk / "note.md").write_text("private\n", encoding="utf-8")
        (old_docs / "system.md").write_text("design\n", encoding="utf-8")

        preview = plan(root, "founder")
        assert preview["counts"] == {"copy": 2, "already-identical": 0, "conflict": 0}
        applied = apply(preview)
        assert applied["copied"] == 2
        assert (root / "durable/git/desk/note.md").read_text() == "private\n"
        target = root / "durable/git/desk/projects/demo/documents/design/system.md"
        assert target.read_text() == "design\n"

        again = plan(root, "founder")
        assert again["counts"] == {"copy": 0, "already-identical": 2, "conflict": 0}
        target.write_text("newer\n", encoding="utf-8")
        conflict = plan(root, "founder")
        assert conflict["counts"]["conflict"] == 1
        try:
            apply(conflict)
        except RuntimeError as error:
            assert "conflicts" in str(error)
        else:
            raise AssertionError("conflicting migration must fail closed")
    print("context storage migration selftest: PASS")


if __name__ == "__main__":
    main()
