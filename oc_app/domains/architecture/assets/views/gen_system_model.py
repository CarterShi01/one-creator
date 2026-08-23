#!/usr/bin/env python3
"""Join existing declarations into one whole-system graph.

    architecture/core/axes.yaml       the only hand-written declaration added
    .gen/domain-surfaces.v2.json      compiled public surface of each Domain
    brain-mcp/app/semantic/cards/*    declared by each concept
    docs/design/*.md frontmatter      declared by each canon chapter
                    | join
    architecture/.gen/views/system-model.v1.json

This compiler produces no new facts. Every non-`axis` node carries a
`source_ref` back to its own declaring source, and every derived edge carries a
`why` naming the declaration and field it came from.

To change a citizen, edit its typed DomainDefinition/Manager and compile the
DomainSurface catalog. Never restate it here.

Usage:
    python3 architecture/views/gen_system_model.py           # generate
    python3 architecture/views/gen_system_model.py --check   # drift gate
"""

import glob
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
# This compiler moved with Architecture.  Its declarations and generated view
# are now domain-owned rather than living in a retired top-level root.
ARCH = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(ARCH)))
CORE = os.path.join(ARCH, "infrastructure", "declaration_data", "core")
OUT = os.path.join(ARCH, "infrastructure", "declaration_data", "views", "system-model.v1.json")

CARDS_GLOB = os.path.join(REPO, "brain-mcp", "app", "semantic", "cards", "*", "*.yaml")
DESIGN_GLOB = os.path.join(REPO, "docs", "design", "**", "*.md")


def _yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _rel(path):
    return os.path.relpath(path, REPO).replace(os.sep, "/")


def _frontmatter(path):
    """Read a markdown file's YAML frontmatter; missing or broken yields {}.

    One malformed design chapter must not break the whole graph — it just does
    not appear in it.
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

    # ── 1. Axes: the only kind that holds its own facts ─────────────────────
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

    # ── 2. Citizens, compiled from typed DomainDefinition/Manager source ────
    citizen_axis = {}
    for axis in axes:
        for citizen in axis.get("citizens") or []:
            citizen_axis[citizen] = axis["id"]

    surface_path = os.path.join(REPO, ".gen", "domain-surfaces.v2.json")
    surface_catalog = json.load(open(surface_path, encoding="utf-8"))
    sources.append(_rel(surface_path))
    for doc in surface_catalog.get("domains") or []:
        name = str(doc.get("ref") or "").removeprefix("domain://")
        cid = "citizen.%s" % name
        node(id=cid, kind="citizen", title=doc.get("title") or name,
             summary=doc.get("summary", ""), source_ref=_rel(surface_path),
             meta={"truth_kind": (doc.get("truth") or {}).get("kind")})
        if name in citizen_axis:
            edge(cid, "belongs_to", "axis.%s" % citizen_axis[name],
                 "axes.yaml: axes[].citizens[]")
        manager = (doc.get("operator") or {}).get("id")
        if manager:
            rid = "meta-role.%s" % manager
            if not any(n["id"] == rid for n in nodes):
                node(id=rid, kind="meta-role", title=manager,
                     summary="管 %s 的 meta role" % name,
                     source_ref="oc_app/roles/system/policies/%s.md" % manager)
            edge(rid, "manages", cid, "DomainSurface.operator")

    # ── 2b. Meta layer to citizens (`constrains` / `describes`) ─────────────
    #
    # Derived from `role`, never hard-coded by module name, so a new meta-spec
    # module gets these edges automatically. The two relations stay separate
    # because the division of labour is the part worth keeping:
    #   constrains — the citizen inherits it, load-bearing at import
    #   describes  — it reads the citizen, read-only
    _META_ROLE_REL = {"meta-spec": "constrains", "model": "describes"}
    citizen_ids = [n["id"] for n in nodes if n["kind"] == "citizen"]
    for module_node in [n for n in nodes if n["kind"] == "module"]:
        rel = _META_ROLE_REL.get((module_node.get("meta") or {}).get("role"))
        if not rel:
            continue
        for cid in citizen_ids:
            edge(module_node["id"], rel, cid,
                 "axes.yaml: modules[].role == %s" % (module_node["meta"] or {}).get("role"))

    # ── 3. Concepts, declared by semantic cards ─────────────────────────────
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
        # Concept-to-canon edges already live in each card's source_refs, so no
        # new declaration and no hand-copied mapping table in axes.yaml.
        for ref in card.get("source_refs") or []:
            if str(ref).startswith("docs/design/") and str(ref).endswith(".md"):
                card_canons.setdefault(cid, []).append(str(ref))
        for rel in ("part_of", "contains"):
            for target in ((card.get("relations") or {}).get(rel) or []):
                edge(cid, rel, target, "%s: relations.%s" % (_rel(path), rel))
    sources.append("brain-mcp/app/semantic/cards/")

    # ── 4. Canon chapters, declared by design frontmatter ───────────────────
    axis_canon = {a.get("canon"): "axis.%s" % a["id"] for a in axes if a.get("canon")}
    canon_by_file = {}
    for path in sorted(glob.glob(DESIGN_GLOB, recursive=True)):
        front = _frontmatter(path)
        canon = front.get("canon")
        if not canon or canon.startswith("<"):        # skip template placeholders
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

    # Concept to canon: link the design chapters a card's own source_refs point at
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
           "// 源:architecture/core/axes.yaml + DomainSurface v2 + 语义卡 + 设计章 frontmatter。\n"
           "// 重新生成:python3 architecture/views/gen_system_model.py\n"
           "// 漂移门:  python3 architecture/views/gen_system_model.py --check\n")


SCHEMA = os.path.join(CORE, "model.schema.json")


def schema_errors(model):
    """Structural validation against `core/model.schema.json`.

    `.gen/views/system-model.v1.json` is read in production by `architecture/api.py`
    and the three `architecture_*` tools, so its shape is an external contract.

    This and `validate_model.py` divide the work, and both are required:
      · here  — structure: required keys, `additionalProperties:false`, the
        shape of nodes and edges
      · there — meaning: every non-axis node must trace back to a declaring
        source, which is the only thing keeping architecture from becoming a
        fourth mother domain
    Correct structure can carry wrong meaning, and the reverse.

    A missing `jsonschema` is an environment failure, not an absence of errors:
    skipping silently would make this gate look permanently green in CI.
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
