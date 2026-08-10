#!/usr/bin/env python3
"""validate_goals.py — goal 声明层的形校验(ADR 0073 建,ADR 0076 扩成两表)。

**两张表,一个校验器**(ADR 0076 裁决 A:领域与目标是同一问句的父子两层,
不拆成两个顶级目录 —— 否则『每个 Goal 必须属于一个 active Area』要跨目录校验,
正是 ADR 0069 §8.3 那类静默失败的温床):

  · `core/areas.yaml` 领域 —— 永不结束,持 `budget`(配额)与 `standard`(什么算健康)
  · `core/goals.yaml` 目标 —— 有终点,持 `horizon` 与 `success`,每条必填单值 `area`

**薄。** 只做本层自己能判定的事:
  1. schema      —— 两表各过自己的 schema
  2. slug 唯一   —— 各表内部
  3. 至少 1 条 active area / active goal
  4. **交叉引用** —— `goals[].area` ∈ areas 闭集(同目录,所以归这里)
  5. **进行不一致** —— active goal 不得挂在 archived area 下
  6. budget 求和 ∈ [95,105](软门,只警告)
  7. `standard` 含 TODO(...) 占位 → warning(同 project 的 description 纪律)

**刻意不做**的跨文件校验(它们归 project/materialize/model/validate_projects.py):
  · 每个项目至少挂 1 个 active area
  · project 的 area / goals[] 引用在闭集内
  · archived area 下不许有 running 项目
理由:那些要同时拿到 project 声明与 goal 声明,归"两份名册对账"那道既有的闸,
不在这里复制一份(声明↔现实一致的判断只能有一个地方,否则两处各说各话)。

**为什么住 `goal-ops/` 而不是 `materialize/model/`**(对比 team/project 的 validator 位置):
`materialize` 这个名字承诺的是「把声明编译、投影到各手」—— team 把 roster 物化成 profiles,
project 物化到 `.oc/` 与规则文件。**goal 什么都不物化**:它不投影到任何手,只被读
(被 validate_projects 读来校验引用、被 gen-projects-view 读来并进派生视图、
被 checkup 读来算错配度)。建一个永远不会装编译器的 `materialize/`,
是让目录名承诺一个不存在的东西 —— 声明↔现实漂移的一种。
故 goal 只有两层:`core/`(声明)+ `goal-ops/`(治理工具),同构于 `team/team-ops/`。

用法:python3 goal/goal-ops/validate_goals.py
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
AREAS_YAML = os.path.join(CORE, "areas.yaml")
AREAS_SCHEMA = os.path.join(CORE, "areas.schema.json")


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


def load_areas(path=None):
    """读 areas.yaml → dict。文件不存在返回 None。"""
    p = path or AREAS_YAML
    if not os.path.isfile(p):
        return None
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def areas(path=None):
    """全部领域条目(list)。文件不存在 → []。"""
    doc = load_areas(path)
    return (doc or {}).get("areas", []) or []


def _schema_check(doc, schema_path, label, errs, warns):
    """过 JSON Schema。jsonschema 未装 → 降级为 warning(不阻断,同原行为)。"""
    try:
        import jsonschema
    except ImportError:
        warns.append(f"jsonschema 未装,跳过 {label} 的 schema 校验")
        return
    try:
        schema = json.load(open(schema_path, encoding="utf-8"))
    except Exception as e:
        errs.append(f"[schema] {os.path.basename(schema_path)} 读不了:{e}")
        return
    try:
        jsonschema.validate(doc, schema)
    except Exception as e:
        errs.append(f"[schema] {label} 不过 {os.path.basename(schema_path)}:"
                    f"{str(e).splitlines()[0]}")


def _dup_check(items, label, errs):
    """slug 在本表内唯一。"""
    seen = {}
    for i, it in enumerate(items):
        s = (it or {}).get("slug")
        if s is None:
            continue
        if s in seen:
            errs.append(f"[slug] {label} slug 重复:'{s}'(第 {seen[s] + 1} 条与第 {i + 1} 条)")
        seen[s] = i


def _class_invariants(errs):
    """跑 `goal/model.py` 的字段约束与 `@invariant`(ADR 0103)。

    为什么加在这里:`Citizen.check()` 只在**写路径**跑(工具写完立刻验、红则回滚)。
    但创始人是**手改 YAML** 的 —— 那条路径不经过任何工具。本闸是那条路径上唯一的岗,
    所以类的约束必须在这里也跑一遍,否则「约束搬进了类」对手改就等于没搬。

    ⚠️ 本机没装 `jsonschema` 时 `_schema_check` 会整段跳过;这些断言是纯 Python,
    **任何机器上都跑**。见 brief §0.4。
    """
    import os
    import sys as _sys
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if repo not in _sys.path:
        _sys.path.insert(0, repo)
    try:
        from goal.model import Area, Goal
    except ImportError as error:                       # pragma: no cover
        errs.append("[model] goal/model.py 导入失败:%s" % error)
        return
    for cls in (Area, Goal):
        cls.__store__.invalidate()
        errs.extend("[model] %s" % e for e in cls.check_all())


def main():
    errs, warns = [], []
    _class_invariants(errs)          # ADR 0103:类的约束在手改路径上也要跑

    # ── 领域表(areas.yaml)—— 永不结束的那一层 ───────────────────────────────
    adoc = load_areas()
    if adoc is None:
        print(f"✗ 找不到 {AREAS_YAML}(ADR 0076 领域层未装?)", file=sys.stderr)
        return 1
    _schema_check(adoc, AREAS_SCHEMA, "areas.yaml", errs, warns)

    ars = adoc.get("areas", []) or []
    _dup_check(ars, "area", errs)

    a_active = [a for a in ars if (a or {}).get("status") == "active"]
    a_all = set((a or {}).get("slug") for a in ars if (a or {}).get("slug"))
    a_archived = set((a or {}).get("slug") for a in ars
                     if (a or {}).get("status") == "archived")
    if not a_active:
        errs.append("[status] 至少需要 1 条 active 领域 —— 全部 paused/archived 时"
                    "注意力没有分母,FocusFrame 与错配度都算不出来")

    bsum = sum(int((a or {}).get("budget") or 0) for a in a_active)
    if a_active and not (95 <= bsum <= 105):
        warns.append(f"active 领域的 budget 之和 = {bsum}(应 ≈100)—— 注意力配额没配平")

    # standard 占位:同 project 的 description 纪律 —— 占位 = 这个领域还没有可判定的健康标准。
    for a in ars:
        std = str((a or {}).get("standard") or "")
        if "TODO(" in std:
            warns.append(f"领域 '{(a or {}).get('slug')}' 的 standard 含 TODO(...) 占位 —— "
                         f"它是这个域唯一的健康判据,空着就无法回答「这个域现在好不好」")

    # ── 目标表(goals.yaml)—— 有终点的那一层 ────────────────────────────────
    doc = load()
    if doc is None:
        print(f"✗ 找不到 {DEFAULT_YAML}", file=sys.stderr)
        return 1
    _schema_check(doc, SCHEMA, "goals.yaml", errs, warns)

    gs = doc.get("goals", []) or []
    _dup_check(gs, "goal", errs)

    act = [g for g in gs if (g or {}).get("status") == "active"]
    if not act:
        errs.append("[status] 至少需要 1 条 active 目标 —— 全部 done/dropped 时"
                    "领域下没有任何有终点的东西,只剩维持")

    # ★ 交叉引用:goals[].area ∈ areas 闭集。
    #   这条住在这里而不是 validate_projects,正是 ADR 0076 裁决 A 的理由:
    #   两张表同目录 → 一个校验器就能拿到两边,不用跨目录。
    for g in gs:
        slug = (g or {}).get("slug")
        ar = (g or {}).get("area")
        if not ar:
            continue                                   # schema 已拦(required)
        if ar not in a_all:
            errs.append(f"[area] 目标 '{slug}' 的 area '{ar}' 不在领域闭集内 —— "
                        f"闭集见 areas.yaml {sorted(a_all)}")
        elif (g or {}).get("status") == "active" and ar in a_archived:
            errs.append(f"[area] active 目标 '{slug}' 挂在已归档领域 '{ar}' 下 —— "
                        f"归档了还在追 = 声明与现实脱节"
                        f"(改挂别的领域,或把该领域改回 active)")

    # 孤儿领域只是信息:一个 active 领域下没有任何 active 目标 —— 维持型领域合法地如此。
    with_goal = set((g or {}).get("area") for g in act if (g or {}).get("area"))
    bare = sorted(set(a["slug"] for a in a_active if a.get("slug")) - with_goal)
    if bare:
        warns.append(f"下面的 active 领域没挂任何 active 目标:{bare} —— "
                     f"维持型领域允许如此(只看 standard),但它们不会产生可完成的节奏")

    for w in warns:
        print(f"⚠ {w}")
    for e in errs:
        print(f"✗ {e}", file=sys.stderr)
    if errs:
        print(f"\n{len(errs)} 个错误,{len(warns)} 个警告", file=sys.stderr)
        return 1
    print(f"\n✓ areas: {len(ars)} 条(active {len(a_active)}),budget 合计 {bsum}"
          f" | goals: {len(gs)} 条(active {len(act)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
