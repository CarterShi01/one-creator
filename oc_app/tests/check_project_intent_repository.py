"""Project Intent Object DB row mapping and CAS check."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.project_intent.adapters import ObjectDbProjectIntentRepository
from oc_app.modules.project_intent.domain import IntentNode, make_ref


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-intent-repo-") as directory:
        path = Path(directory) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        projects = ObjectDbProjectRepository(path)
        projects.put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "description": "A product for creating and operating projects.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repo = ObjectDbProjectIntentRepository(path)
        ref = make_ref("one-creator", "I-ABCDEF123456")
        node = IntentNode(ref=ref, node_id="I-ABCDEF123456", project_ref="project://one-creator", kind="intent", title="Ship",
                          refinement_mode="all", created_by_ref="principal://founder", created_at="t", updated_at="t", revision=1)
        assert repo.put(node, expected_revision=None)
        assert repo.node(ref).title == "Ship" and len(repo.nodes("one-creator")) == 1
        changed = node.model_copy(update={"title": "Ship safely", "revision": 2, "updated_at": "u"})
        assert not repo.put(changed, expected_revision=1)
    print("oc_app Project Intent repository: Object DB mapping and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
