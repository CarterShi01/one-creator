#!/usr/bin/env python3
"""Context 注册表形检 —— `context/core/context-registry.yaml` 的 CI 门(ADR 0086)。

取代 `validate_carriers.py`:`genres.yaml`(条目)与 `carriers.yaml`(混装了条目与访问
声明)已合并成一张按**持久度(tier)**组织的表。

规则住 `context/api.py::validation_errors()`(声明侧读门自持不变量,同 goal/infra);
本脚本只是 CLI 外壳 + 红绿例自测。

用法:
  python3 context/context-ops/validate_registry.py            # 校验真实注册表
  python3 context/context-ops/validate_registry.py --selftest  # 每条规则的红绿例
"""

import os
import shutil
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
sys.path.insert(0, REPO_ROOT)

from context import api  # noqa: E402


def _real():
    errors = api.validation_errors()
    if errors:
        print("✗ Context 注册表校验失败:")
        for error in errors:
            print("   -", error)
        return 1
    entries = api.entries()
    planned = api.planned_entries()
    tiers = {}
    for entry in entries:
        tiers.setdefault(entry.get("tier"), []).append(entry.get("id"))
    print("✓ Context 注册表通过校验")
    print("  · %d 条 entry / %d 条 template(%d 条已声明未实现)"
          % (len(entries), len(api.templates()), len(planned)))
    for tier in sorted(t for t in tiers if t is not None):
        label = {1: "单期(WorkItem 存续期)", 2: "长期(系统存续)", 3: "长期(跨任务累积)"}
        print("  · tier %s %s:%s" % (tier, label.get(tier, ""), " ".join(sorted(tiers[tier]))))
    print("  · scheme 白名单:%s" % " ".join(sorted(api.read_schemes())))
    print("  · harvest 去向闭集(派生):%s" % " ".join(api.harvest_destinations()))
    print("  · 其中留长期:%s" % " ".join(api.long_term_destinations()))
    return 0


# ── 红绿例 ────────────────────────────────────────────────────────────────────
# 每条不变量一红一绿。红例必须**只因该条**变红 —— 所以基线取真注册表再定点破坏。

def _baseline():
    with open(os.path.join(api.CORE, api._REGISTRY_YAML), encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def _run(document, label, expect_error_substring):
    """把 document 写进临时 core 目录跑一遍;expect=None 表示应当全绿。"""
    tmp = tempfile.mkdtemp(prefix="oc-registry-")
    try:
        shutil.copy(os.path.join(api.CORE, api._REGISTRY_SCHEMA),
                    os.path.join(tmp, api._REGISTRY_SCHEMA))
        for name in os.listdir(api.CORE):
            if name.endswith(".schema.json"):
                shutil.copy(os.path.join(api.CORE, name), os.path.join(tmp, name))
        with open(os.path.join(tmp, api._REGISTRY_YAML), "w", encoding="utf-8") as stream:
            yaml.safe_dump(document, stream, allow_unicode=True, sort_keys=False)
        errors = api.validation_errors(core_dir=tmp)
        if expect_error_substring is None:
            assert not errors, "%s:应绿却红了 —— %s" % (label, errors)
            print("✓ 绿:%s" % label)
        else:
            hit = [e for e in errors if expect_error_substring in e]
            assert hit, "%s:应红却没报 %r —— 实际 %s" % (label, expect_error_substring, errors)
            print("✓ 红:%s" % label)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _selftest():
    base = _baseline()

    _run(base, "真注册表(基线)", None)

    doc = _baseline()
    doc["entries"].append(dict(doc["entries"][0]))
    _run(doc, "entry id 重复 → 红", "重复注册")

    doc = _baseline()
    doc["templates"].append(dict(doc["templates"][0]))
    _run(doc, "template name/uriTemplate 重复 → 红", "重复")

    doc = _baseline()
    doc["entries"][0]["reads_via"] = ["no-such-template"]
    _run(doc, "reads_via 死指针 → 红", "死指针")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("status") == "planned":
            entry.pop("note", None)
    _run(doc, "planned 缺 note → 红", "planned")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("form") == "doc":
            entry["schema"] = "no-such.schema.json"
            break
    _run(doc, "form:doc 的 schema 文件不存在 → 红", "不存在的文件")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("form") == "store":
            entry["dir"] = ["docs/x"]
            break
    _run(doc, "form:store 却带 dir → 红(判别式,不是留空)", "registry schema")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("tier") == 2 and entry.get("template"):
            entry["template"] = "templates/single/design-chapter.md"
            break
    _run(doc, "template 前缀与 tier 不符 → 红(目录不得与三档模型漂移)", "不得与三档模型漂移")

    doc = _baseline()
    for entry in doc["entries"]:
        if entry.get("tier") == 1:
            entry["harvest"] = "spec"
            break
    _run(doc, "tier 1 声明 harvest → 红(单期产物不能是关单去向)", "不能是关单去向")

    doc = _baseline()
    seen = [e for e in doc["entries"] if e.get("harvest")]
    seen[1]["harvest"] = seen[0]["harvest"]
    _run(doc, "harvest token 重复 → 红", "同时声明")

    doc = _baseline()
    doc["entries"][0]["tier"] = 0
    _run(doc, "tier 0 → 红(卡内归 Hermes,刻意不入表;加它必须先改 schema)", "registry schema")

    doc = _baseline()
    doc["templates"][0]["annotations"]["audience"] = ["robot"]
    _run(doc, "audience 越出 MCP 闭集 → 红", "registry schema")

    # 派生断言:harvest 闭集必须与三处历史硬编码一致 —— 合并不得悄悄改语义
    assert set(api.harvest_destinations()) == {"adr", "design", "learn", "todo", "research", "none"}
    assert api.long_term_destinations() == ("adr", "design", "learn", "research")
    print("✓ 派生:harvest 闭集与历史硬编码逐条一致")

    # 两面一协议可从 tier+form 无损复原 —— ADR 0061 规则零改动的机器证明
    assert api.doc_ids(tier=1) == {"spec", "plan", "report"}, api.doc_ids(tier=1)
    assert api.doc_ids(tier=2) == {"adr", "design", "product", "research", "runbook", "reference"}
    print("✓ 派生:doc_ids(tier=1|2) 精确复原旧的 plane:work|knowledge")

    print("\n== validate_registry selftest PASS ==")
    return 0


if __name__ == "__main__":
    sys.exit(_selftest() if "--selftest" in sys.argv else _real())
