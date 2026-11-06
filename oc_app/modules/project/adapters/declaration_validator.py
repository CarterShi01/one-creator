#!/usr/bin/env python3
"""Project declaration consistency adapter used by CI and portfolio review.

Writes "declaration and reality agree, or the compile fails" as runnable
invariants. Drift exits non-zero.

Invariants:
  1. schema        — each <slug>.yaml satisfies the Project class's constraints
  2. filename=slug — the filename stem equals the declared slug
  3. closed tags — category:* from Project's registry; division:* from Team's
                   organization tree
  4. type roles — every Project Type resolves to an existing Team Role
  5. cross-consistency — the project-axis values in team's labels are a subset of
                     the slugs declared here, so team's hand-copied roster is
                     pinned to the declaration layer
  6. non-placeholder description — warning: a `TODO(...)` placeholder means this
                     project is effectively invisible to the dispatcher
  7. exposure notice — warning: `public` is a one-way door, surfaced every CI run
  8. undeclared project — warning: registered in Storage but not declared here
  9. parent exists — every declared parent is another Project
 10. acyclic tree — following parent pointers always terminates
 11. active ancestry — an active Project cannot live below an archived parent

Usage: python3 tools/project/validate_declarations.py
"""
import os
import re
import sys

from .declarations import catalog as pres  # noqa: E402

CORE = pres.core_dir()


def configure_declarations(view) -> None:
    """Inject the fully wired declaration view at the composition edge."""
    global pres, CORE
    pres = view
    CORE = pres.core_dir()


def _storage():
    try:
        import storage
    except ModuleNotFoundError:
        # An external Agent may run the read-only declaration/portfolio tools without the
        # Storage implementation mounted.  The two runtime cross-checks below
        # then explicitly skip; declaration validation itself stays available.
        return None
    return storage if storage.configured() else None


