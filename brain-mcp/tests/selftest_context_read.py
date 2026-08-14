#!/usr/bin/env python3
"""Offline scope, path, budget, and Artifact body tests for context_read."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
import context_reader  # noqa: E402
from context_reader import ContextReader, ContextReadError  # noqa: E402


def _boom():
    raise RuntimeError("carrier registry missing")


class WorkItems:
    def get_by_id(self, workitem_id):
        if workitem_id != "wi_public_1":
            raise KeyError(workitem_id)
        return {
            "id": workitem_id,
            "project_ref": "project://public",
            "status": "accepted",
            "artifact_index_ref": "work://public/wi_public_1-change/artifact-index.yaml",
        }


class CrossProjectWorkItems(WorkItems):
    def get_by_id(self, workitem_id):
        item = super().get_by_id(workitem_id)
        item["artifact_index_ref"] = "work://private/wi_public_1-change/artifact-index.yaml"
        return item


def main():
    memory_root = tempfile.mkdtemp()
    projects_root = tempfile.mkdtemp()
    runlog_root = tempfile.mkdtemp()
    repo_root = tempfile.mkdtemp()
    old = {name: os.environ.get(name) for name in ("OC_MEMORY_ROOT", "OC_PROJECTS_ROOT",
                                                   "OC_CURATED_MEMORY_ROOT")}
    os.environ["OC_MEMORY_ROOT"] = memory_root
    os.environ["OC_CURATED_MEMORY_ROOT"] = memory_root
    os.environ["OC_PROJECTS_ROOT"] = projects_root
    try:
        os.makedirs(os.path.join(projects_root, "public"))
        os.makedirs(os.path.join(projects_root, "private"))
        with open(os.path.join(projects_root, "public", "project.yaml"), "w", encoding="utf-8") as stream:
            stream.write("slug: public\nboard: public\nlocal_workdir: %s\n" % repo_root.replace("\\", "/"))
        os.makedirs(os.path.join(memory_root, "public"))
        os.makedirs(os.path.join(memory_root, "private"))
        with open(os.path.join(memory_root, "public", "memory.md"), "w", encoding="utf-8") as stream:
            stream.write("public memory body")
        with open(os.path.join(memory_root, "private", "memory.md"), "w", encoding="utf-8") as stream:
            stream.write("private memory body")
        os.makedirs(os.path.join(runlog_root, "public"))
        with open(os.path.join(runlog_root, "public", "run-1.md"), "w", encoding="utf-8") as stream:
            stream.write("runlog body")
        with open(os.path.join(repo_root, "evidence.txt"), "w", encoding="utf-8") as stream:
            stream.write("repo artifact body")
        index_dir = os.path.join(memory_root, "public", "wi_public_1-change")
        os.makedirs(index_dir)
        with open(os.path.join(index_dir, "artifact-index.yaml"), "w", encoding="utf-8") as stream:
            stream.write(
                "schema_version: 1\n"
                "workitem_ref: workitem://public/wi_public_1\n"
                "artifacts:\n"
                "  - artifact_id: report\n"
                "    title: Report\n"
                "    producer_card_ref: kanban://public/wi_public_1-change/41\n"
                "    producer_role_ref: agent://dev\n"
                "    refs:\n"
                "      - repo://public/evidence.txt\n"
                "      - https://example.invalid/external\n"
                "      - records://run:public:41\n"
                "    summary: accepted artifact\n"
                "    verified_by_refs: [repo://public/evidence.txt]\n")

        declarations = {
            "public": {"exposure": "public"},
            "private": {"exposure": "private"},
        }
        reader = ContextReader("founder", "cockpit", workitems=WorkItems(), declarations=declarations,
                               runlog_root=runlog_root, repo_root=repo_root)
        founder = reader.read([
            "runlog://public/run-1", "artifact://wi_public_1/report",
        ], audience="founder", byte_budget=2000)
        assert founder["ok"] and len(founder["items"]) == 2
        assert founder["items"][0]["content"] == "runlog body"
        artifact = founder["items"][1]
        assert "repo artifact body" in str(artifact["parts"])
        assert artifact["unresolved_ref_count"] == 1
        assert "https://example.invalid/external" in str(artifact)
        assert artifact["workitem_ref"] == "workitem://public/wi_public_1"
        assert artifact["content_type"] == "application/vnd.one-creator.artifact+json"

        # Memory is now an owner Authority surface, not a Context public ref.
        # Context keeps only the four compatibility schemes pinned below.
        memory_owned = reader.read(["memory://project/public"], audience="founder",
                                   byte_budget=2000)
        assert memory_owned["items"][0]["error"] == "not_found"
        partner = reader.read([
            "runlog://public/run-1", "memory://project/private", "artifact://wi_public_1/report",
        ], audience="partner", allowed_project_refs=["project://public", "project://private"],
            byte_budget=2000)
        assert partner["items"][0]["content"] == "runlog body"
        assert partner["items"][1]["error"] == "not_found"
        assert partner["items"][2]["project_ref"] == "project://public"
        legacy = reader.read(["artifact://task-1/report"], audience="founder", byte_budget=2000)
        assert legacy["items"][0]["error"] == "not_found"
        cross_reader = ContextReader("founder", "cockpit", workitems=CrossProjectWorkItems(),
                         declarations=declarations, runlog_root=runlog_root, repo_root=repo_root)
        cross = cross_reader.read(["artifact://wi_public_1/report"], audience="founder", byte_budget=2000)
        assert cross["items"][0]["error"] == "not_found"

        hidden = reader.read(["runlog://public/run-1"], audience="partner",
                             allowed_project_refs=[], byte_budget=100)
        assert hidden["items"][0]["error"] == "not_found"
        traversal = reader.read(["runlog://public/../private/run"], audience="founder", byte_budget=100)
        assert traversal["items"][0]["error"] == "not_found"
        truncated = reader.read(["runlog://public/run-1"], audience="founder", byte_budget=6)
        assert truncated["items"][0]["truncated"] is True and truncated["bytes"] <= 6
        source = open(context_reader.__file__, encoding="utf-8").read()
        assert "task_runtime" not in source and "EXTENSION_URI" not in source
        print("PASS context_read owner boundary/runlog/WorkItem Artifact scope and budgets")

        # -- the scheme whitelist comes from the Context carrier registry, never from an if/elif
        #    in this file -------------------------------------------------------------
        live = context_reader.registry_schemes()
        assert live == {"runlog", "artifact", "repo", "work"}, live
        assert "catalog" not in live, "read_scheme:null 的承载不该出现在白名单里"
        assert reader.carrier_schemes() == live, "默认构造应直接消费真实注册表"

        # repo:// is promoted to a first-class ref (the records carrier's read path), reusing the
        # same visibility and traversal protection
        repo_ok = reader.read(["repo://public/evidence.txt"], audience="founder", byte_budget=2000)
        assert repo_ok["items"][0]["content"] == "repo artifact body"
        assert repo_ok["items"][0]["project_ref"] == "project://public"
        repo_hidden = reader.read(["repo://public/evidence.txt"], audience="partner",
                                  allowed_project_refs=[], byte_budget=2000)
        assert repo_hidden["items"][0]["error"] == "not_found", "看不见的项目不得经 repo:// 泄漏"
        repo_escape = reader.read(["repo://public/../escape.txt"], audience="founder", byte_budget=2000)
        assert repo_escape["items"][0]["error"] == "not_found", "路径穿越必须挡住"

        # an unregistered scheme -> not_found (identical in appearance to "doesn't exist" / "no
        # permission," so existence is never leaked)
        unknown = reader.read(["catalog://core", "nope://x"], audience="founder", byte_budget=500)
        assert [item["error"] for item in unknown["items"]] == ["not_found", "not_found"]

        # registered but not yet implemented by this reader (a carrier still `status: planned`)
        # -> also not_found, never a crash
        declared_only = ContextReader("founder", "cockpit", workitems=WorkItems(), declarations=declarations,
                                      runlog_root=runlog_root, repo_root=repo_root,
                                      carrier_schemes={"runlog", "someday"})
        planned = declared_only.read(["someday://x", "runlog://public/run-1"],
                                     audience="founder", byte_budget=500)
        assert planned["items"][0]["error"] == "not_found"
        assert planned["items"][1]["content"] == "runlog body"

        # the declaration view itself being unreachable is a deployment fault and must raise
        # loudly, never silently degrade into "everything is not_found"
        original = _repo.context_api
        _repo.context_api = _boom
        try:
            broken = ContextReader("founder", "cockpit", workitems=WorkItems(), declarations=declarations,
                                   runlog_root=runlog_root, repo_root=repo_root)
            try:
                broken.read(["runlog://public/run-1"], audience="founder", byte_budget=500)
            except ContextReadError as error:
                assert "carrier declarations unavailable" in str(error), error
            else:
                raise AssertionError("声明视图不可达时必须抛 ContextReadError,不得静默降级")
        finally:
            _repo.context_api = original
        print("PASS context_read carrier declarations drive the scheme whitelist")
    finally:
        for name, value in old.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for root in (memory_root, projects_root, runlog_root, repo_root):
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
