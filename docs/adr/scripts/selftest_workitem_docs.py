#!/usr/bin/env python3
"""Offline W3 tests for WorkItem-keyed work documents."""

import os
import shutil
import subprocess
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE_CORE = os.path.abspath(os.path.join(HERE, "..", "core"))
CORE = SOURCE_CORE if os.path.isdir(SOURCE_CORE) else os.path.abspath(os.path.join(HERE, ".."))
VALIDATOR = os.path.join(HERE, "validate-adr.py")
INDEXER = os.path.join(HERE, "gen-work-index.py")
SCAFFOLDER = os.path.join(HERE, "create-workitem-context.py")


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(content)


def _run(work_path, content):
    root = tempfile.mkdtemp(prefix="oc-workitem-doc-")
    try:
        _write(
            os.path.join(root, "docs", "adr", "0001-seed.md"),
            "---\nid: \"0001\"\ntitle: seed\nstatus: accepted\ndate: 2026-01-01\n---\n# seed\n",
        )
        _write(os.path.join(root, "docs", "work", work_path), content)
        env = dict(os.environ)
        env.update({
            "ADR_SCHEMA": os.path.join(CORE, "adr.schema.json"),
            "OC_WORK_SCHEMA": os.path.join(CORE, "work-doc.schema.json"),
            "OC_CONTEXT_REGISTRY": os.path.join(CORE, "context-registry.yaml"),
        })
        result = subprocess.run(
            [sys.executable, VALIDATOR, os.path.join(root, "docs", "adr")],
            capture_output=True,
            text=True,
            env=env,
        )
        return result.returncode, result.stdout + result.stderr
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _frontmatter(doc="spec", identity="workitem_ref: workitem://one-creator/wi_042"):
    product_ref = "prd_ref: []\n" if doc == "spec" else ""
    return (
        "---\n"
        "doc: %s\n" % doc
        + "title: test\nstatus: draft\nowner: pm\n"
        + identity + "\n"
        + product_ref
        + "---\n# test\n"
    )


def _nested_index():
    root = tempfile.mkdtemp(prefix="oc-workitem-index-")
    try:
        work_dir = os.path.join(root, "docs", "work")
        _write(
            os.path.join(work_dir, "wi_042-change", "context", "spec.md"),
            _frontmatter(),
        )
        _write(
            os.path.join(work_dir, "wi_042-change", "reports", "qa", "report-qa.md"),
            _frontmatter(doc="report"),
        )
        result = subprocess.run(
            [sys.executable, INDEXER, work_dir],
            capture_output=True,
            text=True,
        )
        readme = os.path.join(work_dir, "README.md")
        rendered = open(readme, encoding="utf-8").read() if os.path.isfile(readme) else ""
        return result.returncode, rendered, result.stdout + result.stderr
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _scaffold_context():
    root = tempfile.mkdtemp(prefix="oc-workitem-scaffold-")
    try:
        _write(os.path.join(root, ".oc", "project.json"), '{"slug":"one-creator"}\n')
        command = [
            sys.executable,
            SCAFFOLDER,
            root,
            "workitem://one-creator/wi_042",
            "change",
        ]
        first = subprocess.run(command, capture_output=True, text=True)
        unit = os.path.join(root, "docs", "work", "wi_042-change")
        spec = os.path.join(unit, "context", "spec.md")
        with open(spec, "a", encoding="utf-8") as stream:
            stream.write("\nPRESERVE\n")
        second = subprocess.run(command, capture_output=True, text=True)
        wrong_project = subprocess.run(
            [sys.executable, SCAFFOLDER, root, "workitem://other/wi_042", "change"],
            capture_output=True,
            text=True,
        )
        content = open(spec, encoding="utf-8").read()
        expected = [
            os.path.join(unit, "context", "plan.md"),
            os.path.join(unit, "context", "acceptance.md"),
            os.path.join(unit, "outputs"),
            os.path.join(unit, "reports"),
        ]
        no_empty_index = not os.path.exists(os.path.join(unit, "artifact-index.yaml"))
        return (
            first.returncode,
            second.returncode,
            wrong_project.returncode != 0 and "does not belong" in wrong_project.stderr,
            all(os.path.exists(path) for path in expected),
            no_empty_index,
            "workitem_ref: workitem://one-creator/wi_042" in content,
            "PRESERVE" in content,
            first.stdout + first.stderr + second.stdout + second.stderr
            + wrong_project.stdout + wrong_project.stderr,
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    checks = []

    def check(name, condition, output=""):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)
        if not condition and output:
            print(output[-1000:])

    code, output = _run("wi_042-change/spec.md", _frontmatter())
    check("new WorkItem ref and directory", code == 0 and "只读兼容" not in output, output)

    code, output = _run("042-change/spec.md", _frontmatter(identity='card: "042"'))
    check("legacy card is read-only compatible", code == 0 and "只读兼容" in output, output)

    code, output = _run("wi_042-change/tasks.md", _frontmatter(doc="tasks"))
    check("tasks genre cannot be born", code != 0 and "context-registry.yaml" in output, output)

    code, output = _run(
        "042-change/tasks.md",
        _frontmatter(doc="tasks", identity='card: "042"'),
    )
    check("legacy tasks is read-only compatible", code == 0 and "只读兼容" in output, output)

    code, output = _run("wi_042-change/spec.md", _frontmatter(identity="summary: missing identity"))
    check("new document needs WorkItem identity", code != 0 and "work schema" in output, output)

    code, output = _run(
        "wi_042-change/spec.md",
        _frontmatter(identity="workitem_ref: workitem://one-creator/wi_099"),
    )
    check("directory mismatch remains visible", code == 0 and "不符" in output, output)

    code, rendered, output = _nested_index()
    check(
        "index discovers nested WorkItem documents",
        code == 0 and "context/spec" in rendered and "reports/qa/report-qa" in rendered,
        output + rendered,
    )

    first, second, wrong_rejected, tree_ok, no_empty_index, ref_ok, preserved, output = _scaffold_context()
    check(
        "scaffold is complete, non-overwriting, and does not fake an Artifact Index",
        first == 0 and second == 0 and wrong_rejected and tree_ok
        and no_empty_index and ref_ok and preserved,
        output,
    )

    passed = sum(checks)
    print("workitem docs selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())