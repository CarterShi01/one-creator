#!/usr/bin/env python3
"""Offline W3 tests for WorkItem-keyed work documents."""

import os
import shutil
import subprocess
import sys
import tempfile

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
CORE = os.path.abspath(os.path.join(HERE, "..", "core"))
VALIDATOR = os.path.join(REPO, "project", "documents", "ops", "validate-adr.py")
INDEXER = os.path.join(HERE, "gen-work-index.py")
SCAFFOLDER = os.path.abspath(os.path.join(HERE, "..", "materialize", "create-context.py"))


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
    """The target is the central Memory space, `<root>/<project>/<wi>-<slug>/`.

    There is no `<user>` segment in the path: splitting directories by owner would
    hide two project members' conclusions from each other. Owner goes in the
    frontmatter and visibility goes through `project.members`. `--user` still
    validates the slug — it now guards a frontmatter value rather than path
    traversal, but a value that ends up in file content should not be `../escape`
    either.

    Idempotency and never overwriting human-written bodies are unchanged.
    """
    root = tempfile.mkdtemp(prefix="oc-workitem-scaffold-")
    try:
        command = [sys.executable, SCAFFOLDER, "--root", root, "--user", "carter",
                   "workitem://one-creator/wi_042", "change"]
        first = subprocess.run(command, capture_output=True, text=True)
        unit = os.path.join(root, "one-creator", "wi_042-change")
        spec = os.path.join(unit, "context", "spec.md")
        with open(spec, "a", encoding="utf-8") as stream:
            stream.write("\nPRESERVE\n")
        second = subprocess.run(command, capture_output=True, text=True)
        traversal = subprocess.run(
            [sys.executable, SCAFFOLDER, "--root", root, "--user", "../escape",
             "workitem://one-creator/wi_042", "change"],
            capture_output=True, text=True)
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
            traversal.returncode != 0 and "user must contain" in traversal.stderr,
            all(os.path.exists(path) for path in expected),
            no_empty_index,
            "workitem_ref: workitem://one-creator/wi_042" in content,
            "PRESERVE" in content,
            first.stdout + first.stderr + second.stdout + second.stderr
            + traversal.stdout + traversal.stderr,
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


from workitem.model import workitem_context_config


MANIFEST = {
    "id": "wi_gen01", "project_ref": "project://one-creator",
    "schema_version": 1, "status": "active", "revision": 1,
    "title": "把登录接口重构成 OAuth",
    "objective": "用 OAuth 换掉自建 session,保持老 token 可用",
    "success_criteria": ["登录不能变慢", "老 token 继续可用"],
    "constraints": ["不动生产库 schema"],
    "context": workitem_context_config("work://one-creator/wi_gen01-oauth"),
    "ask": {"verbatim": "把登录接口重构成 OAuth",
            "premises": ["现有 session 表可以照搬"],
            "not_this": ["不改前端登录页的视觉"]},
}


