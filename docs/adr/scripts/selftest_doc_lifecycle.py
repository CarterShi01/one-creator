#!/usr/bin/env python3
"""Positive and negative cases for the document lifecycle rules. Offline, in a temp
directory, never touching the real docs.

Builds a minimal docs/ layout (adr + design + research + top level), creates one
violation at a time, and asserts validate-adr.py reports the matching
error/warning.

       python3 docs/adr/scripts/selftest_doc_lifecycle.py
"""
import os, sys, subprocess, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATOR = os.path.join(HERE, "validate-adr.py")
SCHEMA_DIR = os.path.join(HERE, "..", "schemas")


def _write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(s)


def _run(docs_root, strict=False):
    env = {**os.environ}
    env["ADR_SCHEMA"] = os.path.join(SCHEMA_DIR, "adr.schema.json")
    env["OC_DESIGN_SCHEMA"] = os.path.join(SCHEMA_DIR, "design-doc.schema.json")
    env["OC_RESEARCH_SCHEMA"] = os.path.join(SCHEMA_DIR, "research-doc.schema.json")
    env["OC_PRODUCT_SCHEMA"] = os.path.join(SCHEMA_DIR, "product-doc.schema.json")
    env["OC_OPS_SCHEMA"] = os.path.join(SCHEMA_DIR, "ops-doc.schema.json")
    env["OC_WORK_SCHEMA"] = os.path.join(SCHEMA_DIR, "work-doc.schema.json")
    if strict:
        env["OC_DOC_LIFECYCLE_STRICT"] = "1"
    r = subprocess.run([sys.executable, VALIDATOR, os.path.join(docs_root, "adr")],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


# A chapter that satisfies every structural gate, so a case can violate exactly one.
# Three anchors point at this file, which exists by definition while the test runs.
def _anchors(d):
    """Three anchors that resolve, pointing at files the scaffold really created."""
    b = os.path.basename(os.path.normpath(d))
    return "".join(f"`{b}/anchors/f{i}.py:1`\n" for i in (1, 2, 3))
_QUESTIONS = ("acceptance_questions:\n" + "".join(f'  - "问题 {i} 够长吗"\n' for i in range(1, 6)))


def _chapter(d, title, *, canon=None, canon_ref=None, owns=None, status="current", body="", anchors=True):
    fm = [f"doc: design", f"title: {title}", f"status: {status}"]
    if canon:
        fm.append(f"canon: {canon}")
        fm.append(_QUESTIONS.rstrip("\n"))
    if canon_ref:
        fm.append(f"canon_ref: {canon_ref}")
    if owns:
        fm.append("owns: [" + ", ".join(owns) + "]")
    return "---\n" + "\n".join(fm) + "\n---\n# " + title + "\n" + (_anchors(d) if anchors else "") + body


def _scaffold(tree=True):
    d = tempfile.mkdtemp()
    # one legal ADR, so the present-only checks have an anchor
    _write(os.path.join(d, "adr", "0001-x.md"),
           "---\nid: \"0001\"\ntitle: seed\nstatus: accepted\ndate: 2026-01-01\n---\n# seed\n")
    for i in (1, 2, 3):
        _write(os.path.join(d, "anchors", f"f{i}.py"), "# anchor target\n")
    if tree:
        # a valid canon in every branch; a case then adds exactly one violation
        for br in _BRANCHES:
            _write(os.path.join(d, "design", br["dir"], f"{br['id']}.md"),
                   _chapter(d, br["id"], canon=br["id"]))
    return d


def _branches():
    import yaml
    return yaml.safe_load(open(os.path.join(HERE, "..", "design-branches.yaml"),
                               encoding="utf-8"))["branches"]


_BRANCHES = _branches()


def main():
    ok = True

    def chk(name, cond, detail=None):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        if not cond and detail:
            print(detail)
        ok = ok and cond

    # green: a legal tree plus a top-level runbook, non-strict → pass
    d = _scaffold()
    _write(os.path.join(d, "a-runbook.md"),
           "---\ndoc: runbook\ntitle: run book\nstatus: current\nsummary: how\n---\n# rb\n")
    rc, out = _run(d)
    chk("绿:合法九区 + runbook 顶层 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    # red (G4): a dead path anchor. A chapter whose anchors do not resolve is
    # describing something that is not there any more.
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "anchored.md"),
           _chapter(d, "anchored", canon_ref="modules",
                    body="看 `" + os.path.basename(os.path.normpath(d)) + "/anchors/nowhere.py` 这个锚点。\n"))
    rc, out = _run(d)
    chk("红:design 死路径锚点 → rc!=0", rc != 0 and "nowhere.py" in out, out)
    shutil.rmtree(d)

    # red (G4): fewer than three live anchors — no ground truth under the chapter
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "bare.md"),
           _chapter(d, "bare", canon_ref="modules", anchors=False))
    rc, out = _run(d)
    chk("红:活代码锚点 < 3 → rc!=0", rc != 0 and "活代码锚点" in out, out)
    shutil.rmtree(d)

    # red (G9): design docs state the end state; decision history lives elsewhere
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "hist.md"),
           _chapter(d, "hist", canon_ref="modules", body="这个部件已退役,见 ADR 0042。\n"))
    rc, out = _run(d)
    chk("红:正文含历史叙述/ADR 编号 → rc!=0", rc != 0 and "只写终态" in out, out)
    shutil.rmtree(d)

    # green (G9): the same words inside code spans are identifiers, not narration
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "ident.md"),
           _chapter(d, "ident", canon_ref="modules", body="存储位 `recovery.legacy-provider` 的备份策略。\n"))
    rc, out = _run(d)
    chk("绿:代码 span 里的 legacy 等词不误报 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    # red: a done/superseded chapter must not linger in design/
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "b.md"),
           _chapter(d, "done plan", canon_ref="modules", status="done"))
    rc, out = _run(d)
    chk("红:design status != current → rc!=0", rc != 0 and "只放现状" in out, out)
    shutil.rmtree(d)

    # red (G1): two chapters in one branch claiming canon
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "dupe.md"),
           _chapter(d, "dupe", canon="modules"))
    rc, out = _run(d)
    chk("红:一枝两篇争夺 canon → rc!=0", rc != 0 and "争夺 canon" in out, out)
    shutil.rmtree(d)

    # red (G2): canon_ref pointing across branches
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "cross.md"),
           _chapter(d, "cross", canon_ref="data"))
    rc, out = _run(d)
    chk("红:canon_ref 跨枝 → rc!=0", rc != 0 and "附属只能附属于自己所在的枝" in out, out)
    shutil.rmtree(d)

    # red (G2): a chapter sitting flat in the root belongs to no branch
    d = _scaffold()
    _write(os.path.join(d, "design", "loose.md"), _chapter(d, "loose", canon_ref="modules"))
    rc, out = _run(d)
    chk("红:未归区的平铺章节 → rc!=0", rc != 0 and "未归区" in out, out)
    shutil.rmtree(d)

    # red (G_owns): two chapters in one branch both claim the same module
    d = _scaffold()
    _write(os.path.join(d, "design", "10-application", "application.md"),
           _chapter(d, "application", canon="application", owns=["composition", "capability-model", "context-role", "context-storage", "security-boundary"]))
    _write(os.path.join(d, "design", "10-application", "dupe-owns.md"),
           _chapter(d, "dupe-owns", canon_ref="application", owns=["composition"]))
    rc, out = _run(d)
    chk("红:owns 重叠 → rc!=0", rc != 0 and "owns 不许重叠" in out, out)
    shutil.rmtree(d)

    # red (G_owns): a branch adopts owns but leaves a declared module unclaimed
    d = _scaffold()
    _write(os.path.join(d, "design", "10-application", "application.md"),
           _chapter(d, "application", canon="application", owns=["composition"]))
    rc, out = _run(d)
    chk("红:owns 覆盖洞(遗漏模块) → rc!=0", rc != 0 and "覆盖洞" in out, out)
    shutil.rmtree(d)

    # green (G_owns): owns exactly covers the branch's modules, no gap, no overlap
    d = _scaffold()
    _write(os.path.join(d, "design", "10-application", "application.md"),
           _chapter(d, "application", canon="application", owns=["composition", "capability-model", "context-role", "context-storage", "security-boundary"]))
    rc, out = _run(d)
    chk("绿:owns 完整覆盖无重叠 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    # green (G_owns): a branch that never adopts owns keeps validating on canon
    # alone — adoption is per-branch, not retroactive.
    d = _scaffold()
    rc, out = _run(d)
    chk("绿:未采用 owns 的枝不受该闸约束 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    # red: canon and canon_ref are mutually exclusive
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "both.md"),
           "---\ndoc: design\ntitle: both\nstatus: current\ncanon: modules\ncanon_ref: modules\n---\n# b\n")
    rc, out = _run(d)
    chk("红:同持 canon 与 canon_ref → rc!=0", rc != 0 and "互斥" in out, out)
    shutil.rmtree(d)

    # red: a canon chapter without its five acceptance questions has no G8 input
    d = _scaffold()
    _write(os.path.join(d, "design", "20-modules", "modules.md"),
           "---\ndoc: design\ntitle: modules\nstatus: current\ncanon: modules\n---\n# modules\n" + _anchors(d))
    rc, out = _run(d)
    chk("红:canon 篇缺 5 条 acceptance_questions → rc!=0", rc != 0 and "acceptance_questions" in out, out)
    shutil.rmtree(d)

    # red (G6): a term used but never linked to its one definition
    d = _scaffold()
    _write(os.path.join(d, "design", "glossary.md"), "# 术语表\n\n### 一级公民\n\n定义。\n")
    _write(os.path.join(d, "design", "20-modules", "term.md"),
           _chapter(d, "term", canon_ref="modules", body="这里提到一级公民但没链过去。\n"))
    rc, out = _run(d)
    chk("红:术语未链词表 → rc!=0", rc != 0 and "没链到词表" in out, out)
    shutil.rmtree(d)

    d = _scaffold()
    _write(os.path.join(d, "design", "glossary.md"),
           "# 术语表\n\n### Hand\n\n执行者。\n\n### canon\n\n分区总述。\n")
    _write(os.path.join(d, "design", "20-modules", "words.md"),
           _chapter(d, "words", canon_ref="modules",
                    body="Handbook navigation and canonical documents.\n"))
    rc, out = _run(d)
    chk("绿:Handbook/canonical 不误报 Hand/canon → rc=0", rc == 0, out)
    _write(os.path.join(d, "design", "20-modules", "words.md"),
           _chapter(d, "words", canon_ref="modules", body="A Hand executes work.\n"))
    rc, out = _run(d)
    chk("红:完整英文术语未链仍失败 → rc!=0", rc != 0 and "Hand" in out, out)
    shutil.rmtree(d)

    d = _scaffold()
    b = os.path.basename(os.path.normpath(d))
    _write(os.path.join(d, "anchors", "install.ps1"), "# install\n")
    _write(os.path.join(d, "design", "20-modules", "script.md"),
           _chapter(d, "script", canon_ref="modules",
                    body=f"`{b}/anchors/install.ps1:1`\n"))
    rc, out = _run(d)
    chk("绿:数字扩展名 .ps1 活路径不截断 → rc=0", rc == 0, out)
    _write(os.path.join(d, "design", "20-modules", "script.md"),
           _chapter(d, "script", canon_ref="modules",
                    body=f"`{b}/anchors/missing.ps1:1`\n"))
    rc, out = _run(d)
    chk("红:缺失 .ps1 路径仍失败 → rc!=0", rc != 0 and "missing.ps1" in out, out)
    shutil.rmtree(d)

    # warn, error under strict: a top-level doc with no ops frontmatter
    d = _scaffold()
    _write(os.path.join(d, "legacy.md"), "# 没有 frontmatter 的老顶层文档\n正文\n")
    rc, out = _run(d, strict=False)
    chk("warn:顶层缺 ops frontmatter 非严格 → rc=0", rc == 0 and "顶层文档缺 ops" in out)
    rc2, out2 = _run(d, strict=True)
    chk("红:同上严格模式 → rc!=0", rc2 != 0 and "顶层文档缺 ops" in out2)
    shutil.rmtree(d)

    # red: an illegal top-level doc value (the kind is plainly wrong)
    d = _scaffold()
    _write(os.path.join(d, "wrong.md"),
           "---\ndoc: design\ntitle: misplaced\n---\n# w\n")
    rc, out = _run(d)
    chk("红:顶层 doc=design 非法 → rc!=0", rc != 0 and "非法" in out)
    shutil.rmtree(d)

    # warn: a research archive holds a live TODO
    d = _scaffold()
    _write(os.path.join(d, "research", "old.md"),
           "# 旧调研\n> ⚠️ 历史调研档\n\nTODO: 还要做 X\n")
    rc, out = _run(d)
    chk("warn:research 含活 TODO → rc=0 但有建议", rc == 0 and "活 TODO" in out)
    shutil.rmtree(d)

    # ══ Work surface ═══════════════════════════════════════════════════════

    def _spec(status="draft", extra=""):
       return (f"---\ndoc: spec\ntitle: s\nstatus: {status}\nowner: pm\n"
              "workitem_ref: \"workitem://demo/wi_042\"\n"
                f"prd_ref: []\n{extra}---\n# s\n")

    # green: a legal work unit (spec+plan; an empty prd_ref only warns) → rc=0
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"), _spec("approved"))
    _write(os.path.join(d, "work", "wi_042-x", "plan.md"),
           "---\ndoc: plan\ntitle: p\nstatus: draft\nowner: architect\n"
           "workitem_ref: \"workitem://demo/wi_042\"\n---\n# p\n")
    rc, out = _run(d)
    chk("绿:合法工作单元(spec+plan)→ rc=0", rc == 0, out)
    chk("warn:spec 空 prd_ref → 有引导建议", "prd_ref 为空" in out)
    shutil.rmtree(d)

    # red: a work document with no frontmatter
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"), "# 裸文档没有 frontmatter\n")
    rc, out = _run(d)
    chk("红:work 文档缺 frontmatter → rc!=0", rc != 0 and "缺 frontmatter" in out)
    shutil.rmtree(d)

    # red: illegal status
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"), _spec("finished"))
    rc, out = _run(d)
    chk("红:work status 非法值 → rc!=0", rc != 0 and "spec.md" in out)
    shutil.rmtree(d)

    # red: the doc kind is not registered in the Context derived view (birth control)
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "banana.md"),
           "---\ndoc: banana\ntitle: b\nstatus: draft\nowner: pm\nworkitem_ref: \"workitem://demo/wi_042\"\n---\n# b\n")
    rc, out = _run(d)
    chk("红:work 文种未注册 → rc!=0 + 出生控制提示", rc != 0 and "出生控制" in out)
    shutil.rmtree(d)

    # red: `integrated` lingering in docs/work/ (the retirement gate)
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           _spec("integrated", "harvest: [\"design: 已并入章节\"]\n"))
    rc, out = _run(d)
    chk("红:integrated 滞留 work/ → rc!=0 + 积分边提示", rc != 0 and "不该滞留 docs/work/" in out)
    shutil.rmtree(d)

    # red: `done` with no harvest list
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"), _spec("done"))
    rc, out = _run(d)
    chk("红:done 无 harvest → rc!=0", rc != 0 and "harvest" in out)
    shutil.rmtree(d)

    # red: a spec's prd_ref points at a missing PRD
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           "---\ndoc: spec\ntitle: s\nstatus: draft\nowner: pm\nworkitem_ref: \"workitem://demo/wi_042\"\n"
           "prd_ref: [\"P-9999\"]\n---\n# s\n")
    rc, out = _run(d)
    chk("红:prd_ref 指向不存在 PRD → rc!=0", rc != 0 and "P-9999" in out)
    shutil.rmtree(d)

       # red: the WorkItem identity does not match the unit directory name
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           "---\ndoc: spec\ntitle: s\nstatus: draft\nowner: pm\nworkitem_ref: \"workitem://demo/wi_099\"\nprd_ref: []\n---\n# s\n")
    rc, out = _run(d)
    chk("红:workitem_ref↔目录名不符 → rc!=0", rc != 0 and "不符" in out, out)
    shutil.rmtree(d)

    # ══ Closed sets for harvest destinations and report kinds ══════════════
    # Both used to be skeletons: harvest checked that the array existed but not its
    # values, and report_kind was a free string nothing consumed, so an acceptance
    # conclusion was structurally indistinguishable from qa/review/handoff.

    # red: a harvest destination outside the closed set
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           _spec("done", "harvest: [\"banana: 随手写的去向\"]\n"))
    rc, out = _run(d)
    chk("红:harvest 去向非闭集 → rc!=0", rc != 0 and "banana" in out)
    shutil.rmtree(d)

    # red: a harvest entry with a destination but no content
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           _spec("done", "harvest: [\"design:\"]\n"))
    rc, out = _run(d)
    chk("红:harvest 去向后无内容 → rc!=0", rc != 0)
    shutil.rmtree(d)

    # green: legal destinations, including `none` with a reason
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "spec.md"),
           _spec("done", "harvest: [\"design: 已并入章节 x\", \"none: 全是单期实现细节\"]\n"))
    rc, out = _run(d)
    chk("绿:harvest 去向合法 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    # red: a report with no report_kind
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "report.md"),
           "---\ndoc: report\ntitle: r\nstatus: draft\nowner: qa\nworkitem_ref: \"workitem://demo/wi_042\"\n---\n# r\n")
    rc, out = _run(d)
    chk("红:report 缺 report_kind → rc!=0", rc != 0 and "report_kind" in out)
    shutil.rmtree(d)

    # red: report_kind outside the closed set
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "report.md"),
           "---\ndoc: report\ntitle: r\nstatus: draft\nowner: qa\nworkitem_ref: \"workitem://demo/wi_042\"\n"
           "report_kind: banana\n---\n# r\n")
    rc, out = _run(d)
    chk("红:report_kind 非闭集 → rc!=0", rc != 0 and "banana" in out)
    shutil.rmtree(d)

    # green: acceptance is a first-class report_kind — the thing that must be pointed at
    d = _scaffold()
    _write(os.path.join(d, "work", "wi_042-x", "acceptance.md"),
           "---\ndoc: report\ntitle: 整体验收结论\nstatus: draft\nowner: qa\nworkitem_ref: \"workitem://demo/wi_042\"\n"
           "report_kind: acceptance\n---\n# a\n")
    rc, out = _run(d)
    chk("绿:report_kind=acceptance 合法且可辨 → rc=0", rc == 0, out)
    shutil.rmtree(d)

    print("\n" + ("== selftest_doc_lifecycle PASS ==" if ok else "== selftest_doc_lifecycle FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
