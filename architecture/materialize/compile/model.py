#!/usr/bin/env python3
"""把五份**已有**声明 join 成一张系统全景图。

    architecture/core/axes.yaml        ← 唯一新增的手写声明(6 根轴)
    <citizen>/domain.yaml              ← 一级公民自己声明的
    brain-mcp/app/semantic/cards/*     ← 概念自己声明的(29 张语义卡)
    docs/design/*.md 的 frontmatter    ← canon 章节自己声明的
                    ↓ join
    architecture/.gen/system-model.v1.json

## ★ 一条都不重抄

本编译器**不产生任何新事实** —— 每个非 `axis` 节点都带 `source_ref` 指回它自己的声明源,
每条推出来的边都带 `why` 说明它来自哪份声明的哪个字段。

改一个公民的 manager?改它的 `domain.yaml`,图自动跟着变。**不要来这里改第二遍。**

用法:
    python3 architecture/materialize/compile/model.py           # 生成
    python3 architecture/materialize/compile/model.py --check   # 漂移门
"""

import glob
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(ARCH)
CORE = os.path.join(ARCH, "core")
OUT = os.path.join(ARCH, ".gen", "system-model.v1.json")

CARDS_GLOB = os.path.join(REPO, "brain-mcp", "app", "semantic", "cards", "*", "*.yaml")
DESIGN_GLOB = os.path.join(REPO, "docs", "design", "*.md")


def _yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _rel(path):
    return os.path.relpath(path, REPO).replace(os.sep, "/")


def _frontmatter(path):
    """读 markdown 的 YAML frontmatter;没有 / 坏了 → {}(不抛)。

    一篇写坏的设计章不该让整张图编不出来 —— 它只是不进图。
    """
    try:
        with open(path, encoding="utf-8") as stream:
            text = stream.read()
    except OSError:
        return {}
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    try:
        loaded = yaml.safe_load(text[4:end])
    except Exception:          # noqa: BLE001
        return {}
    return loaded if isinstance(loaded, dict) else {}


