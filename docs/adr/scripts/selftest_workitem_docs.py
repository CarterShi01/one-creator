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
    """ADR 0096:落点从项目 repo 的 `docs/work/` 换成手侧 work 根
    `<root>/<user>/<project>/<wi>-<slug>/`。**幂等 + 不覆盖人写的正文**这两条不变。

    旧的「workitem_ref 不属于本项目就拒」那条随落点一起退役 —— work 根不是项目根,
    项目是路径里的一段,写到 `<root>/<user>/other/…` 是**正确行为**而不是错误。
    换成守真正危险的那条:**user/project 必须是合法 slug**(路径穿越)。
    """
    root = tempfile.mkdtemp(prefix="oc-workitem-scaffold-")
    try:
        command = [sys.executable, SCAFFOLDER, "--root", root, "--user", "carter",
                   "workitem://one-creator/wi_042", "change"]
        first = subprocess.run(command, capture_output=True, text=True)
        unit = os.path.join(root, "carter", "one-creator", "wi_042-change")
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
            os.path.join(root, "index.yaml"),          # 索引恒随单元一起生成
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


MANIFEST = {
    "id": "wi_gen01", "project_ref": "project://one-creator",
    "schema_version": 1, "status": "active", "revision": 1,
    "title": "把登录接口重构成 OAuth",
    "objective": "用 OAuth 换掉自建 session,保持老 token 可用",
    "success_criteria": ["登录不能变慢", "老 token 继续可用"],
    "constraints": ["不动生产库 schema"],
    "context": {"root_ref": "repo://one-creator/docs/work/wi_gen01-oauth", "revision": None},
    "ask": {"verbatim": "把登录接口重构成 OAuth",
            "premises": ["现有 session 表可以照搬"],
            "not_this": ["不改前端登录页的视觉"]},
}


def _generated_blocks():
    """生成块的红绿例(ADR 0095 后续):**内容真的落进去了** + 漂了会红 + 人写的部分不被覆盖。

    ★ 最后一条是本组最要紧的:曾经因为 `OC:GEN` 的开注释跨了两行、正则钉在一行内,
      四个块里有两个**静默没被替换,而脚本照样报成功**。所以这里不验"跑通了没",
      验的是"**每一个块的正文真的换成了 manifest 的内容**"。
    """
    import json

    import yaml

    scaffolder = os.path.join(HERE, "create-workitem-context.py")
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
            """改 manifest 并回写 —— 模拟 workitem_update 之后的世界。"""
            with open(manifest_path, encoding="utf-8") as stream:
                current = yaml.safe_load(stream)
            current.update(changes)
            with open(manifest_path, "w", encoding="utf-8") as stream:
                yaml.safe_dump(current, stream, allow_unicode=True, sort_keys=False)
            with open(payload, "w", encoding="utf-8") as stream:
                json.dump({"workitem": current}, stream, ensure_ascii=False)

        code, output = run("workitem://one-creator/wi_gen01", "oauth",
                           "--user", "carter", "--from-json", payload)
        unit = os.path.join(work, "carter", "one-creator", "wi_gen01-oauth")
        spec = os.path.join(unit, "context", "spec.md")
        acceptance = os.path.join(unit, "context", "acceptance.md")
        out.append(("scaffold with manifest succeeds", code == 0, output))

        text = open(spec, encoding="utf-8").read()
        # 每个块**逐一**验证正文真的换了 —— 不是验"没报错"。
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

        # 红:手改生成块 = 漂移
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(text.replace("- **SC-001**:登录不能变慢", "- **SC-001**:随便多慢都行"))
        code, output = run("--check")
        out.append(("hand-editing a generated block is drift",
                    code != 0 and "漂移" in output, output))

        # 重跑即自愈,且只碰生成块
        code, output = run("workitem://one-creator/wi_gen01", "oauth",
                           "--user", "carter", "--from-json", payload)
        healed = open(spec, encoding="utf-8").read()
        out.append(("re-running the scaffolder heals drift without touching prose",
                    "- **SC-001**:登录不能变慢" in healed
                    and "### 故事 1 - [短标题](P1)" in healed, output))

        # 够不到 manifest → 降级为形检,但**必须说出来**,不许静默通过
        code, output = run("--check", "--manifests", os.path.join(root, "nope"))
        out.append(("unreachable manifests degrade to shape-only and say so",
                    code == 0 and "只做了形检" in output, output))

        # 红:GEN 没有配对的 END —— 曾经是静默跳过
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(healed.replace("<!-- OC:END success -->", ""))
        code, output = run("--check")
        out.append(("an unpaired OC:GEN marker is loud, not silent",
                    code != 0 and "配对" in output, output))

        # ── 索引与陈旧(ADR 0096 §5)──────────────────────────────────────
        # 先把上一条故意弄坏的 END 标记补回去。**不能靠重跑 scaffolder 修** ——
        # 它遇到不配对的标记会响亮抛错而不是硬改(硬改可能吃掉人写的正文),
        # 这正是上一条断言要的行为。
        with open(spec, "w", encoding="utf-8") as stream:
            stream.write(healed)
        run("--index")
        index_path = os.path.join(work, "index.yaml")
        index = yaml.safe_load(open(index_path, encoding="utf-8"))
        entry = index["units"][0]
        out.append(("index is generated alongside the unit",
                    entry["ref"] == "work://one-creator/wi_gen01-oauth"
                    and entry["user"] == "carter", str(entry)))
        out.append(("a local-only unit is not marked shared",
                    entry["shared"] is False and entry["pinned_revision"] is None, str(entry)))

        ignore = open(os.path.join(work, ".gitignore"), encoding="utf-8").read()
        out.append(("a local-only unit is kept out of git",
                    "/*/" in ignore and "wi_gen01-oauth" not in ignore, ignore))

        # 手改索引 = 漂移(它是派生物)
        with open(index_path, "a", encoding="utf-8") as stream:
            stream.write("# tampered\n")
        code, output = run("--check")
        out.append(("hand-editing the index is drift",
                    code != 0 and "索引" in output, output))
        run("--index")

        # 推上总线 → 进 git;然后 manifest 前进一版 → 必须报陈旧
        bump(context=dict(MANIFEST["context"],
                          shared_at="2026-08-06T04:00:00Z", shared_revision=1))
        run("--index")
        ignore = open(os.path.join(work, ".gitignore"), encoding="utf-8").read()
        out.append(("a shared unit is allowed into git",
                    "!/carter/one-creator/wi_gen01-oauth/**" in ignore, ignore))
        code, output = run("--check")
        out.append(("a freshly pushed unit is not stale", code == 0, output))

        bump(revision=9)
        code, output = run("--check")
        out.append(("★ a bus copy pinned below the manifest revision is loud",
                    code != 0 and "STALE" in output and "过期" in output, output))
        return out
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
        "scaffold lands in the hand-side work root, is idempotent, and blocks traversal",
        first == 0 and second == 0 and wrong_rejected and tree_ok
        and no_empty_index and ref_ok and preserved,
        output,
    )

    for name, condition, detail in _generated_blocks():
        check(name, condition, detail)

    passed = sum(checks)
    print("workitem docs selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())