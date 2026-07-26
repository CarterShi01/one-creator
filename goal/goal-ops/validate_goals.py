#!/usr/bin/env python3
"""validate_goals.py — goal 声明层的形校验(ADR 0073)。

**薄。** 只做三件事,跨文件的事一律不碰:
  1. schema  —— 过 goal/core/goals.schema.json
  2. slug 唯一
  3. 至少 1 条 status: active

**刻意不做**的跨文件校验(它们归 project/materialize/model/validate_projects.py 第 9-12 条):
  · 每个项目至少挂 1 个 active goal
  · project 的 goals[] 引用在闭集内
  · active budget 之和 ∈ [95,105]
  · archived 目标下不许有 running 项目
理由:那些要同时拿到 project 声明与 goal 声明,归"两份名册对账"那道既有的闸,
不在这里复制一份(声明↔现实一致的判断只能有一个地方,否则两处各说各话)。

**为什么住 `goal-ops/` 而不是 `materialize/model/`**(对比 team/project 的 validator 位置):
`materialize` 这个名字承诺的是「把声明编译、投影到各手」—— team 把 roster 物化成 profiles,
project 物化到 `.oc/` 与规则文件。**goal 什么都不物化**:它不投影到任何手,只被读
(被 validate_projects 读来校验引用、被 gen-projects-view 读来并进派生视图、
被 checkup 读来算错配度)。建一个永远不会装编译器的 `materialize/`,
是让目录名承诺一个不存在的东西 —— 声明↔现实漂移的一种。
故 goal 只有两层:`core/`(声明)+ `goal-ops/`(治理工具),同构于 `team/team-ops/`。

用法:python3 goal/goal-ops/validate_goals.py [goals.yaml]
退出码:0 = 全绿;1 = 有错。
"""
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
GOAL = os.path.dirname(HERE)
CORE = os.path.join(GOAL, "core")
DEFAULT_YAML = os.path.join(CORE, "goals.yaml")
SCHEMA = os.path.join(CORE, "goals.schema.json")


def load(path=None):
    """读 goals.yaml → dict。文件不存在返回 None(调用方决定是跳过还是报错)。"""
    p = path or DEFAULT_YAML
    if not os.path.isfile(p):
        return None
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def goals(path=None):
    """全部目标条目(list)。文件不存在 → []。这是本层的唯一读点。"""
    doc = load(path)
    return (doc or {}).get("goals", []) or []


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_YAML
    errs, warns = [], []

    doc = load(path)
    if doc is None:
        print(f"✗ 找不到 {path}", file=sys.stderr)
        return 1

    # 1. schema
    try:
        import jsonschema
        schema = json.load(open(SCHEMA, encoding="utf-8"))
        try:
            jsonschema.validate(doc, schema)
        except Exception as e:
            errs.append(f"[schema] 不过 goals.schema.json:{str(e).splitlines()[0]}")
    except ImportError:
        warns.append("jsonschema 未装,跳过 schema 校验")
    except Exception as e:
        errs.append(f"[schema] goals.schema.json 读不了:{e}")

    gs = doc.get("goals", []) or []

    # 2. slug 唯一
    seen = {}
    for i, g in enumerate(gs):
        s = (g or {}).get("slug")
        if s is None:
            continue
        if s in seen:
            errs.append(f"[slug] slug 重复:'{s}'(第 {seen[s] + 1} 条与第 {i + 1} 条)")
        seen[s] = i

    # 3. 至少 1 条 active
    act = [g for g in gs if (g or {}).get("status") == "active"]
    if not act:
        errs.append("[status] 至少需要 1 条 active 目标 —— 全部 paused/archived 时"
                    "注意力没有分母,FocusFrame 与错配度都算不出来")

    bsum = sum(int((g or {}).get("budget") or 0) for g in act)

    for w in warns:
        print(f"⚠ {w}")
    for e in errs:
        print(f"✗ {e}", file=sys.stderr)
    if errs:
        print(f"\n{len(errs)} 个错误,{len(warns)} 个警告", file=sys.stderr)
        return 1
    print(f"\n✓ goals: {len(gs)} 条(active {len(act)}),budget 合计 {bsum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
