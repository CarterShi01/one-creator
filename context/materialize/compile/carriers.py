#!/usr/bin/env python3
"""carriers[] 编译器 —— 各 `domain.yaml` 的声明 → `context/.gen/carrier-catalog.yaml`(M5)。

    各 domain.yaml 的 carriers[]  ──编译──▶  context/.gen/carrier-catalog.yaml(派生物)
                                                  │
                                                  └──▶ context/core/context-registry.yaml
                                                       (兼容视图 —— ★ 本轮**未接**,见下)

★ **派生物必须有 `--check`,且不进备份**(storage-plane.md §1 规则 1):进了备份 =
  备份里有两份同一事实,恢复时不知道信哪份。故 `context/.gen/` 入 .gitignore。

## 本轮做到哪一步(诚实的边界)

`context-registry.yaml` **尚未**降为编译产物。原因不是没写编译器,是**它编不出来**:
注册表里有六个字段不在 carrier 的字段闭集里 ——

    kind · form · dir · template · harvest · note

它们既不在 §5 的 17 个契约字段里,也不在 §5.1 的 4 个登记字段里。要让 registry 成为
编译产物,得先裁决这六个字段的归属(补进登记字段组?还是 registry 保留一段
「非 carrier 的文种落点」?)。**在那之前把 registry 标成 generated 是撒谎** ——
它会让人以为改 domain.yaml 就能改 registry,而实际上六个字段改不动。

于是本轮只做**前半段**:出 `carrier-catalog.yaml` 这个派生物 + 它自己的漂移门。
后半段(registry 降级 + `git diff --exit-code -- context/core/context-registry.yaml`)
等那条裁决。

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
    roots = {}
    for item in items:
        if item.get("root"):
            roots["%s/%s" % (item.get("subject"), item.get("medium"))] = item.get("id")
    return {
        "schema_version": 1,
        "generated_from": sorted({i["domain"] + "/domain.yaml" for i in items}),
        "count": len(items),
        # 索引入口一览:每个 (subject, medium) 恰好一个根(context-layers.md §5.2)
        "roots": dict(sorted(roots.items())),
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
    for cell, root in catalog["roots"].items():
        print("  · 根 (%s) → %s" % (cell.replace("/", ", "), root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
