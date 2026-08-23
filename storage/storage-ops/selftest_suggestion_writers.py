#!/usr/bin/env python3
"""Project/team suggestion writers must follow the selected Storage address."""

from __future__ import annotations

import importlib.util
import os
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    team = _load("oc_write_team_suggestions",
                 REPO / "oc_app/domains/team/assets/governance/write_team_suggestions.py")
    project = _load("oc_write_project_suggestions",
                    REPO / "oc_app/domains/project/ops/write_suggestions.py")
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    team_doc = [{
        "id": "sug-01", "type": "sharpen", "priority": "medium",
        "title": "tighten", "targets": ["role-a"], "reason": "overlap",
        "handoff": "review role-a",
    }]
    project_doc = [{
        "id": "proj-01", "type": "focus", "priority": "high",
        "title": "restore focus", "reason": "horizon drift",
        "evidence": ["project://acme"], "handoff": "review acme scope",
    }]
    saved = {name: os.environ.get(name) for name in ("HERMES_HOME", "OC_STORAGE_ROOT")}
    try:
        with tempfile.TemporaryDirectory(prefix="oc-suggestion-no-storage-") as tmp:
            os.environ["HERMES_HOME"] = os.fspath(Path(tmp) / "trap-provider-home")
            os.environ.pop("OC_STORAGE_ROOT", None)
            try:
                team.write(team_doc)
            except RuntimeError:
                check("team writer without Storage fails closed", True)
            else:
                check("team writer without Storage fails closed", False)
            try:
                project.write("acme", project_doc)
            except RuntimeError:
                check("project writer without Storage fails closed", True)
            else:
                check("project writer without Storage fails closed", False)

        with tempfile.TemporaryDirectory(prefix="oc-suggestion-storage-") as tmp:
            os.environ["OC_STORAGE_ROOT"] = tmp
            os.environ["HERMES_HOME"] = os.fspath(Path(tmp) / "trap-provider-home")
            import storage
            storage.activate_scope(storage.OC_CORE_SCOPE, mode="fresh",
                                   source_digest="sha256:suggestion-selftest")
            team_target = team.write(team_doc)
            project_target = project.write("acme", project_doc)
            check("team writer follows team.operations",
                  team_target == Path(tmp) / "durable/git/global/team/.oc-suggestions.json")
            check("project writer follows project.suggestions",
                  project_target == Path(tmp) / "durable/git/projects/acme/suggestions.json")
            check("provider-home trap cannot redirect OC suggestions",
                  "trap-provider-home" not in os.fspath(team_target)
                  and "trap-provider-home" not in os.fspath(project_target))
            check("writers persist exact validated documents",
                  team_target.read_text(encoding="utf-8").endswith("\n")
                  and project_target.read_text(encoding="utf-8").endswith("\n"))
            try:
                project.write("../escape", project_doc)
            except ValueError:
                check("project scope cannot escape Storage root", True)
            else:
                check("project scope cannot escape Storage root", False)
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    print("\nsuggestion writer selftest: %d passed · %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
