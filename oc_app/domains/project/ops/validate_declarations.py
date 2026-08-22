#!/usr/bin/env python3
"""As-code consistency gate for the project declaration layer.

Writes "declaration and reality agree, or the compile fails" as runnable
invariants. Drift exits non-zero.

Invariants:
  1. schema        — each <slug>.yaml satisfies the Project class's constraints
  2. filename=slug — the filename stem equals the declared slug
  3. closed labels — category from project's labels; division from team's (there
                     is only one org tree)
  4. unique board  — two projects may not share a board, or the boards cross
  5. cross-consistency — the project-axis values in team's labels are a subset of
                     the slugs declared here, so team's hand-copied roster is
                     pinned to the declaration layer
  6. non-placeholder description — warning: a `TODO(...)` placeholder means this
                     project is effectively invisible to the dispatcher
  7. exposure notice — warning: `public` is a one-way door, surfaced every CI run
  8. undeclared project — warning: registered in Storage but not declared here
  9. owned by an area — every project hangs under one active area; an unowned
                     project is an attention black hole. This one is worth the most
 10. two closed sets — `area` in the areas declaration, `goals[]` within the goals
 11. quota balance — warning: active areas' budgets sum into [95,105]
 12. nothing running under a stopped parent — no running project under an archived
                     area or a done/dropped goal

9-12 are skipped entirely when the goal layer is unreachable, so CI stays green
before that layer exists.

Usage: python3 project/project-ops/validate_projects.py
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
from oc_app.domains.project.infrastructure import declarations as pres  # noqa: E402

CORE = pres.core_dir()


def _storage():
    if pres.REPO not in sys.path:
        sys.path.append(pres.REPO)
    try:
        import storage
    except ModuleNotFoundError:
        # Hermes runs the read-only declaration/portfolio tools without the
        # Storage implementation mounted.  The two runtime cross-checks below
        # then explicitly skip; declaration validation itself stays available.
        return None
    return storage if storage.configured() else None


def _known_users():
    """Active user ids from the platform user table; None when it cannot be read, not
    an empty set.

    The two mean different things: None is "this machine cannot see the user table"
    (normal in CI), while an empty set is "the table exists and has no active user"
    (an error). Conflating them makes CI red every run, and a gate that is always
    red is not a gate.
    """
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        path = os.fspath(storage.location("platform.users").path)
    else:
        path = None
    if path is None:
        # Declaration-only validation deliberately has no runtime user-table
        # fallback.  Storage absence means this cross-check is unavailable,
        # never that a legacy per-child root becomes an authority.
        return None
    try:
        with open(path, encoding="utf-8") as stream:
            doc = json.load(stream)
    except (OSError, ValueError):
        return None
    users = doc.get("users") if isinstance(doc, dict) else None
    if not isinstance(users, list):
        return None
    return {str(u.get("id")) for u in users
            if isinstance(u, dict) and u.get("status") == "active"}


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
    """Lazy import: this validator may be run directly without the repo root on sys.path."""
    import sys                                                    # noqa: PLC0415
    root = REPO
    if root not in sys.path:
        sys.path.insert(0, root)
    from oc_app.domains.project.models import Project             # noqa: PLC0415
    return Project


def _declaration_shape_row(rec):
    """Adapt a slow-changing repo declaration to the central Project contract.

    ``project/core`` deliberately does not persist central-store custody fields or
    the default ContextConfig.  They are supplied by the object-store composition
    root on import/create.  Shape validation still uses the Project class as its
    single source; this adapter fills only those boundary-owned values.
    """
    row = dict(rec or {})
    from oc_app.domains.project.models.entities import default_project_context
    row.setdefault("context", default_project_context().model_dump(mode="json"))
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
            # This phase proves the declaration shape only. Cross-object
            # Area/Goal checks are invariants 9-12 below, derived from the repo
            # declarations; asking Project.check() here would incorrectly require
            # brain-mcp's injected runtime stores in a standalone CI validator.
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

    # 3. closed-set labels
    dims = pres.load_labels()
    cats = set((dims.get("category", {}) or {}).get("values", []) or [])
    for v in views:
        c = v.get("category")
        if c and c not in cats:
            out.append(_f("S1-label", "error",
                          f"category='{c}' 不在 project/core/labels.yaml 值域 {sorted(cats)}",
                          v["slug"]))

    divs = pres.team_divisions()
    if divs is None:
        out.append(_f("S1-label-skipped", "warn", "team/core/labels.yaml 不可达,跳过 division 值域校验"))
    else:
        for v in views:
            d = v.get("division")
            if d and d not in divs:
                out.append(_f("S1-label", "error",
                              f"division='{d}' 不在 team/core/labels.yaml 的组织树里", v["slug"]))

    # 4. unique board
    seen = {}
    for v in views:
        if v.get("status") == "archived":
            continue
        b = v.get("board")
        if not b:
            continue
        if b in seen:
            out.append(_f("S1-board-conflict", "error",
                          f"board '{b}' 被 {seen[b]} 与 {v['slug']} 共用 —— 两个项目会串看板",
                          v["slug"]))
        seen[b] = v["slug"]

    # 5. cross-consistency: team's project axis is a subset of what is declared here
    axis = pres.team_project_axis()
    declared = pres.active_slugs()
    if axis is None:
        out.append(_f("S1-cross-skipped", "warn", "team/core/labels.yaml 不可达,跳过 project 轴对账"))
    else:
        missing = axis - declared
        if missing:
            out.append(_f("S1-cross-axis", "error",
                          f"team/core/labels.yaml 的 project 轴有 {sorted(missing)},"
                          f"但 project/core/ 无对应声明 —— 补 project/core/<slug>.yaml 或从 team 轴删掉"))
        extra = declared - axis
        if extra:
            out.append(_f("S1-cross-axis-extra", "warn",
                          f"已声明但 team/core/labels.yaml 的 project 轴没登记:{sorted(extra)}"
                          f" —— team 侧资源无法按 project 轴选中它们"))

    # 6. non-placeholder description
    for v in views:
        # Match the repo's placeholder convention `TODO(<who>)`, not a bare TODO,
        # or a description quoting docs/TODO.md gets caught by mistake.
        if "TODO(" in (v.get("description") or ""):
            out.append(_f("S1-desc-placeholder", "warn",
                          "description 仍是占位(含 TODO(...))—— 路由面空着,派发器实质看不见这个项目",
                          v["slug"]))

    # 6b. members domain: each member must be an active user in the platform table.
    #
    # A warning rather than an error, because the user table is Storage runtime
    # state and CI usually has no activated instance root to read it from. As an
    # error, every CI run would go red for "cannot see the user table", and that red
    # gets ignored within days. Reconcile when it is readable; say so when it is not.
    _known = _known_users()
    if _known is None:
        if any(v.get("members") for v in views):
            out.append(_f("S1-members-unverified", "warn",
                          "声明了 members,但本机读不到 Storage 平台用户表"
                          " —— 跳过成员值域对账。在跑着 OC 的机器上复跑一次即可核对。"))
    else:
        for v in views:
            unknown = [m for m in (v.get("members") or []) if m not in _known]
            if unknown:
                out.append(_f("S1-members-unknown", "error",
                              f"members 里有不存在或已停用的用户:{unknown} —— "
                              f"这些人**看不到**这个项目(闸门按用户表判,不按声明判),"
                              f"而声明里写着他们有权,是一条会误导人的假象", v["slug"]))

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

    # 9-12. Reconciliation against the area/goal layer. With goal/ absent, all four
    #       are skipped so CI stays green before that layer exists.
    a_all, a_active, a_archived, a_budget = pres.area_sets()
    g_all, g_active, g_stopped, _ = pres.goal_sets()
    if a_all is None:
        out.append(_f("S1-goal-skipped", "warn",
                      "OC App Goal 声明层不可达,跳过第 9-12 条(领域/目标层对账)"))
    else:
        g_all = g_all or set()
        g_stopped = g_stopped or set()
        for v in views:
            area = v.get("area")
            mine = set(v.get("goals") or [])

            # 9. Must hang under an active area: an unowned project is an attention
            #    black hole. Ownership is single-valued, so this is presence, not a
            #    set intersection.
            if not area:
                out.append(_f("S1-goal-orphan", "error",
                              f"未声明归属领域 —— 无主项目 = 注意力黑洞。"
                              f"在 project/core/{v['slug']}.yaml 加 area: <active-slug>"
                              f"(active 领域:{sorted(a_active)})", v["slug"]))
            elif area not in a_all:
                # 10a. area closed set
                out.append(_f("S1-goal-unknown", "error",
                              f"area 引用了不存在的领域 '{area}' —— "
                              f"闭集见 oc_app Goal areas 声明 {sorted(a_all)}", v["slug"]))
            elif area in a_archived:
                # 12a. no running project under an archived area
                out.append(_f("S1-archived-running", "error",
                              f"挂在已归档领域 '{area}' 上 —— 归档了还在跑 = 声明与现实脱节"
                              f"(改挂别的领域,或把该领域改回 active)", v["slug"]))
            elif area not in a_active:
                out.append(_f("S1-goal-orphan", "error",
                              f"归属领域 '{area}' 不是 active —— 项目在跑而它的领域已暂停"
                              f"(active 领域:{sorted(a_active)})", v["slug"]))

            # 10b. goals[] closed set; optional, since a maintenance project may have none
            for g in sorted(mine - g_all):
                out.append(_f("S1-goal-unknown", "error",
                              f"goals 引用了不存在的目标 '{g}' —— "
                              f"闭集见 oc_app Goal goals 声明 {sorted(g_all)}", v["slug"]))

            # 12b. no running project under a done/dropped goal
            for g in sorted(mine & g_stopped):
                out.append(_f("S1-archived-running", "error",
                              f"服务于已结束的目标 '{g}' —— 目标都 done/dropped 了项目还在跑"
                              f"(改挂别的目标,或从 goals 里拿掉 —— 只挂 area 是合法的)", v["slug"]))

        # 11. Quota balance. A soft gate: temporary imbalance is allowed, but every
        # CI run says so. The quota lives on the area.
        if not (95 <= a_budget <= 105):
            out.append(_f("S1-budget-unbalanced", "warn",
                          f"active 领域的 budget 之和 = {a_budget}(应 ≈100)—— 注意力配额没配平"))

    return out


# The numeric prefixes in the CLI text (E9/E10/W11/E12) are kept: acceptance
# scripts and docs grep for them.
_LEGACY_TAG = {
    "S1-goal-orphan": "E9", "S1-goal-unknown": "E10",
    "S1-budget-unbalanced": "W11", "S1-archived-running": "E12",
}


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
