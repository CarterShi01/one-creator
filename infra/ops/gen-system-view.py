#!/usr/bin/env python3
"""gen-system-view.py — infra/system.yaml → 系统全景一页(infra/README.md 的 AUTO 区块)。

等价 gen-adr-index / gen-design-index 之于各自域:清单是声明,视图是它的投影。CI diff 守。
用法:python3 infra/ops/gen-system-view.py   (默认仓库根的 infra/system.yaml)
Deps: PyYAML。
"""
import os, re, sys

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML")

HERE = os.path.dirname(os.path.abspath(__file__))
INFRA = os.path.dirname(HERE)
START = "<!-- SYSTEM-VIEW:START (auto, gen-system-view.py) -->"
END = "<!-- SYSTEM-VIEW:END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)

LAYER_ORDER = ["host", "compose", "in-container", "remote-node", "data-store"]
LAYER_LABEL = {"host": "L0 宿主", "compose": "L1 常驻栈", "in-container": "L2 容器内动态",
               "remote-node": "L3 跨机节点", "data-store": "L4 数据/状态"}


def build(system_yaml):
    d = yaml.safe_load(open(system_yaml, encoding="utf-8")) or {}
    comps = d.get("components", []) or []
    by_layer = {}
    for c in comps:
        by_layer.setdefault(c.get("layer", "?"), []).append(c)
    out = []
    for layer in LAYER_ORDER + [l for l in by_layer if l not in LAYER_ORDER]:
        rows = by_layer.get(layer)
        if not rows:
            continue
        out.append(f"### {LAYER_LABEL.get(layer, layer)}")
        out.append("")
        out.append("| 组件 | 域 | 关键 | 声明处 | 恢复 |")
        out.append("|---|---|---|---|---|")
        for c in sorted(rows, key=lambda x: x.get("name", "")):
            crit = "★" if c.get("critical") else ""
            decl = c.get("declared_in") or "—"
            rec = (c.get("recovery") or {}).get("how", "—")
            out.append(f"| `{c.get('name')}` | {c.get('area','')} | {crit} | {decl} | {rec} |")
        out.append("")
    n = len(comps)
    ncrit = sum(1 for c in comps if c.get("critical"))
    return "\n".join(out).rstrip(), n, ncrit


def main():
    sy = sys.argv[1] if len(sys.argv) > 1 else os.path.join(INFRA, "system.yaml")
    block, n, ncrit = build(sy)
    wrapped = f"{START}\n{block}\n{END}"
    readme = os.path.join(INFRA, "README.md")
    header = ("# infra/ — 系统拓扑(build · compose · deploy · operate)\n\n"
              "> ★全景自动生成★(`infra/ops/gen-system-view.py`,勿手编)= `system.yaml` 投影。\n"
              "> 模型见 [`../docs/design/system-topology.md`](../docs/design/system-topology.md);体检 `infra/ops/doctor.py`。\n")
    if os.path.isfile(readme):
        text = open(readme, encoding="utf-8").read()
        new = BLOCK_RE.sub(lambda _: wrapped, text) if BLOCK_RE.search(text) \
            else header + "\n" + wrapped + "\n"
    else:
        new = header + "\n" + wrapped + "\n"
    open(readme, "w", encoding="utf-8").write(new)
    print(f"✓ 写出 {readme}(系统全景 {n} 组件,{ncrit} 关键)")


if __name__ == "__main__":
    main()
