#!/usr/bin/env python3
"""Birth-control gate for the whole-system model.

This module exists to hold exactly one rule:

    architecture/ declares only axes, open vocabulary, and classification edges;
    every non-axis node must trace to a Git-tracked declaring source elsewhere,
    and a node that cannot is not allowed to exist.

Without it, `architecture/` grows into a mother domain — a concrete thing that
starts containing things larger than itself. Architecture knows about everything
by nature, so it carries the highest risk of that.

Usage:
    python3 architecture/architecture-ops/validate_model.py
    python3 architecture/architecture-ops/validate_model.py --selftest
"""

import json
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.dirname(HERE)
ARCH = os.path.dirname(ASSETS)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(ARCH)))
CORE = os.path.join(ARCH, "infrastructure", "declaration_data", "core")
sys.path.insert(0, os.path.join(ASSETS, "views"))

import gen_system_model as compiler  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("  PASS " if cond else "  FAIL ") + desc
          + ("" if cond or got is None else " — %r" % (got,)))


def _vocab():
    with open(os.path.join(CORE, "vocabulary.yaml"), encoding="utf-8") as stream:
        doc = yaml.safe_load(stream) or {}
    kinds = {k["id"]: k for k in (doc.get("node_kinds") or [])}
    rels = {r["id"]: r for r in (doc.get("edge_rels") or [])}
    return kinds, rels


