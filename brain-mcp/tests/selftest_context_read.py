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
from context_reader import ContextReader  # noqa: E402
from task_store import EXTENSION_URI  # noqa: E402


class Scope:
    visible_project_refs = frozenset({"project://public", "project://private"})


class Runtime:
    scope = Scope()

    def get(self, task_id, include_artifacts=False):
        if task_id != "task-1" or not include_artifacts:
            raise KeyError(task_id)
        return {
            "id": task_id,
            "metadata": {EXTENSION_URI: {"projectRef": "project://public"}},
            "artifacts": [{
                "artifactId": "report",
                "name": "Report",
                "parts": [
                    {"text": "inline artifact body"},
                    {"url": "repo://public/evidence.txt"},
                    {"url": "https://example.invalid/external"},
                ],
            }],
        }


def main():
    memory_root = tempfile.mkdtemp()
    projects_root = tempfile.mkdtemp()
    runlog_root = tempfile.mkdtemp()
    repo_root = tempfile.mkdtemp()
    old = {name: os.environ.get(name) for name in ("OC_MEMORY_ROOT", "OC_PROJECTS_ROOT")}
    os.environ["OC_MEMORY_ROOT"] = memory_root
    os.environ["OC_PROJECTS_ROOT"] = projects_root
    try:
        os.makedirs(os.path.join(projects_root, "public"))
        os.makedirs(os.path.join(projects_root, "private"))
        with open(os.path.join(projects_root, "public", "project.yaml"), "w", encoding="utf-8") as stream:
            stream.write("slug: public\nboard: public\nlocal_workdir: %s\n" % repo_root.replace("\\", "/"))
        with open(os.path.join(projects_root, "public", "memory.md"), "w", encoding="utf-8") as stream:
            stream.write("public memory body")
        with open(os.path.join(projects_root, "private", "memory.md"), "w", encoding="utf-8") as stream:
            stream.write("private memory body")
        os.makedirs(os.path.join(runlog_root, "public"))
        with open(os.path.join(runlog_root, "public", "run-1.md"), "w", encoding="utf-8") as stream:
            stream.write("runlog body")
        with open(os.path.join(repo_root, "evidence.txt"), "w", encoding="utf-8") as stream:
            stream.write("repo artifact body")

        declarations = {
            "public": {"exposure": "public"},
            "private": {"exposure": "private"},
        }
        reader = ContextReader("founder", "cockpit", runtime=Runtime(), declarations=declarations,
                               runlog_root=runlog_root, repo_root=repo_root)
        founder = reader.read([
            "memory://project/public", "runlog://public/run-1", "artifact://task-1/report",
        ], audience="founder", byte_budget=2000)
        assert founder["ok"] and len(founder["items"]) == 3
        assert founder["items"][0]["content"] == "public memory body"
        assert founder["items"][1]["content"] == "runlog body"
        artifact = founder["items"][2]
        assert "inline artifact body" in str(artifact["parts"])
        assert "repo artifact body" in str(artifact["parts"])
        assert artifact["unresolved_ref_count"] == 1
        assert "https://example.invalid/external" not in str(artifact)

        partner = reader.read([
            "memory://project/public", "memory://project/private", "artifact://task-1/report",
        ], audience="partner", allowed_project_refs=["project://public", "project://private"],
            byte_budget=2000)
        assert partner["items"][0]["content"] == "public memory body"
        assert partner["items"][1]["error"] == "not_found"
        assert partner["items"][2]["project_ref"] == "project://public"

        hidden = reader.read(["memory://project/public"], audience="partner",
                             allowed_project_refs=[], byte_budget=100)
        assert hidden["items"][0]["error"] == "not_found"
        traversal = reader.read(["runlog://public/../private/run"], audience="founder", byte_budget=100)
        assert traversal["items"][0]["error"] == "not_found"
        truncated = reader.read(["memory://project/public"], audience="founder", byte_budget=6)
        assert truncated["items"][0]["truncated"] is True and truncated["bytes"] <= 6
        print("PASS context_read memory/runlog/artifact scope and budgets")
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
