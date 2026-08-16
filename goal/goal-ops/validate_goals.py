#!/usr/bin/env python3
"""Shape validation for the goal declaration layer.

Two tables, one validator: areas and goals are parent and child layers of one
question, so they share a directory. Split across two top-level directories,
"every Goal must belong to an active Area" would need cross-directory validation,
which is where silent failures breed.

  · `core/areas.yaml` — areas never end; they hold `budget` and `standard`
  · `core/goals.yaml` — goals have an end; they hold `horizon` and `success`, and
    each requires a single-valued `area`

Thin: only what this layer can decide on its own.
  1. schema      — each table against its own schema
  2. unique slug — within each table
  3. at least one active area and one active goal
  4. cross-reference — `goals[].area` is in the areas closed set
  5. consistency — an active goal may not hang under an archived area
  6. budget sum in [95,105] (a soft gate, warning only)
  7. a `standard` still holding a TODO placeholder warns

Deliberately not done here (they belong to validate_projects.py): each project
having at least one active area, a project's area/goals references being in the
closed set, and no running project under an archived area. Those need the project
declarations too, and the declaration-vs-reality judgement can only live in one
place.

It lives in `goal-ops/` rather than `materialize/model/` because goal materializes
nothing: it projects to no hand and is only read. A `materialize/` that will never
hold a compiler makes the directory name promise something that does not exist.

Usage: python3 goal/goal-ops/validate_goals.py
Exit codes: 0 all green, 1 errors found.
"""
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
GOAL = os.path.dirname(HERE)
CORE = os.path.join(GOAL, "core")
DEFAULT_YAML = os.path.join(CORE, "goals.yaml")
AREAS_YAML = os.path.join(CORE, "areas.yaml")


def load(path=None):
    """Read goals.yaml into a dict. None when the file is absent, so the caller decides
    whether to skip or fail."""
    p = path or DEFAULT_YAML
    if not os.path.isfile(p):
        return None
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def goals(path=None):
    """All goal entries; [] when the file is absent. The only read point in this layer."""
    doc = load(path)
    return (doc or {}).get("goals", []) or []


def load_areas(path=None):
    """Read areas.yaml into a dict; None when the file is absent."""
    p = path or AREAS_YAML
    if not os.path.isfile(p):
        return None
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def areas(path=None):
    """All area entries; [] when the file is absent."""
    doc = load_areas(path)
    return (doc or {}).get("areas", []) or []


def _dup_check(items, label, errs):
    """Slugs are unique within this table."""
    seen = {}
    for i, it in enumerate(items):
        s = (it or {}).get("slug")
        if s is None:
            continue
        if s in seen:
            errs.append(f"[slug] {label} slug 重复:'{s}'(第 {seen[s] + 1} 条与第 {i + 1} 条)")
        seen[s] = i


def _class_invariants(errs):
    """Run `goal/model.py`'s field constraints and `@invariant`s.

    `Citizen.check()` runs only on the write path. The founder edits the YAML by
    hand, and that path goes through no tool, so this gate is the only post on it:
    the class constraints must run here too, or moving constraints into the class
    means nothing for hand edits.

    These assertions are pure Python and run on any machine, with no dependency on
    whether `jsonschema` is installed.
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
    class DeclarationRows:
        """Read-only adapter for validating hand-written declaration snapshots.

        Production still binds the same contracts to the center Object DB. This
        local adapter exists only so direct YAML edits pass through the Domain
        fields/invariants instead of requiring a production storage root.
        """

        label = "declaration://goal"

        def __init__(self, rows, key="slug"):
            self._rows = {str(row.get(key)): dict(row) for row in rows if row.get(key)}

        def rows(self):
            return [dict(row) for row in self._rows.values()]

        def get_row(self, key):
            row = self._rows.get(str(key))
            return dict(row) if row else None

    def with_center_metadata(rows, *, goal=False):
        """Fill fields owned by the center writer, not by repo declarations."""
        enriched = []
        for source in rows:
            row = dict(source)
            row.setdefault("owner_ref", "principal://founder")
            row.setdefault("revision", 1)
            row.setdefault("created_at", "1970-01-01T00:00:00Z")
            row.setdefault("updated_at", "1970-01-01T00:00:00Z")
            if goal:
                from domain import default_context_config
                row.setdefault("context", default_context_config(
                    memory_scopes=("project",), inheritance=("project",)))
            enriched.append(row)
        return enriched

    Area.__store__.bind(DeclarationRows(with_center_metadata(areas())))
    Goal.__store__.bind(DeclarationRows(with_center_metadata(goals(), goal=True)))
    for cls in (Area, Goal):
        cls.__store__.invalidate()
        errs.extend("[model] %s" % e for e in cls.check_all())


def main():
    errs, warns = [], []
    _class_invariants(errs)          # class constraints must run on the hand-edit path too

    # ── Areas table: the layer that never ends ──────────────────────────────
    adoc = load_areas()
    if adoc is None:
        print(f"✗ 找不到 {AREAS_YAML}(ADR 0076 领域层未装?)", file=sys.stderr)
        return 1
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

    # A placeholder standard means this area has no decidable health criterion yet.
    for a in ars:
        std = str((a or {}).get("standard") or "")
        if "TODO(" in std:
            warns.append(f"领域 '{(a or {}).get('slug')}' 的 standard 含 TODO(...) 占位 —— "
                         f"它是这个域唯一的健康判据,空着就无法回答「这个域现在好不好」")

    # ── Goals table: the layer that has an end ──────────────────────────────
    doc = load()
    if doc is None:
        print(f"✗ 找不到 {DEFAULT_YAML}", file=sys.stderr)
        return 1
    gs = doc.get("goals", []) or []
    _dup_check(gs, "goal", errs)

    act = [g for g in gs if (g or {}).get("status") == "active"]
    if not act:
        errs.append("[status] 至少需要 1 条 active 目标 —— 全部 done/dropped 时"
                    "领域下没有任何有终点的东西,只剩维持")

    # Cross-reference: goals[].area is in the areas closed set. It lives here
    #   rather than in validate_projects precisely because the two tables share a
    #   directory, so one validator can see both sides.
    for g in gs:
        slug = (g or {}).get("slug")
        ar = (g or {}).get("area")
        if not ar:
            continue                                   # already blocked by the schema (required)
        if ar not in a_all:
            errs.append(f"[area] 目标 '{slug}' 的 area '{ar}' 不在领域闭集内 —— "
                        f"闭集见 areas.yaml {sorted(a_all)}")
        elif (g or {}).get("status") == "active" and ar in a_archived:
            errs.append(f"[area] active 目标 '{slug}' 挂在已归档领域 '{ar}' 下 —— "
                        f"归档了还在追 = 声明与现实脱节"
                        f"(改挂别的领域,或把该领域改回 active)")

    # An orphan area is informational: a maintenance area legitimately has no
    # active goals under it.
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
