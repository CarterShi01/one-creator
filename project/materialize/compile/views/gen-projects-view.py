#!/usr/bin/env python3
"""生成 project/.gen/projects.v1.json —— 声明层的扁平派生视图(对标 team 的 gen-roster-view.py)。

下游(dumper 的 projects 适配器 / cockpit 项目频道 / 各手物化器)读这一份,**不各自解析
project/core/**,避免在多处复刻归一逻辑(默认值 board=slug、exposure=private 只写一次)。

字段与 oc-cockpit/opc/contract/snapshot.ts 的 ProjectRecord 对齐 —— 但多带一个
`description`(路由面)。快照要不要放行 description 由 dumper/whitelist.py 决定,
不是本视图的事(本视图落在私域 repo 里,不出境)。

用法:python3 project/materialize/compile/views/gen-projects-view.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE
while os.path.basename(PROJECT) != "project" and PROJECT != os.path.dirname(PROJECT):
    PROJECT = os.path.dirname(PROJECT)
sys.path.insert(0, os.path.join(PROJECT, "materialize", "model"))
import project_resolver as pres  # noqa: E402


def build():
    views = pres.load_projects()
    out = {
        "schema_version": 1,
        "source": "project/core/<slug>.yaml",
        "projects": views,
    }
    # 目标层(ADR 0073)并进本视图,**不另建 goal/.gen/** —— goal 不物化到任何手,
    # 只被读;下游(dumper / checkup / 座舱)已经在读这一份,多开一个派生文件是多一处漂移。
    # goal/ 不在 → **不出 goals 键**(不是 []):缺席 = 该层尚未落地,空数组 = 声明了零个目标。
    goals = pres.load_goals()
    if goals is not None:
        # 按 budget 降序、同 budget 按 slug 升序 —— 稳定排序,防 diff 抖动。
        out["goals"] = sorted(goals, key=lambda g: (-int(g.get("budget") or 0), g.get("slug") or ""))
    return out


def main():
    out = build()
    gen_dir = os.path.join(PROJECT, ".gen")
    os.makedirs(gen_dir, exist_ok=True)
    path = os.path.join(gen_dir, "projects.v1.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    pub = sum(1 for p in out["projects"] if p.get("exposure") == "public")
    ng = len(out.get("goals") or []) if "goals" in out else None
    tail = f", {ng} goals" if ng is not None else ", goals 层未落地"
    print(f"✓ wrote {os.path.relpath(path, PROJECT)} — {len(out['projects'])} projects ({pub} public){tail}")


if __name__ == "__main__":
    main()
