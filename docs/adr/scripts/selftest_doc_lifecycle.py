#!/usr/bin/env python3
"""selftest_doc_lifecycle.py — ADR 0057 生命周期规则的红/绿例(离线、临时目录、不碰真 docs)。

搭一个最小 docs/ 布局(adr + design + research + 顶层),逐条制造违规,断言 validate-adr.py
报出对应 error/warning。跑法:python3 docs/adr/scripts/selftest_doc_lifecycle.py
"""
import os, sys, subprocess, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATOR = os.path.join(HERE, "validate-adr.py")
SCHEMA_DIR = os.path.join(HERE, "..")   # docs/adr/ 下有 *.schema.json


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
    env["OC_CONTEXT_REGISTRY"] = os.path.join(SCHEMA_DIR, "context-registry.yaml")
    if strict:
        env["OC_DOC_LIFECYCLE_STRICT"] = "1"
    r = subprocess.run([sys.executable, VALIDATOR, os.path.join(docs_root, "adr")],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def _scaffold():
    d = tempfile.mkdtemp()
    # 一个合法 ADR,让 present-only 校验有锚
    _write(os.path.join(d, "adr", "0001-x.md"),
           "---\nid: \"0001\"\ntitle: seed\nstatus: accepted\ndate: 2026-01-01\n---\n# seed\n")
    return d


def main():
    ok = True

    def chk(name, cond):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        ok = ok and cond

    # 绿:一篇合法 current design + 顶层 runbook,非严格 → 通过
    d = _scaffold()
    _write(os.path.join(d, "design", "a.md"),
           "---\ndoc: design\ntitle: chapter A\nstatus: current\nsummary: hi\ncanon: dom-a\n---\n# A\n")
    _write(os.path.join(d, "a-runbook.md"),
           "---\ndoc: runbook\ntitle: run book\nstatus: current\nsummary: how\n---\n# rb\n")
    rc, out = _run(d)
    chk("绿:合法 current design + runbook 顶层 → rc=0", rc == 0)
    shutil.rmtree(d)

    # warn:design 正文路径锚点指向不存在的文件(2026-07-04 审计机制化;非阻塞)
    d = _scaffold()
    _write(os.path.join(d, "design", "anchored.md"),
           "---\ndoc: design\ntitle: anchored\nstatus: current\n---\n# a\n"
           "看 `team/materialize/ghost/nowhere.py` 这个锚点。\n"
           "历史行不查:原 `team/old/gone.py` 已退役 → 搬家了。\n")
    rc, out = _run(d)
    chk("warn:design 死路径锚点 → rc=0 但有锚点建议", rc == 0 and "路径锚点" in out and "nowhere.py" in out)
    chk("绿:历史叙述行(已退役/→)不误报", "gone.py" not in out)
    shutil.rmtree(d)

    # 红:design status=done 应退役
    d = _scaffold()
    _write(os.path.join(d, "design", "b.md"),
           "---\ndoc: design\ntitle: done plan\nstatus: done\n---\n# b\n")
    rc, out = _run(d)
    chk("红:design status=done → rc!=0 + 提示退役", rc != 0 and "不该滞留" in out)
    shutil.rmtree(d)

    # 红:同域两篇 current 争 canonical
    d = _scaffold()
    for n in ("c1", "c2"):
        _write(os.path.join(d, "design", f"{n}.md"),
               f"---\ndoc: design\ntitle: {n}\nstatus: current\ncanon: dupe\n---\n# {n}\n")
    rc, out = _run(d)
    chk("红:canon 域两篇 current → rc!=0 + 争夺提示", rc != 0 and "争夺 canonical" in out)
    shutil.rmtree(d)

    # 红:canon_ref 指向无 canonical 的域
    d = _scaffold()
    _write(os.path.join(d, "design", "orphan.md"),
           "---\ndoc: design\ntitle: orphan\nstatus: current\ncanon_ref: ghost\n---\n# o\n")
    rc, out = _run(d)
    chk("红:canon_ref 指向无 canonical 域 → rc!=0", rc != 0 and "无任何 canonical" in out)
    shutil.rmtree(d)

    # 红:同持 canon + canon_ref
    d = _scaffold()
    _write(os.path.join(d, "design", "both.md"),
           "---\ndoc: design\ntitle: both\nstatus: current\ncanon: x\ncanon_ref: y\n---\n# b\n")
    rc, out = _run(d)
    chk("红:同持 canon 与 canon_ref → rc!=0", rc != 0 and "互斥" in out)
    shutil.rmtree(d)

    # 绿+warn:含"单一真相源"字样但无 canon → warn(不阻塞)
    d = _scaffold()
    _write(os.path.join(d, "design", "prose.md"),
           "---\ndoc: design\ntitle: prose\nstatus: current\n---\n# p\n本章 = 单一真相源。\n")
    rc, out = _run(d)
    chk("warn:真相源字样无 canon → rc=0 但有建议", rc == 0 and "真相源" in out)
    shutil.rmtree(d)

    # warn→严格 error:顶层缺 ops frontmatter
    d = _scaffold()
    _write(os.path.join(d, "legacy.md"), "# 没有 frontmatter 的老顶层文档\n正文\n")
    rc, out = _run(d, strict=False)
    chk("warn:顶层缺 ops frontmatter 非严格 → rc=0", rc == 0 and "顶层文档缺 ops" in out)
    rc2, out2 = _run(d, strict=True)
    chk("红:同上严格模式 → rc!=0", rc2 != 0 and "顶层文档缺 ops" in out2)
    shutil.rmtree(d)

    # 红:顶层 doc 值非法(明确写错 kind)
    d = _scaffold()
    _write(os.path.join(d, "wrong.md"),
           "---\ndoc: design\ntitle: misplaced\n---\n# w\n")
    rc, out = _run(d)
    chk("红:顶层 doc=design 非法 → rc!=0", rc != 0 and "非法" in out)
    shutil.rmtree(d)

    # warn:research 含活 TODO
    d = _scaffold()
    _write(os.path.join(d, "research", "old.md"),
           "# 旧调研\n> ⚠️ 历史调研档\n\nTODO: 还要做 X\n")
    rc, out = _run(d)
    chk("warn:research 含活 TODO → rc=0 但有建议", rc == 0 and "活 TODO" in out)
    shutil.rmtree(d)

    # ══ 工作面(ADR 0061 ②④)══════════════════════════════════════════════

    def _spec(status="draft", extra=""):
        return (f"---\ndoc: spec\ntitle: s\nstatus: {status}\nowner: pm\ncard: \"042\"\n"
                f"prd_ref: []\n{extra}---\n# s\n")

    # 绿:合法工作单元(spec+plan;spec 空 prd_ref 只 warn)→ rc=0
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"), _spec("approved"))
    _write(os.path.join(d, "work", "042-x", "plan.md"),
           "---\ndoc: plan\ntitle: p\nstatus: draft\nowner: architect\ncard: \"042\"\n---\n# p\n")
    rc, out = _run(d)
    chk("绿:合法工作单元(spec+plan)→ rc=0", rc == 0)
    chk("warn:spec 空 prd_ref → 有引导建议", "prd_ref 为空" in out)
    shutil.rmtree(d)

    # 红:工作面文档缺 frontmatter
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"), "# 裸文档没有 frontmatter\n")
    rc, out = _run(d)
    chk("红:work 文档缺 frontmatter → rc!=0", rc != 0 and "缺 frontmatter" in out)
    shutil.rmtree(d)

    # 红:status 非法
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"), _spec("finished"))
    rc, out = _run(d)
    chk("红:work status 非法值 → rc!=0", rc != 0 and "spec.md" in out)
    shutil.rmtree(d)

    # 红:doc 文种不在 context-registry.yaml 注册(出生控制)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "banana.md"),
           "---\ndoc: banana\ntitle: b\nstatus: draft\nowner: pm\ncard: \"042\"\n---\n# b\n")
    rc, out = _run(d)
    chk("红:work 文种未注册 → rc!=0 + 出生控制提示", rc != 0 and "context-registry.yaml" in out)
    shutil.rmtree(d)

    # 红:integrated 滞留 docs/work/(退役死门)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           _spec("integrated", "harvest: [\"design: 已并入章节\"]\n"))
    rc, out = _run(d)
    chk("红:integrated 滞留 work/ → rc!=0 + 积分边提示", rc != 0 and "不该滞留 docs/work/" in out)
    shutil.rmtree(d)

    # 红:done 无 harvest(积分边收割清单形检)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"), _spec("done"))
    rc, out = _run(d)
    chk("红:done 无 harvest → rc!=0", rc != 0 and "harvest" in out)
    shutil.rmtree(d)

    # 红:spec 的 prd_ref 指向不存在的 PRD(指针存在性)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           "---\ndoc: spec\ntitle: s\nstatus: draft\nowner: pm\ncard: \"042\"\n"
           "prd_ref: [\"P-9999\"]\n---\n# s\n")
    rc, out = _run(d)
    chk("红:prd_ref 指向不存在 PRD → rc!=0", rc != 0 and "P-9999" in out)
    shutil.rmtree(d)

    # warn:card 与单元目录名不符(非阻塞)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           "---\ndoc: spec\ntitle: s\nstatus: draft\nowner: pm\ncard: \"099\"\nprd_ref: []\n---\n# s\n")
    rc, out = _run(d)
    chk("warn:card↔目录名不符 → rc=0 但有建议", rc == 0 and "不符" in out)
    shutil.rmtree(d)

    # ══ 收割去向与报告种类的闭集(ADR 0085 ⑨)══════════════════════════════
    # 两条此前都是"骨架在、肉没有":harvest 只查数组存在不查值;report_kind 是自由字符串
    # 且全仓零消费 —— 于是"验收结论"与 qa/review/handoff 机器同型、指不到。

    # 红:harvest 去向不在闭集
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           _spec("done", "harvest: [\"banana: 随手写的去向\"]\n"))
    rc, out = _run(d)
    chk("红:harvest 去向非闭集 → rc!=0", rc != 0 and "banana" in out)
    shutil.rmtree(d)

    # 红:harvest 条目有去向但无内容
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           _spec("done", "harvest: [\"design:\"]\n"))
    rc, out = _run(d)
    chk("红:harvest 去向后无内容 → rc!=0", rc != 0)
    shutil.rmtree(d)

    # 绿:去向合法(含 none 附理由)
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "spec.md"),
           _spec("done", "harvest: [\"design: 已并入章节 x\", \"none: 全是单期实现细节\"]\n"))
    rc, out = _run(d)
    chk("绿:harvest 去向合法 → rc=0", rc == 0)
    shutil.rmtree(d)

    # 红:report 缺 report_kind
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "report.md"),
           "---\ndoc: report\ntitle: r\nstatus: draft\nowner: qa\ncard: \"042\"\n---\n# r\n")
    rc, out = _run(d)
    chk("红:report 缺 report_kind → rc!=0", rc != 0 and "report_kind" in out)
    shutil.rmtree(d)

    # 红:report_kind 非闭集
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "report.md"),
           "---\ndoc: report\ntitle: r\nstatus: draft\nowner: qa\ncard: \"042\"\n"
           "report_kind: banana\n---\n# r\n")
    rc, out = _run(d)
    chk("红:report_kind 非闭集 → rc!=0", rc != 0 and "banana" in out)
    shutil.rmtree(d)

    # 绿:acceptance 是一等 report_kind —— 这正是必载要指到的那份东西
    d = _scaffold()
    _write(os.path.join(d, "work", "042-x", "acceptance.md"),
           "---\ndoc: report\ntitle: 整体验收结论\nstatus: draft\nowner: qa\ncard: \"042\"\n"
           "report_kind: acceptance\n---\n# a\n")
    rc, out = _run(d)
    chk("绿:report_kind=acceptance 合法且可辨 → rc=0", rc == 0)
    shutil.rmtree(d)

    print("\n" + ("== selftest_doc_lifecycle PASS ==" if ok else "== selftest_doc_lifecycle FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
