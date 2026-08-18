#!/usr/bin/env python3
"""Gates for the ``system://`` locator index and its compiler.

These tests guard the three structural rules that keep the index from growing
back into the system model that was retired: no edges, whitelisted inputs, and
ambiguities reported rather than guessed.
"""
from __future__ import annotations

import asyncio
import json
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
REPO = BRAIN.parent
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(REPO))
import _paths  # noqa: F401,E402  (flat-import bootstrap, same as server.py)
import self_resources_api as SELF  # noqa: E402

COMPILER = runpy.run_path(str(BRAIN / "ops" / "compile-self-index.py"))
# 当前未解析的 join 数。这是棘轮:只许降,降了就把它跟下来。
#
# 19 → 14。两件事各贡献一半:
#   ① activity 域补齐了设计章与三张语义卡;
#   ② 编译器此前扫的是 `docs/design/*.md`,而章节早已住进按枝干分的子目录 ——
#      它只匹配到索引/词表/模板三个文件,于是**每一个域**都报「没有设计章声明它」。
#      改成 `docs/design/*/*.md` 之后那 11 条集体消失:它们不是被修好的,
#      是这个自检此前压根没看见过真东西。
# 剩下的 14 条是原本被这层盲区盖住的真实缺口(5 个域没有语义卡、3 张卡的 domain
# 不是 Domain id、6 篇 canon 没声明 domains),它们现在可见,可以逐条降下去。
AMBIGUITY_BASELINE = 14
PASSED: list[str] = []
FAILED: list[str] = []


class FakeMCP:
    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


async def _io(function, *args):
    return function(*args)


def check(name, condition, detail=""):
    (PASSED if condition else FAILED).append(name)
    print(("PASS " if condition else "FAIL ") + name + (f" — {detail}" if detail and not condition else ""))


def main() -> int:
    document = SELF.load()

    # -- 1. No edges. The retired system model's failure was a graph whose edges
    # were inferred; this index may only carry declared identifiers.
    forbidden = {"edges", "axes", "graph", "relations"}
    present = forbidden & set(document)
    check("索引不含推测出来的边", not present, f"found {sorted(present)}")
    entry_keys = {key for entry in document["entries"] for key in entry}
    check("条目不含边字段", not (forbidden & entry_keys),
          f"found {sorted(forbidden & entry_keys)}")

    try:
        import jsonschema
        schema = json.loads(
            (BRAIN / "app" / "semantic" / "schema" / "self-index.schema.json")
            .read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(schema)
        check("制品合 schema", not sorted(validator.iter_errors(document), key=str),
              str(sorted(validator.iter_errors(document), key=str)[:1]))
        with_edge = json.loads(json.dumps(document))
        with_edge["entries"][0]["edges"] = [{"to": "anything"}]
        check("schema 拒绝加边", bool(sorted(validator.iter_errors(with_edge), key=str)))
        with_axes = json.loads(json.dumps(document))
        with_axes["axes"] = []
        check("schema 拒绝加轴", bool(sorted(validator.iter_errors(with_axes), key=str)))
    except ImportError:  # pragma: no cover - jsonschema absent in minimal envs
        print("SKIP schema 校验(jsonschema 不可用)")

    # -- 2. Whitelisted inputs. Hand-writing a classification table to patch an
    # unresolved join must be structurally impossible, not merely discouraged.
    try:
        COMPILER["_read"]("architecture/core/axes.yaml")
        check("白名单外读取被拒", False, "read was allowed")
    except COMPILER["InputNotDeclared"]:
        check("白名单外读取被拒", True)
    check("白名单只含既有制品",
          all(COMPILER["_allowed"](source.split("*")[0].rstrip("/") or source)
              or "*" in source for source in COMPILER["SOURCES"]))

    # -- 3. Every entry can be walked back to the layer that owns it.
    missing = [entry["ref"] for entry in document["entries"]
               if not (REPO / entry["provenance"]["artifact"]).is_file()]
    check("每条 provenance 指向真实制品", not missing, f"{missing[:3]}")
    check("每条都有 provenance",
          all(entry.get("provenance", {}).get("pointer") for entry in document["entries"]))

    # -- 4. Freshness: a stale index is worse than none, because it answers.
    check("索引与源同步", COMPILER["main"](["--check"]) == 0)

    # -- 5. Views. The header stays small; slices are what make an answer cheap.
    head = SELF.header(document)
    check("header 不含 entries", "entries" not in head)
    check("header 列出每层入口",
          all(item["read"].startswith("system://layer/") for item in head["layers"]))
    sliced = sum(len(SELF.layer(document, item["id"])["entries"])
                 for item in document["layers"])
    check("分片之和等于全量", sliced == len(document["entries"]),
          f"{sliced} != {len(document['entries'])}")
    try:
        SELF.layer(document, "nope")
        check("未知分层被拒", False)
    except ValueError:
        check("未知分层被拒", True)

    # -- 6. Registration shape: two Resources, no tools, no principal scoping.
    mcp = FakeMCP()
    info = SELF.register(mcp, io=_io, principal="anyone", role="hand")
    check("注册两条 Resource",
          set(mcp.resources) == {"system://index", "system://layer/{layer}"},
          str(sorted(mcp.resources)))
    check("注册回执报告条目数", info["entries"] == len(document["entries"]))
    payload = json.loads(asyncio.run(mcp.resources["system://index"]()))
    check("index 可读且带 digest", payload["content_digest"].startswith("sha256:"))
    body = json.loads(asyncio.run(mcp.resources["system://layer/{layer}"]("L0")))
    check("layer 可读且只含该层",
          body["entries"] and all(e["layer"] == "L0" for e in body["entries"]))

    # -- 7. Ambiguities are data, not decoration: they must name a ref and a gap.
    check("ambiguity 形状完整",
          all(set(item) == {"ref", "gap"} for item in document["ambiguities"]))
    # A ratchet, not a threshold: connecting a join lowers this number and the
    # baseline follows it down; a new unresolved join raises it and fails here.
    # Without the ratchet "we will connect them later" quietly becomes "never".
    count = len(document["ambiguities"])
    check(f"未解析连接不增加(基线 {AMBIGUITY_BASELINE})", count <= AMBIGUITY_BASELINE,
          f"{count} > {AMBIGUITY_BASELINE}")
    if count < AMBIGUITY_BASELINE:
        print(f"NOTE 已降到 {count},把 AMBIGUITY_BASELINE 调到该值以锁住这次改进")

    print(f"\nself-index selftest: {len(PASSED)} 过 · {len(FAILED)} 败")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