def _generated_blocks():
    """Positive and negative cases for generated blocks: the content really landed,
    drift is red, and human-written parts are not overwritten.

    The first is what matters most here. A regex pinned to one line once left two
    of four blocks silently unreplaced while the script reported success, so this
    does not check "did it run" but "did each block's body really become the
    manifest's content".
    """
    import json

    import yaml

    scaffolder = SCAFFOLDER
    out = []
    root = tempfile.mkdtemp(prefix="oc-genblocks-")
    try:
        manifest_dir = os.path.join(root, "home", "one-creator", "workitems")
        os.makedirs(manifest_dir)
        manifest_path = os.path.join(manifest_dir, "wi_gen01.yaml")
        with open(manifest_path, "w", encoding="utf-8") as stream:
            yaml.safe_dump(MANIFEST, stream, allow_unicode=True, sort_keys=False)
        payload = os.path.join(root, "wi.json")
        with open(payload, "w", encoding="utf-8") as stream:
            json.dump({"workitem": MANIFEST}, stream, ensure_ascii=False)

        work = os.path.join(root, "work")

        def run(*args):
            done = subprocess.run(
                [sys.executable, scaffolder, "--root", work,
                 "--manifests", os.path.join(root, "home"), *args],
                capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

        def bump(**changes):
            """Change the manifest and write it back, simulating the world after a
    workitem_update."""
            with open(manifest_path, encoding="utf-8") as stream:
                current = yaml.safe_load(stream)
            current.update(changes)
            with open(manifest_path, "w", encoding="utf-8") as stream:
                yaml.safe_dump(current, stream, allow_unicode=True, sort_keys=False)
            with open(payload, "w", encoding="utf-8") as stream:
                json.dump({"workitem": current}, stream, ensure_ascii=False)

        code, output = run("workitem://one-creator/wi_gen01", "oauth",
                           "--user", "carter", "--from-json", payload)
        unit = os.path.join(work, "one-creator", "wi_gen01-oauth")
        spec = os.path.join(unit, "context", "spec.md")
        acceptance = os.path.join(unit, "context", "acceptance.md")
        out.append(("scaffold with manifest succeeds", code == 0, output))

        text = open(spec, encoding="utf-8").read()
        # Verify each block's body really changed, one by one — not just "no error".
        out.append(("verbatim block carries the human's own words",
                    "> 把登录接口重构成 OAuth" in text, text[:200]))
        out.append(("success block generated from success_criteria",
                    "- **SC-001**:登录不能变慢" in text and "- **SC-002**:老 token 继续可用" in text,
                    "SC 未生成"))
        out.append(("not-this block generated from ask.not_this",
                    "- 不改前端登录页的视觉" in text, "not_this 未生成"))
        out.append(("premises block carries premises and constraints",
                    "- 现有 session 表可以照搬" in text and "- 不动生产库 schema" in text,
                    "premises 未生成"))
        out.append(("no placeholder survives inside a generated block",
                    "[如\"用户 2 分钟内完成 X\"]" not in text and "[本次不覆盖的事,防蔓延]" not in text,
                    "生成块里还留着模板占位符"))
        out.append(("frontmatter title and summary derive from the manifest",
                    'title: "把登录接口重构成 OAuth"' in text
                    and "summary: \"用 OAuth 换掉自建 session" in text,
                    "frontmatter 未派生"))
        out.append(("acceptance table rows generated from success_criteria",
                    "| 登录不能变慢 | [pass/fail] |" in open(acceptance, encoding="utf-8").read(),
                    "验收表未生成"))
        out.append(("human-written sections are left alone",
                    "### 故事 1 - [短标题](P1)" in text, "人写的段落被动了"))

        code, output = run("--check")
        out.append(("check passes on freshly generated units", code == 0, output))

        # red: hand-editing a generated block is drift
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(text.replace("- **SC-001**:登录不能变慢", "- **SC-001**:随便多慢都行"))
        code, output = run("--check")
        out.append(("hand-editing a generated block is drift",
                    code != 0 and "漂移" in output, output))

        # re-running heals it, and touches generated blocks only
        code, output = run("workitem://one-creator/wi_gen01", "oauth",
                           "--user", "carter", "--from-json", payload)
        healed = open(spec, encoding="utf-8").read()
        out.append(("re-running the scaffolder heals drift without touching prose",
                    "- **SC-001**:登录不能变慢" in healed
                    and "### 故事 1 - [短标题](P1)" in healed, output))

        # unreachable manifest degrades to a shape check, and must say so rather than pass silently
        code, output = run("--check", "--manifests", os.path.join(root, "nope"))
        out.append(("unreachable manifests degrade to shape-only and say so",
                    code == 0 and "只做了形检" in output, output))

        # red: a GEN with no matching END, which used to be skipped silently
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(healed.replace("<!-- OC:END success -->", ""))
        code, output = run("--check")
        out.append(("an unpaired OC:GEN marker is loud, not silent",
                    code != 0 and "配对" in output, output))

        # The index and staleness assertions are retired. They guarded against one
        # context living on N machines and being out of date; with Memory
        # centralized, location is a constant and that failure mode is structurally
        # impossible. Removing them is not relaxing anything — the asserted state no
        # longer exists. Generated-block drift above stays, and stays the focus.
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(healed)
        code, output = run("--check")
        out.append(("修好配对标记后 --check 恢复绿", code == 0, output))
        return out
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _closeout_contract():
    """Positive and negative owner-declaration cases for the acceptance gate."""
    from workitem import api

    current = api.closeout_contract_errors()
    out = [("owner closeout declaration is complete", current == [], current)]
    root = tempfile.mkdtemp(prefix="oc-workitem-closeout-")
    try:
        core = os.path.join(root, "workitem", "core")
        templates = os.path.join(root, "workitem", "materialize", "templates", "single")
        shutil.copytree(CORE, core)
        shutil.copytree(os.path.join(REPO, "workitem", "materialize", "templates", "single"),
                        templates)
        registry_path = os.path.join(core, "documents.yaml")
        with open(registry_path, encoding="utf-8") as stream:
            registry = yaml.safe_load(stream)
        registry["harvest_destinations"] = [
            row for row in registry["harvest_destinations"] if row["token"] != "none"]
        with open(registry_path, "w", encoding="utf-8") as stream:
            yaml.safe_dump(registry, stream, sort_keys=False)
        api.clear_contract_cache()
        errors = api.closeout_contract_errors(core)
        out.append(("closeout rejects a harvest vocabulary without explicit none",
                    any("explicit 'none'" in item for item in errors), errors))
        os.unlink(os.path.join(templates, "acceptance.md"))
        api.clear_contract_cache()
        errors = api.closeout_contract_errors(core)
        out.append(("closeout rejects a missing required template",
                    any("template does not exist" in item for item in errors), errors))
        return out
    finally:
        api.clear_contract_cache()
        shutil.rmtree(root, ignore_errors=True)


def main():
    checks = []

    def check(name, condition, output=""):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)
        if not condition and output:
            print(output[-1000:])

    code, output = _run("wi_042-change/spec.md", _frontmatter())
    check("new WorkItem ref and directory", code == 0, output)

    code, output = _run("042-change/spec.md", _frontmatter(identity='card: "042"'))
    check("legacy card identity is rejected", code != 0 and "card" in output, output)

    code, output = _run("wi_042-change/tasks.md", _frontmatter(doc="tasks"))
    check("tasks genre cannot be born", code != 0 and "出生控制" in output, output)

    code, output = _run(
        "042-change/tasks.md",
        _frontmatter(doc="tasks", identity='card: "042"'),
    )
    check("legacy tasks + card combination is rejected", code != 0, output)

    code, output = _run("wi_042-change/spec.md", _frontmatter(identity="summary: missing identity"))
    check("new document needs WorkItem identity", code != 0 and "work schema" in output, output)

    code, output = _run(
        "wi_042-change/spec.md",
        _frontmatter(identity="workitem_ref: workitem://one-creator/wi_099"),
    )
    check("directory mismatch is rejected", code != 0 and "不符" in output, output)

    code, rendered, output = _nested_index()
    check(
        "index discovers nested WorkItem documents",
        code == 0 and "context/spec" in rendered and "reports/qa/report-qa" in rendered,
        output + rendered,
    )

    first, second, wrong_rejected, tree_ok, no_empty_index, ref_ok, preserved, output = _scaffold_context()
    check(
        "scaffold lands in the explicit Work Unit root, is idempotent, and blocks traversal",
        first == 0 and second == 0 and wrong_rejected and tree_ok
        and no_empty_index and ref_ok and preserved,
        output,
    )

    for name, condition, detail in _generated_blocks():
        check(name, condition, detail)

    for name, condition, detail in _closeout_contract():
        check(name, condition, detail)

    passed = sum(checks)
    print("workitem docs selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