def _is_tracked_source(ref):
    """A local cache/empty directory is not a product declaration source."""
    completed = subprocess.run(
        ["git", "-C", REPO, "ls-files", "--error-unmatch", "--", ref],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return completed.returncode == 0


def _classification_errors(declared_pairs, surface_citizens):
    """The axis classification must be a total, one-to-one view of DomainSurface."""
    out = []
    by_citizen = {}
    for axis, citizen in declared_pairs:
        if citizen in by_citizen:
            out.append("公民 '%s' 同时归入轴 '%s' 与 '%s'" % (
                citizen, by_citizen[citizen], axis))
        else:
            by_citizen[citizen] = axis

    declared = set(by_citizen)
    actual = set(surface_citizens)
    for citizen in sorted(declared - actual):
        out.append("axes.yaml 登记了不存在于 DomainSurface 的公民:%s" % citizen)
    for citizen in sorted(actual - declared):
        out.append("DomainSurface 公民没有归入任何系统轴:%s" % citizen)
    return out


def classification_errors():
    with open(os.path.join(CORE, "axes.yaml"), encoding="utf-8") as stream:
        axes_doc = yaml.safe_load(stream) or {}
    declared_pairs = [
        (axis["id"], citizen)
        for axis in axes_doc.get("axes") or []
        for citizen in axis.get("citizens") or []
    ]

    capability_path = os.path.join(REPO, ".gen", "oc-app-capability-manifest.v2.json")
    with open(capability_path, encoding="utf-8") as stream:
        capabilities = json.load(stream)
    surface_citizens = sorted({
        str(item.get("contexture_ref") or "").split("/", 1)[0]
        for item in capabilities.get("operations") or []
        if "/" in str(item.get("contexture_ref") or "")
    })
    return _classification_errors(declared_pairs, surface_citizens)


def errors(graph=None, kinds=None, rels=None, source_is_tracked=None):
    """Pure rules, separated from disk reads so the selftest can corrupt inputs
    precisely. A gate without red cases is not a gate."""
    graph = compiler.build() if graph is None else graph
    if kinds is None or rels is None:
        kinds, rels = _vocab()
    source_is_tracked = source_is_tracked or _is_tracked_source
    out = []
    nodes = graph.get("nodes") or []
    index = {n["id"]: n for n in nodes}

    # Rule 1 (load-bearing): non-axis nodes need a source_ref to tracked product source.
    self_declared = {k for k, v in kinds.items() if v.get("self_declared")}
    for item in nodes:
        if item["kind"] in self_declared:
            continue
        ref = item.get("source_ref")
        if not ref:
            out.append("节点 '%s'(%s)没有 source_ref —— architecture 不许自持事实,"
                       "它必须追到别处的声明源" % (item["id"], item["kind"]))
        elif not os.path.exists(os.path.join(REPO, ref)):
            out.append("节点 '%s' 的 source_ref 指向不存在的文件:%s" % (item["id"], ref))
        elif not source_is_tracked(ref):
            out.append("节点 '%s' 的 source_ref 未进入 Git,可能只是本地缓存/残留:%s"
                       % (item["id"], ref))

    # Rule 2: ids are unique across the graph
    seen = set()
    for item in nodes:
        if item["id"] in seen:
            out.append("节点 id 重复:%s" % item["id"])
        seen.add(item["id"])

    # Rule 3: kinds and rels must be registered in the open vocabulary
    for item in nodes:
        if item["kind"] not in kinds:
            out.append("节点 '%s' 的 kind '%s' 没登记在 core/vocabulary.yaml"
                       % (item["id"], item["kind"]))
    for edge in graph.get("edges") or []:
        if edge["rel"] not in rels:
            out.append("边 '%s --%s--> %s' 的 rel 没登记在 core/vocabulary.yaml"
                       % (edge["from"], edge["rel"], edge["to"]))

    # Rule 4: both endpoints of an edge must be nodes that exist
    for edge in graph.get("edges") or []:
        for side in ("from", "to"):
            if edge[side] not in index:
                out.append("边 '%s --%s--> %s' 的 %s 端指向不存在的节点"
                           % (edge["from"], edge["rel"], edge["to"], side))

    # Rule 5: every axis needs a canon chapter, and that chapter must be in the graph
    for item in nodes:
        if item["kind"] != "axis":
            continue
        canon = (item.get("meta") or {}).get("canon")
        if not canon:
            out.append("轴 '%s' 没声明 canon —— 一根没有真相源章节的轴无从查证" % item["id"])
        elif ("canon.%s" % canon) not in index:
            out.append("轴 '%s' 的 canon '%s' 在 docs/design/ 里找不到(章节没了或 canon 字段改了)"
                       % (item["id"], canon))
    return out


def main(argv):
    if "--selftest" in argv:
        return _selftest()
    problems = errors()
    problems.extend(classification_errors())
    if problems:
        print("✗ 系统模型校验失败(%d 条):" % len(problems))
        for problem in problems:
            print("   -", problem)
        return 1
    graph = compiler.build()
    print("✓ 系统模型通过校验")
    print("  · %d 节点 · %d 边" % (len(graph["nodes"]), len(graph["edges"])))
    for kind, count in graph["counts"].items():
        print("      %-10s %d" % (kind, count))
    return 0


def _selftest():
    kinds, rels = _vocab()
    real = compiler.build()
    print("出生控制闸红绿例:")

    check("绿:真实模型零错", not errors(real, kinds, rels)
          and not classification_errors())

    ghost = {"schema_version": 1, "generated_from": [], "counts": {},
             "nodes": [{"id": "concept.x.y", "kind": "concept", "title": "无源之物"}],
             "edges": []}
    check("★ 红:非 axis 节点没有 source_ref(architecture 自持了事实)",
          any("不许自持事实" in e for e in errors(ghost, kinds, rels)))

    dead = {"schema_version": 1, "generated_from": [], "counts": {},
            "nodes": [{"id": "concept.x.y", "kind": "concept", "title": "t",
                       "source_ref": "no/such/file.yaml"}],
            "edges": []}
    check("红:source_ref 指向不存在的文件",
          any("不存在的文件" in e for e in errors(dead, kinds, rels)))

    local_only = {"schema_version": 1, "generated_from": [], "counts": {},
                  "nodes": [{"id": "concept.x.y", "kind": "concept", "title": "t",
                             "source_ref": "README.md"}],
                  "edges": []}
    check("★ 红:source_ref 只在本地存在、没有进入 Git",
          any("未进入 Git" in e for e in errors(
              local_only, kinds, rels, source_is_tracked=lambda _ref: False)))

    dup = {"schema_version": 1, "generated_from": [], "counts": {},
           "nodes": [{"id": "axis.a", "kind": "axis", "title": "t", "meta": {"canon": None}},
                     {"id": "axis.a", "kind": "axis", "title": "t", "meta": {"canon": None}}],
           "edges": []}
    check("红:节点 id 重复", any("id 重复" in e for e in errors(dup, kinds, rels)))

    bad_kind = {"schema_version": 1, "generated_from": [], "counts": {},
                "nodes": [{"id": "gizmo.x", "kind": "gizmo", "title": "t",
                           "source_ref": "README.md"}],
                "edges": []}
    check("红:用了没登记的 node kind", any("没登记" in e for e in errors(bad_kind, kinds, rels)))

    bad_rel = {"schema_version": 1, "generated_from": [], "counts": {},
               "nodes": [{"id": "axis.a", "kind": "axis", "title": "t",
                          "meta": {"canon": None}}],
               "edges": [{"from": "axis.a", "rel": "wat", "to": "axis.a"}]}
    check("红:用了没登记的 edge rel", any("没登记" in e for e in errors(bad_rel, kinds, rels)))

    dangling = {"schema_version": 1, "generated_from": [], "counts": {},
                "nodes": [{"id": "axis.a", "kind": "axis", "title": "t",
                           "meta": {"canon": None}}],
                "edges": [{"from": "axis.a", "rel": "serves", "to": "axis.nope"}]}
    check("红:边指向不存在的节点", any("不存在的节点" in e for e in errors(dangling, kinds, rels)))

    no_canon = {"schema_version": 1, "generated_from": [], "counts": {},
                "nodes": [{"id": "axis.a", "kind": "axis", "title": "t", "meta": {}}],
                "edges": []}
    check("红:轴没有 canon 章节", any("没声明 canon" in e for e in errors(no_canon, kinds, rels)))

    check("红:axes.yaml 登记了已经退役的幽灵公民",
          any("不存在于 DomainSurface" in e for e in _classification_errors(
              [("declaration", "architecture"), ("context", "ghost")],
              ["architecture"])))

    check("红:新 DomainSurface 公民没有归入任何系统轴",
          any("没有归入任何系统轴" in e for e in _classification_errors(
              [("declaration", "architecture")], ["architecture", "desk"])))

    print("\nselftest: %d 过 · %d 败" % (sum(_ok), len(_ok) - sum(_ok)))
    return 0 if all(_ok) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