def build():
    axes_doc = _yaml(os.path.join(CORE, "axes.yaml"))
    axes = axes_doc.get("axes") or []
    card_axis = axes_doc.get("card_domain_axis") or {}

    nodes, edges, sources = [], [], ["architecture/core/axes.yaml"]
    card_canons = {}

    def node(**kw):
        nodes.append(kw)

    def edge(src, rel, dst, why):
        edges.append({"from": src, "rel": rel, "to": dst, "why": why})

    # ── ① 轴(唯一自持事实的 kind)────────────────────────────────────────────
    for axis in axes:
        aid = "axis.%s" % axis["id"]
        node(id=aid, kind="axis", title=axis["name"],
             summary=axis.get("question", ""),
             meta={"ordinal": axis.get("ordinal"), "name_en": axis.get("name_en"),
                   "canon": axis.get("canon"), "note": axis.get("note")})
        for module in axis.get("modules") or []:
            mid = "module.%s" % module["path"].replace("/", ".")
            node(id=mid, kind="module", title=module["path"],
                 summary=module.get("note", ""),
                 source_ref=module["path"],
                 meta={"role": module.get("role")})
            edge(mid, "serves", aid, "axes.yaml: axes[].modules[]")

    # ── ② 一级公民(声明源:它自己的 domain.yaml)──────────────────────────────
    citizen_axis = {}
    for axis in axes:
        for citizen in axis.get("citizens") or []:
            citizen_axis[citizen] = axis["id"]

    for path in sorted(glob.glob(os.path.join(REPO, "*", "domain.yaml"))):
        doc = _yaml(path)
        name = doc.get("domain") or os.path.basename(os.path.dirname(path))
        cid = "citizen.%s" % name
        node(id=cid, kind="citizen", title=doc.get("title") or name,
             summary=doc.get("summary", ""), source_ref=_rel(path),
             meta={"truth_kind": (doc.get("truth") or {}).get("kind")})
        sources.append(_rel(path))
        if name in citizen_axis:
            edge(cid, "belongs_to", "axis.%s" % citizen_axis[name],
                 "axes.yaml: axes[].citizens[]")
        manager = (doc.get("manager") or {}).get("profile")
        if manager:
            rid = "meta-role.%s" % manager
            if not any(n["id"] == rid for n in nodes):
                node(id=rid, kind="meta-role", title=manager,
                     summary="管 %s 的 meta role" % name,
                     source_ref="team/core/roster.yaml")
            edge(rid, "manages", cid, "%s: manager.profile" % _rel(path))

    # ── ②b 元层 → 公民(`constrains` / `describes`)──────────────────────────
    #
    # `domain/` 与 `architecture/` 在图里此前只是 axis.declaration 下的普通 module,
    # 和别的落点目录一个待遇 —— 模型说不出它们**在公民之上**,于是 `impact()`
    # 答不出「改一个公民还要看谁的判据、谁的图会跟着变」。
    #
    # **按 `role` 推,不按模块名硬编码**:再来一个 meta-spec 模块自动就有这条边。
    # 两条边刻意分开,因为分工正是不该被抹掉的东西:
    #   constrains = 公民**继承**它(导入期承重)· describes = 它**读**公民(只读)
    _META_ROLE_REL = {"meta-spec": "constrains", "model": "describes"}
    citizen_ids = [n["id"] for n in nodes if n["kind"] == "citizen"]
    for module_node in [n for n in nodes if n["kind"] == "module"]:
        rel = _META_ROLE_REL.get((module_node.get("meta") or {}).get("role"))
        if not rel:
            continue
        for cid in citizen_ids:
            edge(module_node["id"], rel, cid,
                 "axes.yaml: modules[].role == %s" % (module_node["meta"] or {}).get("role"))

    # ── ③ 概念(声明源:语义卡)────────────────────────────────────────────────
    for path in sorted(glob.glob(CARDS_GLOB)):
        card = _yaml(path)
        cid = card.get("id")
        if not cid:
            continue
        node(id=cid, kind=card.get("kind") or "concept", title=card.get("title") or cid,
             summary=card.get("summary", ""), source_ref=_rel(path),
             status=card.get("implementation_status"),
             meta={"domain": card.get("domain"), "aliases": card.get("aliases") or []})
        axis_id = card_axis.get(card.get("domain"))
        if axis_id:
            edge(cid, "belongs_to", "axis.%s" % axis_id,
                 "axes.yaml: card_domain_axis[%s]" % card.get("domain"))
        # ★ 概念 → canon 的边**本来就在卡的 source_refs 里**(29 张有 23 张指着 docs/design/)。
        #   不需要新声明,也不需要在 axes.yaml 里手抄一张映射表 —— 读它就行。
        for ref in card.get("source_refs") or []:
            if str(ref).startswith("docs/design/") and str(ref).endswith(".md"):
                card_canons.setdefault(cid, []).append(str(ref))
        for rel in ("part_of", "contains"):
            for target in ((card.get("relations") or {}).get(rel) or []):
                edge(cid, rel, target, "%s: relations.%s" % (_rel(path), rel))
    sources.append("brain-mcp/app/semantic/cards/")

    # ── ④ canon 章节(声明源:设计章 frontmatter)──────────────────────────────
    axis_canon = {a.get("canon"): "axis.%s" % a["id"] for a in axes if a.get("canon")}
    canon_by_file = {}
    for path in sorted(glob.glob(DESIGN_GLOB)):
        front = _frontmatter(path)
        canon = front.get("canon")
        if not canon or canon.startswith("<"):        # 模板里的占位符不算
            continue
        nid = "canon.%s" % canon
        node(id=nid, kind="canon", title=front.get("title") or canon,
             summary=front.get("summary", ""), source_ref=_rel(path),
             status=front.get("status"))
        if canon in axis_canon:
            edge(nid, "canon_of", axis_canon[canon], "axes.yaml: axes[].canon")
        citizen = "citizen.%s" % canon
        if any(n["id"] == citizen for n in nodes):
            edge(nid, "canon_of", citizen, "canon 名与公民同名")
        canon_by_file[_rel(path)] = nid

    # 概念 → canon:把卡自己 source_refs 里指的设计章连起来
    for concept_id, files in card_canons.items():
        for design_file in files:
            target = canon_by_file.get(design_file)
            if target:
                edge(target, "canon_of", concept_id, "语义卡 source_refs 指向该设计章")
    sources.append("docs/design/*.md")

    counts = {}
    for item in nodes:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1

    return {"schema_version": 1,
            "generated_from": sorted(set(sources)),
            "counts": dict(sorted(counts.items())),
            "nodes": sorted(nodes, key=lambda n: (n["kind"], n["id"])),
            "edges": sorted(edges, key=lambda e: (e["rel"], e["from"], e["to"]))}


