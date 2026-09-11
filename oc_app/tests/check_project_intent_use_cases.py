"""Project Intent mutation rules before they receive a controller cutover."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.project_intent.adapters import ObjectDbProjectIntentRepository
from oc_app.modules.project_intent.application import create_node, patch_node, replace_links, transition_node


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-intent-usecases-") as directory:
        path = Path(directory) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        ObjectDbProjectRepository(path).put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product",
            "area": "product", "description": "Product.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repo = ObjectDbProjectIntentRepository(path)
        now = lambda: "2026-08-22T00:00:00Z"
        exists = lambda ref: ref == "project://one-creator"
        root = create_node(repo, project_ref="project://one-creator", kind="intent", title="Ship safely",
                           created_by_ref="principal://founder", request_id="root", now=now, project_exists=exists)
        assert root["created"] and root["entry"]["node_id"] == root["ref"].rsplit("/", 1)[1] and "ref" not in root["entry"] and create_node(repo, project_ref="project://one-creator", kind="intent", title="Ship safely",
                                                 created_by_ref="principal://founder", request_id="root", now=now,
                                                 project_exists=exists)["deduped"]
        child = create_node(repo, project_ref="project://one-creator", kind="intent", title="Verify release",
                            created_by_ref="principal://founder", request_id="child", now=now, project_exists=exists)
        linked = replace_links(repo, node_ref=root["ref"], expected_revision=1, now=now, refined_by=[child["ref"]])
        assert linked["entry"]["revision"] == 2
        accepted = transition_node(repo, node_ref=root["ref"], to="accepted", expected_revision=2, now=now)
        assert accepted["entry"]["state"] == "accepted"
        try:
            patch_node(repo, node_ref=root["ref"], expected_revision=3, now=now, title="rewrite")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted semantic rewrite was accepted")
        replacement = create_node(repo, project_ref="project://one-creator", kind="intent", title="Ship verified",
                                  created_by_ref="principal://founder", request_id="replacement", now=now, project_exists=exists)
        replace_links(repo, node_ref=replacement["ref"], expected_revision=1, now=now, supersedes=[root["ref"]])
        transition_node(repo, node_ref=replacement["ref"], to="accepted", expected_revision=2, now=now)
        superseded = transition_node(repo, node_ref=root["ref"], to="superseded", replacement_ref=replacement["ref"],
                                     expected_revision=3, now=now)
        assert superseded["state"] == "superseded"
    print("oc_app Project Intent: identity, ordinal, links, CAS, and lifecycle use cases pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
