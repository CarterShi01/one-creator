#!/usr/bin/env python3
"""carriers[] compiler: each domain's declarations → `context/.gen/carrier-catalog.yaml`.

A derived artifact must have a `--check` and must stay out of backups
(storage-plane.md §1 rule 1): in a backup it would be a second copy of the same
fact, and a restore would not know which to trust. Hence `context/.gen/` is
gitignored.

Usage:
  python3 context/materialize/compile/carriers.py           # regenerate
  python3 context/materialize/compile/carriers.py --check   # compare only; drift is red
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
        # The global view: how each thing reaches the LLM. Replaces the old
        #   index-tree entry-point listing, which retired with the tree.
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