_HEADER = ("// ⚠️ 生成文件 —— 不要手改。\n"
           "// 源:architecture/core/axes.yaml + 各 domain.yaml + 语义卡 + 设计章 frontmatter。\n"
           "// 重新生成:python3 architecture/materialize/compile/model.py\n"
           "// 漂移门:  python3 architecture/materialize/compile/model.py --check\n")


SCHEMA = os.path.join(ARCH, "core", "model.schema.json")


def schema_errors(model):
    """产出对 `core/model.schema.json` 的结构校验。

    ★ 2026-08-11:此前**没有任何人执行这份 schema** —— 它只作为一个字符串出现在
    `manager.py` 的 `truth_extra_paths` 里(即"声明它属于本域的真相"),
    却没有一道闸真的跑它。而 `.gen/system-model.v1.json` 是**生产在读的**
    (`architecture/api.py` → 三个 `architecture_*` 工具),它的形状是对外契约。

    ⚠️ 与 `validate_model.py` 分工不同,两个都要:
      · 这里 = **结构**(必填键、`additionalProperties:false`、node/edge 的形状)
      · 那里 = **语义**(每个非 axis 节点必须追得到声明源 —— 那是 architecture
        不长成第四个母域的唯一保证)
    结构对了语义可以错,反过来也一样。

    `jsonschema` 缺席 = **环境故障**,不是"没有错误"(同 `infra/api.py` 的同名判断)——
    静默跳过会让这道闸在 CI 上看起来永远是绿的。
    """
    import jsonschema                                          # noqa: PLC0415
    with open(SCHEMA, encoding="utf-8") as stream:
        schema = json.load(stream)
    validator = jsonschema.Draft202012Validator(schema)
    return ["%s: %s" % (".".join(str(p) for p in error.path) or "<root>", error.message)
            for error in sorted(validator.iter_errors(model), key=lambda e: list(e.path))]


def render():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    model = build()
    text = json.dumps(model, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with open(OUT, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    return model


def main(argv):
    check = "--check" in argv
    model = build()
    problems = schema_errors(model)
    if problems:
        print("✗ system-model 不合 core/model.schema.json:")
        for problem in problems[:10]:
            print("   %s" % problem)
        return 1
    text = json.dumps(model, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if check:
        try:
            with open(OUT, encoding="utf-8") as stream:
                current = stream.read()
        except OSError:
            print("✗ %s 还没生成 —— 先跑一次不带 --check 的" % _rel(OUT))
            return 1
        if current != text:
            print("✗ system-model.v1.json 与声明漂了 —— 改了轴/公民/语义卡后必须重跑编译并提交产物")
            return 1
        print("✓ system-model.v1.json 与声明一致(%d 节点 · %d 边)"
              % (len(model["nodes"]), len(model["edges"])))
        return 0
    render()
    print("✓ 已生成 %s" % _rel(OUT))
    print("  · %d 节点 · %d 边" % (len(model["nodes"]), len(model["edges"])))
    for kind, count in model["counts"].items():
        print("      %-10s %d" % (kind, count))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