def _materialized_projects():
    """Project directories materialized on this machine; None skips invariant 8."""
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        d = os.fspath(storage.collection_path("project.registry"))
        if not os.path.isdir(d):
            return None
        return set(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
    return None


def _project_cls():
    """Lazy import keeps declaration-only validation inexpensive."""
    from oc_app.modules.project.domain import Project             # noqa: PLC0415
    return Project


def _declaration_shape_row(rec):
    """Adapt a slow-changing repo declaration to the central Project contract.

    ``project/core`` deliberately does not persist central-store custody fields.
    Shape validation still uses the Project class as its single source; this
    adapter fills only those boundary-owned values.
    """
    row = dict(rec or {})
    row.setdefault("owner_ref", "principal://founder")
    row.setdefault("revision", 1)
    row.setdefault("created_at", "1970-01-01T00:00:00Z")
    row.setdefault("updated_at", "1970-01-01T00:00:00Z")
    return row


def _f(code, level, detail, slug=None):
    """One finding. `code` is a stable identifier that downstream consumers reference
    instead of parsing the message. Give a new check a new code; never reuse one."""
    return {"code": code, "level": level, "slug": slug, "detail": detail}


def check():
    """Run every invariant and return the findings. Prints nothing, exits nothing.

    The reusable entry point: `main()` renders it for the CLI and the checkup uses
    it as a sensor. One implementation with two consumers is one less place to
    drift than having checkup copy the checks.

    level: `error` (blocking, rc=1) / `warn` (non-blocking) / `info`.
    """
    out = []
    raw = pres.load_raw()
    if not raw:
        return [_f("S1-no-declarations", "error", "project/core/ 下没有任何项目声明")]

    # 1. Shape, judged by the `Project` class rather than a JSON Schema file.
    #
    # This changed the gate's reliability, not just its implementation. The old path
    # logged a warning and skipped the whole section when `import jsonschema`
    # failed, so on any machine without it the schema check never actually ran while
    # CI stayed green — "dependency missing" and "data is legal" collapsed into one
    # result.
    #
    # `Project.check()` needs only stdlib + PyYAML and runs everywhere, so the gate
    # goes from "might have run" to "definitely ran". Coverage is proved by
    # `project/project-ops/selftest_schema_coverage.py`.
    for stem, rec in raw:
        try:
            # This phase proves one row's shape. Tree-wide checks follow below.
            _project_cls().model_validate(_declaration_shape_row(rec))
            problems = []
        except Exception as e:                                    # noqa: BLE001
            out.append(_f("S1-schema", "error",
                          f"{stem}.yaml 读不成一条 Project:{e}", stem))
            continue
        for problem in problems:
            out.append(_f("S1-schema", "error", f"{stem}.yaml {problem}", stem))

    # 2. filename == slug, and slug shape
    for stem, rec in raw:
        slug = rec.get("slug")
        if slug != stem:
            out.append(_f("S1-naming", "error",
                          f"{stem}.yaml 的 slug='{slug}' 与文件名不一致(两处真相会漂移)", stem))
        if slug and not re.match(pres.SLUG_RE, str(slug)):
            out.append(_f("S1-naming", "error",
                          f"slug '{slug}' 不合 SLUG_RE(与公网 apply.py 同一条正则)", stem))

    views = pres.load_projects()

    # 3. closed tag namespaces. Tags remain inert metadata; only the two
    # long-established vocabularies get typo protection.
    dims = pres.load_labels()
    cats = set((dims.get("category", {}) or {}).get("values", []) or [])
    for v in views:
        values = [tag.split(":", 1)[1] for tag in v.get("tags", [])
                  if tag.startswith("category:")]
        for c in values:
            if c in cats:
                continue
            out.append(_f("S1-label", "error",
                          f"tag 'category:{c}' 不在 Project 标签值域 {sorted(cats)}",
                          v["slug"]))

    divs = pres.team_divisions()
    if divs is None:
        out.append(_f("S1-label-skipped", "warn", "Team 声明不可达,跳过 division 值域校验"))
    else:
        for v in views:
            values = [tag.split(":", 1)[1] for tag in v.get("tags", [])
                      if tag.startswith("division:")]
            for d in values:
                if d in divs:
                    continue
                out.append(_f("S1-label", "error",
                              f"tag 'division:{d}' 不在 Team 的组织树里", v["slug"]))

    # 4. Project Types are executable contracts and must resolve to Team Roles.
    role_names = pres.team_role_names()
    if role_names is None:
        out.append(_f("S1-type-role-skipped", "warn",
                      "Team 声明不可达,跳过 Project Type Role 完整性校验"))
    else:
        for v in views:
            missing = sorted(set(v.get("types", [])) - role_names)
            if missing:
                out.append(_f(
                    "S1-type-role", "error",
                    f"Project Types {missing} 没有对应的 Team Role；Type 必须可执行，不能降级为 Tag",
                    v["slug"],
                ))

    # 5. cross-consistency: team's project axis is a subset of what is declared here
    axis = pres.team_project_axis()
    declared = pres.active_slugs()
    if axis is None:
        out.append(_f("S1-cross-skipped", "warn", "Team 声明不可达,跳过 project 轴对账"))
    else:
        missing = axis - declared
        if missing:
            out.append(_f("S1-cross-axis", "error",
                          f"Team labels.yaml 的 project 轴有 {sorted(missing)},"
                          f"但 Project 声明无对应条目 —— 补项目声明或从 Team 轴删掉"))
        extra = declared - axis
        if extra:
            out.append(_f("S1-cross-axis-extra", "warn",
                          f"已声明但 Team labels.yaml 的 project 轴没登记:{sorted(extra)}"
                          f" —— team 侧资源无法按 project 轴选中它们"))

    # 6. non-placeholder description
    for v in views:
        # Match the repo's placeholder convention `TODO(<who>)`, not a bare TODO,
        # or a description quoting docs/TODO.md gets caught by mistake.
        if "TODO(" in (v.get("description") or ""):
            out.append(_f("S1-desc-placeholder", "warn",
                          "description 仍是占位(含 TODO(...))—— 路由面空着,派发器实质看不见这个项目",
                          v["slug"]))

    # 7. exposure notice, printed every CI run: a one-way door must stay in view
    pub = sorted(v["slug"] for v in views if v.get("exposure") == "public")
    if pub:
        out.append(_f("S1-public-exposure", "warn",
                      f"exposure=public(单向门,已出境内容收不回):{pub}"))

    # 8. undeclared project (soft gate)
    hp = _materialized_projects()
    if hp is not None:
        undeclared = hp - declared
        if undeclared:
            out.append(_f("S1-undeclared-project", "warn",
                          f"Storage project.registry 里有 {sorted(undeclared)} 但本层无声明"
                          f" —— 补一条 project/core/<slug>.yaml(软门,不阻断干活)"))
    else:
        out.append(_f("S1-undeclared-skipped", "info",
                      "Storage project.registry 不可达,跳过第 8 条(CI 环境常态)"))

    # 9-11. One Project tree: parent existence, no cycles, and no active child
    # below an archived ancestor. Area and Goal are ordinary typed nodes here.
    by_slug = {v["slug"]: v for v in views}
    for v in views:
        parent = v.get("parent")
        if parent and parent not in by_slug:
            out.append(_f("S1-parent-missing", "error",
                          f"parent='{parent}' 没有对应 Project 声明", v["slug"]))
            continue
        seen = {v["slug"]}
        while parent:
            if parent in seen:
                out.append(_f("S1-parent-cycle", "error",
                              f"Project 父链形成环并再次到达 '{parent}'", v["slug"]))
                break
            seen.add(parent)
            ancestor = by_slug.get(parent)
            if ancestor is None:
                break
            if v.get("status") == "active" and ancestor.get("status") == "archived":
                out.append(_f("S1-archived-running", "error",
                              f"active Project 位于 archived 父项目 '{parent}' 下", v["slug"]))
                break
            parent = ancestor.get("parent")

    return out


_LEGACY_TAG = {"S1-archived-running": "E12"}


def main():
    findings = check()
    errs = [f for f in findings if f["level"] == "error"]
    warns = [f for f in findings if f["level"] == "warn"]

    def _line(f):
        tag = _LEGACY_TAG.get(f["code"])
        head = f"{tag} {f['slug']}: " if (tag and f["slug"]) else (f"{f['slug']}:" if f["slug"] else "")
        if not tag and f["slug"]:
            head = f"[{f['code'].replace('S1-', '')}] {f['slug']}: "
        elif not tag:
            head = f"[{f['code'].replace('S1-', '')}] "
        return head + f["detail"]

    for f in warns:
        print(f"⚠ {_line(f)}")
    for f in errs:
        print(f"✗ {_line(f)}", file=sys.stderr)
    if errs:
        print(f"\n{len(errs)} 个错误,{len(warns)} 个警告", file=sys.stderr)
        return 1
    n = len(pres.load_projects())
    print(f"\n✓ {n} 个项目声明全过({len(warns)} 个警告)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
