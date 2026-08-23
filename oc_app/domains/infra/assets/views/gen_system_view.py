#!/usr/bin/env python3
"""Infra declarations → the whole-system page (the AUTO block in the domain README).

The same relation as gen-adr-index / gen-design-index have to their own domains:
the list is the declaration, the view is its projection, and a CI diff holds it.

Usage: python3 oc_app/domains/infra/assets/views/gen_system_view.py
"""
import argparse
import os, re, sys

# oc_app/domains/infra/assets/<dir>/ → repo root
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
# Where the panorama lands: with the declarations it projects.
DOMAIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from oc_app.domains.infra.infrastructure.declarations import (   # noqa: E402
    InfraDeclarationRepository)
START = "<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->"
END = "<!-- SYSTEM-VIEW:END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)

LAYER_ORDER = ["host", "compose", "in-container", "remote-node", "data-store"]
LAYER_LABEL = {"host": "L0 宿主", "compose": "L1 常驻栈", "in-container": "L2 容器内动态",
               "remote-node": "L3 跨机节点", "data-store": "L4 数据/状态"}


def build(core_dir=None):
    objects = InfraDeclarationRepository(core=core_dir).resources()
    by_layer = {}
    for c in objects:
        by_layer.setdefault(c.get("layer", "?"), []).append(c)
    out = []
    for layer in LAYER_ORDER + [l for l in by_layer if l not in LAYER_ORDER]:
        rows = by_layer.get(layer)
        if not rows:
            continue
        out.append(f"### {LAYER_LABEL.get(layer, layer)}")
        out.append("")
        out.append("| 对象 | 类型 | 域 | 关键 | 声明处 | 恢复 |")
        out.append("|---|---|---|---|---|---|")
        for c in sorted(rows, key=lambda x: x.get("name", "")):
            crit = "★" if c.get("critical") else ""
            decl = c.get("declared_in") or "—"
            rec = (c.get("recovery") or {}).get("how", "—")
            out.append(f"| `{c.get('name')}` | {c.get('category','')} | {c.get('area','')} | {crit} | {decl} | {rec} |")
        out.append("")
    n = len(objects)
    ncrit = sum(1 for c in objects if c.get("critical"))
    return "\n".join(out).rstrip(), n, ncrit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("core_dir", nargs="?")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    core_dir = args.core_dir
    block, n, ncrit = build(core_dir)
    wrapped = f"{START}\n{block}\n{END}"
    readme = os.path.join(DOMAIN, "README.md")
    header = ("# Infra — 系统跑在什么之上\n\n"
              "> ★下方全景自动生成★(`assets/views/gen_system_view.py`,勿手编)= 声明投影。\n"
              "> 模型见 [`docs/design/6-infra/infra.md`](../../../docs/design/6-infra/infra.md);"
              "体检 `infra/governance/doctor.py`。\n")
    if os.path.isfile(readme):
        text = open(readme, encoding="utf-8").read()
        new = BLOCK_RE.sub(lambda _: wrapped, text) if BLOCK_RE.search(text) \
            else header + "\n" + wrapped + "\n"
    else:
        new = header + "\n" + wrapped + "\n"
    if args.check:
        current = open(readme, encoding="utf-8").read() if os.path.isfile(readme) else None
        if current != new:
            raise SystemExit("FAIL Infra system view is stale; run oc_app/domains/infra/assets/views/gen_system_view.py")
        print("PASS Infra system view is current")
        return
    open(readme, "w", encoding="utf-8").write(new)
    print(f"✓ 写出 {readme}(系统全景 {n} 对象,{ncrit} 关键)")


if __name__ == "__main__":
    main()
