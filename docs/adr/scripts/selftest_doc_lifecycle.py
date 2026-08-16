#!/usr/bin/env python3
"""Positive and negative cases for the document lifecycle rules. Offline, in a temp
directory, never touching the real docs.

Builds a minimal docs/ layout (adr + design + research + top level), creates one
violation at a time, and asserts validate-adr.py reports the matching
error/warning.

       python3 project/documents/ops/selftest_doc_lifecycle.py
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


def _scaffold():
    d = tempfile.mkdtemp()
    # one legal ADR, so the present-only checks have an anchor
    _write(os.path.join(d, "adr", "0001-x.md"),
           "---\nid: \"0001\"\ntitle: seed\nstatus: accepted\ndate: 2026-01-01\n---\n# seed\n")
    return d


def main():
    ok = True

    def chk(name, cond, detail=None):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        if not cond and detail:
            print(detail)
        ok = ok and cond

    # green: a legal current design plus a top-level runbook, non-strict → pass
    d = _scaffold()
    _write(os.path.join(d, "design", "a.md"),
           "---\ndoc: design\ntitle: chapter A\nstatus: current\nsummary: hi\ncanon: dom-a\n---\n# A\n")
    _write(os.path.join(d, "a-runbook.md"),
           "---\ndoc: runbook\ntitle: run book\nstatus: current\nsummary: how\n---\n# rb\n")
    rc, out = _run(d)
    chk("绿:合法 current design + runbook 顶层 → rc=0", rc == 0)
    shutil.rmtree(d)

    # warn: a path anchor in design prose points at a missing file (non-blocking)
    d = _scaffold()
    _write(os.path.join(d, "design", "anchored.md"),
           "---\ndoc: design\ntitle: anchored\nstatus: current\n---\n# a\n"
           "看 `team/materialize/ghost/nowhere.py` 这个锚点。\n"
           "历史行不查:原 `team/old/gone.py` 已退役 → 搬家了。\n")
    rc, out = _run(d)
    chk("warn:design 死路径锚点 → rc=0 但有锚点建议", rc == 0 and "路径锚点" in out and "nowhere.py" in out)
    chk("绿:历史叙述行(已退役/→)不误报", "gone.py" not in out)
    shutil.rmtree(d)

    # red: a design with status=done must retire
    d = _scaffold()
    _write(os.path.join(d, "design", "b.md"),
           "---\ndoc: design\ntitle: done plan\nstatus: done\n---\n# b\n")
    rc, out = _run(d)
    chk("红:design status=done → rc!=0 + 提示退役", rc != 0 and "不该滞留" in out)
    shutil.rmtree(d)

    # red: two current docs in one domain competing for canonical
    d = _scaffold()
    for n in ("c1", "c2"):
        _write(os.path.join(d, "design", f"{n}.md"),
               f"---\ndoc: design\ntitle: {n}\nstatus: current\ncanon: dupe\n---\n# {n}\n")
    rc, out = _run(d)
    chk("红:canon 域两篇 current → rc!=0 + 争夺提示", rc != 0 and "争夺 canonical" in out)
    shutil.rmtree(d)

    # red: canon_ref points at a domain with no canonical holder
    d = _scaffold()
    _write(os.path.join(d, "design", "orphan.md"),
           "---\ndoc: design\ntitle: orphan\nstatus: current\ncanon_ref: ghost\n---\n# o\n")
    rc, out = _run(d)
    chk("红:canon_ref 指向无 canonical 域 → rc!=0", rc != 0 and "无任何 canonical" in out)
    shutil.rmtree(d)

    # red: holding both canon and canon_ref
    d = _scaffold()
    _write(os.path.join(d, "design", "both.md"),
           "---\ndoc: design\ntitle: both\nstatus: current\ncanon: x\ncanon_ref: y\n---\n# b\n")
    rc, out = _run(d)
    chk("红:同持 canon 与 canon_ref → rc!=0", rc != 0 and "互斥" in out)
    shutil.rmtree(d)

    # green + warn: single-source-of-truth prose without a canon field warns
    d = _scaffold()
    _write(os.path.join(d, "design", "prose.md"),
           "---\ndoc: design\ntitle: prose\nstatus: current\n---\n# p\n本章 = 单一真相源。\n")
    rc, out = _run(d)
    chk("warn:真相源字样无 canon → rc=0 但有建议", rc == 0 and "真相源" in out)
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
