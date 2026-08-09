#!/usr/bin/env python3
"""carriers[] 编译器 —— 各 `domain.yaml` 的声明 → `context/.gen/carrier-catalog.yaml`(M5)。

    各 domain.yaml 的 carriers[]  ──编译──▶  context/.gen/carrier-catalog.yaml(派生物)

★ **派生物必须有 `--check`,且不进备份**(storage-plane.md §1 规则 1):进了备份 =
  备份里有两份同一事实,恢复时不知道信哪份。故 `context/.gen/` 入 .gitignore。

M6 后旧 registry 文件已退役;`entries()` 兼容视图由 `context/api.py` 从 carriers[] 派生,
读模板与 harvest_specials 住 `context/domain.yaml`。

用法:
  python3 context/materialize/compile/carriers.py           # 重新生成
  python3 context/materialize/compile/carriers.py --check   # 只比对,漂了即红(CI 用)
"""

import argparse
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(os.path.dirname(HERE))
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
sys.path.insert(0, REPO_ROOT)

from context import api  # noqa: E402

OUT = os.path.join(CONTEXT_DIR, ".gen", "carrier-catalog.yaml")

_BANNER = (
    "# ⚠️ 生成文件 —— 不要手改。\n"
    "# 源:各 <domain>/domain.yaml 的 carriers[](ADR 0100 ⑨:声明住 domain,context 只出 schema 与编译器)。\n"
    "# 重新生成:python3 context/materialize/compile/carriers.py\n"
    "# 漂移门:  python3 context/materialize/compile/carriers.py --check\n"
    "#\n"
    "# `tier` 是**派生**值(= f(subject, medium),context-ops/derive_tier.py 唯一实现),\n"
    "# 不是声明值 —— 想改它得改 (subject, medium),不是改这里(ADR 0100 ⑥)。\n"
    "# 本文件是**派生物**:可重建、**不进备份**(storage-plane.md §1 规则 1)。\n"
)


def build():
    items = api.carriers()
    by_exposure = {}
    for item in items:
        by_exposure.setdefault(item.get("exposure"), []).append(item.get("id"))
    return {
        "schema_version": 1,
        "generated_from": sorted({i["domain"] + "/domain.yaml" for i in items}),
        "count": len(items),
        # ★ 全局透视:每样东西**怎么到 LLM 手里**。
        #   取代了旧的 `roots`(索引树的入口一览)—— 树已随 2026-08-08 简化退役。
        "by_exposure": {k: sorted(v) for k, v in sorted(by_exposure.items())},
        "carriers": sorted(items, key=lambda i: (i.get("tier"), i.get("domain"), i.get("id"))),
    }


def render():
    return _BANNER + yaml.safe_dump(build(), allow_unicode=True, sort_keys=False, width=100)


def main():
    parser = argparse.ArgumentParser(description="编译 carrier-catalog.yaml")
    parser.add_argument("--check", action="store_true",
                        help="只比对不落盘;漂了即红(派生物必须有 --check)")
    args = parser.parse_args()

    errors = api.carrier_errors()
    if errors:
        print("✗ carriers 结构闸未过,拒绝编译(%d 条)—— 先修声明:" % len(errors))
        for error in errors:
            print("   -", error)
        return 1

    text = render()
    if args.check:
        try:
            with open(OUT, encoding="utf-8") as stream:
                current = stream.read()
        except OSError:
            print("✗ %s 不存在 —— 跑一次不带 --check 的编译" % os.path.relpath(OUT, REPO_ROOT))
            return 1
        if current != text:
            print("✗ carrier-catalog.yaml 与 domain.yaml 的声明漂了 —— "
                  "改了 carriers[] 后必须重跑编译并提交产物")
            return 1
        print("✓ carrier-catalog.yaml 与声明一致(%d 条)" % build()["count"])
        return 0

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    catalog = build()
    print("✓ 已生成 %s" % os.path.relpath(OUT, REPO_ROOT))
    print("  · %d 条 carrier,来自 %s" % (catalog["count"], " ".join(catalog["generated_from"])))
    for exposure, ids in catalog["by_exposure"].items():
        print("  · %-11s %s" % (exposure, " ".join(ids)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
