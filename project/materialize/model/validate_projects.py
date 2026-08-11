#!/usr/bin/env python3
"""validate_projects.py — project 声明层的 as-code 一致性闸(ADR 0069)。

对标 team/materialize/model/validate_roster.py:把"声明↔现实一致即编译失败"写成可跑的
不变式。漂移即非零退出。

这道闸存在的直接理由:`title`/`category`/`exposure` 已经写进 brain-mcp/gate/egress.py 的
PROJECT_KEYS 和 oc-cockpit 的 ProjectRecord 契约,而脑侧 projects_registry._FIELDS 不认
这三个键 —— 这个漂移能悄悄存在数日没人发现,正因为项目名册当时**没有 schema、没有 CI、
没有 diff 可 review**。

不变式:
  1. schema      —— 每个 <slug>.yaml 过 project.schema.json
  2. 文件名=slug —— 文件名 stem 必须 == 声明里的 slug(防两处漂移)
  3. 闭集 label  —— category ∈ project/core/labels.yaml;division ∈ team/core/labels.yaml(组织树只一棵)
  4. board 唯一  —— 不同项目不得共用同一 board(看板会串)
  5. 交叉一致性  —— team/core/labels.yaml 的 project 轴取值(去 '*')⊆ 本层声明的 slugs
                   (team 里那份手抄的项目名册被钉死在声明层上,不许各行其是)
  6. 描述非占位  —— warning:description 含 `TODO(...)` 占位标记 = 该项目对派发器实质不可见
  7. 出境提示    —— warning:exposure=public 是单向门,列出来让人每次 CI 都看见
  8. 未声明项目  —— warning:hermes-home/projects/<slug>/ 存在但本层无声明(软门,不阻断干活)
  9. 领域有主    —— 每个项目必须挂在一个 **active 领域**下(无主项目 = 注意力黑洞;ADR 0076)
 10. 两个闭集  —— `area` ∈ goal/core/areas.yaml 且 `goals[]` ⊆ goal/core/goals.yaml
 11. 配额配平    —— warning:active **领域**的 budget 之和 ∈ [95,105](0076 后配额住领域)
 12. 停用不跑    —— archived 领域 / done、dropped 目标下不许挂着还在跑的项目

第 9-12 条在 goal/core/ 不可达时**整体跳过**(允许领域/目标层尚未落地时 CI 仍绿)。
⚠️ ADR 0076 把归属从 `goals[]`(多对多)改成 `area`(单值必填):
   归属唯一 → 份额可精确算,消掉了 0073 §5.2 那个『均分权重』的近似。
   `goals[]` 降为**可选**:维护型项目只挂 area 不挂 goals。

用法:python3 project/materialize/model/validate_projects.py
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import project_resolver as pres  # noqa: E402

CORE = pres.core_dir()


def _storage():
    if pres.REPO not in sys.path:
        sys.path.append(pres.REPO)
    import storage
    return storage if storage.configured() else None


def _known_users():
    """平台用户表里的 active 用户 id 集合。**读不到返回 None**(不是 set())。

    None 与空集合语义完全不同:前者是"这台机器看不到用户表"(CI 的常态),
    后者是"表在,但一个 active 用户都没有"(那才是错误)。
    混掉这两者会让 CI 每次都红,而每次都红的门等于没有门。
    """
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        path = os.fspath(storage.location("platform.users").path)
    else:
        path = None
    home = os.environ.get("OC_PLATFORM_ROOT")
    if path is None and not home:
        base = os.environ.get("HERMES_HOME") or os.path.join(pres.REPO, "hermes-home")
        home = os.path.join(os.path.expanduser(base), "_platform")
    if path is None:
        path = os.path.join(home, "users.json")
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


def _hermes_projects():
    """本机已物化的项目目录(拿不到就返回 None → 跳过第 8 条)。"""
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        d = os.fspath(storage.collection_path("project.registry"))
        if not os.path.isdir(d):
            return None
        return set(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
    root = os.environ.get("HERMES_HOME") or os.path.join(pres.REPO, "hermes-home")
    d = os.path.join(root, "projects")
    if not os.path.isdir(d):
        return None
    return set(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))


def _project_cls():
    """惰性 import —— 校验器可能在没把 repo 根放进 sys.path 的场合被直接跑。"""
    import sys                                                    # noqa: PLC0415
    # project/materialize/model/validate_projects.py → 上溯 4 层才是 repo 根
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    if root not in sys.path:
        sys.path.insert(0, root)
    from project.model import Project                             # noqa: PLC0415
    return Project


def _f(code, level, detail, slug=None):
    """一条发现。`code` 是**稳定标识符** —— 下游(project-ops/checkup.py 的 S1)按它引用,
    不解析文案。加新检查时给新 code,不要复用旧的。"""
    return {"code": code, "level": level, "slug": slug, "detail": detail}


def check():
    """跑全部不变式,返回 findings 列表(**不打印、不退出**)。

    这是本模块的**可复用入口**:`main()` 拿它渲染 CLI,
    `project/project-ops/checkup.py` 的 S1 拿它当传感器 —— 一份逻辑两个消费方,
    比让 checkup 复制一遍检查逻辑少一处漂移(ADR 0074:project 侧的机械层是纯派生器)。

    level: `error`(阻断,rc=1)/ `warn`(不阻断)/ `info`。
    """
    out = []
    raw = pres.load_raw()
    if not raw:
        return [_f("S1-no-declarations", "error", "project/core/ 下没有任何项目声明")]

    # 1. 形状 —— 由 `Project` 类判,不再读 `core/project.schema.json`(ADR 0103 · A-3 · G8)
    #
    # ⚠️ 换掉的不只是实现,还有**这道闸的可靠性**:旧路 `import jsonschema` 失败时
    # 只记一条 `warn` 然后**整段跳过** —— 也就是说在任何没装 jsonschema 的机器上
    # (本仓的 Ubuntu 开发机就是),schema 校验**从来没有真的跑过**,而 CI 是绿的。
    # 「缺依赖」与「数据合法」被压成了同一个结果,那是本仓已经记过一次的教训
    # (`workitem/api.py::SchemaValidatorMissing` 的整段 docstring)。
    #
    # `Project.check()` 只依赖 stdlib + PyYAML,处处都跑得动 —— 闸从"可能没跑"
    # 变成"一定跑了"。覆盖度由 `project/project-ops/selftest_schema_coverage.py`
    # 证明(38 条:每条 schema 约束一个反证 + 反射 schema 与手写逐条对账)。
    for stem, rec in raw:
        try:
            problems = _project_cls()._from_row(rec).check()
        except Exception as e:                                    # noqa: BLE001
            out.append(_f("S1-schema", "error",
                          f"{stem}.yaml 读不成一条 Project:{e}", stem))
            continue
        for problem in problems:
            out.append(_f("S1-schema", "error", f"{stem}.yaml {problem}", stem))

    # 2. 文件名 == slug + slug 形状
    for stem, rec in raw:
        slug = rec.get("slug")
        if slug != stem:
            out.append(_f("S1-naming", "error",
                          f"{stem}.yaml 的 slug='{slug}' 与文件名不一致(两处真相会漂移)", stem))
        if slug and not re.match(pres.SLUG_RE, str(slug)):
            out.append(_f("S1-naming", "error",
                          f"slug '{slug}' 不合 SLUG_RE(与公网 apply.py 同一条正则)", stem))

    views = pres.load_projects()

    # 3. 闭集 label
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

    # 4. board 唯一
    seen = {}
    for v in views:
        b = v.get("board")
        if b in seen:
            out.append(_f("S1-board-conflict", "error",
                          f"board '{b}' 被 {seen[b]} 与 {v['slug']} 共用 —— 两个项目会串看板",
                          v["slug"]))
        seen[b] = v["slug"]

    # 5. 交叉一致性:team 的 project 轴 ⊆ 本层声明
    axis = pres.team_project_axis()
    declared = pres.slugs()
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

    # 6. 描述非占位
    for v in views:
        # 认仓库既有的占位约定 `TODO(<谁>)`(同 Infra core 的 presence 字段),
        # 而非裸 TODO —— 否则正文里引一句 docs/TODO.md 就被误伤。
        if "TODO(" in (v.get("description") or ""):
            out.append(_f("S1-desc-placeholder", "warn",
                          "description 仍是占位(含 TODO(...))—— 路由面空着,派发器实质看不见这个项目",
                          v["slug"]))

    # 6b. members 值域(实施计划 W5)—— 成员必须是平台用户表里的 active 用户。
    #
    # 为什么是 **warn 不是 error**:用户表住在 `$HERMES_HOME/_platform/`(运行期状态,
    # 机器本地、不进版本库),而本校验跑在 CI 上 —— CI 机器**读不到那份表**。
    # 判成 error 会让每次 CI 都因为"看不见用户表"而红,那种红三天后就会被忽略。
    # 读得到时才对账;读不到时明说跳过。
    _known = _known_users()
    if _known is None:
        if any(v.get("members") for v in views):
            out.append(_f("S1-members-unverified", "warn",
                          "声明了 members,但本机读不到 Storage/legacy 平台用户表"
                          " —— 跳过成员值域对账。在跑着 OC 的机器上复跑一次即可核对。"))
    else:
        for v in views:
            unknown = [m for m in (v.get("members") or []) if m not in _known]
            if unknown:
                out.append(_f("S1-members-unknown", "error",
                              f"members 里有不存在或已停用的用户:{unknown} —— "
                              f"这些人**看不到**这个项目(闸门按用户表判,不按声明判),"
                              f"而声明里写着他们有权,是一条会误导人的假象", v["slug"]))

    # 7. 出境提示(每次 CI 都打出来,单向门必须常在视野里)
    pub = sorted(v["slug"] for v in views if v.get("exposure") == "public")
    if pub:
        out.append(_f("S1-public-exposure", "warn",
                      f"exposure=public(单向门,已出境内容收不回):{pub}"))

    # 8. 未声明项目(软门)
    hp = _hermes_projects()
    if hp is not None:
        undeclared = hp - declared
        if undeclared:
            out.append(_f("S1-undeclared-project", "warn",
                          f"hermes-home/projects/ 里有 {sorted(undeclared)} 但本层无声明"
                          f" —— 补一条 project/core/<slug>.yaml(软门,不阻断干活)"))
    else:
        out.append(_f("S1-undeclared-skipped", "info",
                      "hermes-home/projects/ 不可达,跳过第 8 条(CI 环境常态)"))

    # 9-12. 领域/目标层对账(ADR 0073 建,ADR 0076 改为以领域为归属)。
    #       goal/ 不在 → 四条整体跳过(允许层尚未落地时 CI 仍绿)。
    a_all, a_active, a_archived, a_budget = pres.area_sets()
    g_all, g_active, g_stopped, _ = pres.goal_sets()
    if a_all is None:
        out.append(_f("S1-goal-skipped", "warn",
                      "goal/core/areas.yaml 不可达,跳过第 9-12 条(领域/目标层对账)"))
    else:
        g_all = g_all or set()
        g_stopped = g_stopped or set()
        for v in views:
            area = v.get("area")
            mine = set(v.get("goals") or [])

            # 9. 必须挂在一个 active 领域下 —— 无主项目 = 注意力黑洞。**这条最值钱**。
            #    归属是单值的(0076),所以这里不再是集合交 —— 要么有要么没。
            if not area:
                out.append(_f("S1-goal-orphan", "error",
                              f"未声明归属领域 —— 无主项目 = 注意力黑洞。"
                              f"在 project/core/{v['slug']}.yaml 加 area: <active-slug>"
                              f"(active 领域:{sorted(a_active)})", v["slug"]))
            elif area not in a_all:
                # 10a. area 闭集
                out.append(_f("S1-goal-unknown", "error",
                              f"area 引用了不存在的领域 '{area}' —— "
                              f"闭集见 goal/core/areas.yaml {sorted(a_all)}", v["slug"]))
            elif area in a_archived:
                # 12a. archived 领域下不许有 running 项目
                out.append(_f("S1-archived-running", "error",
                              f"挂在已归档领域 '{area}' 上 —— 归档了还在跑 = 声明与现实脱节"
                              f"(改挂别的领域,或把该领域改回 active)", v["slug"]))
            elif area not in a_active:
                out.append(_f("S1-goal-orphan", "error",
                              f"归属领域 '{area}' 不是 active —— 项目在跑而它的领域已暂停"
                              f"(active 领域:{sorted(a_active)})", v["slug"]))

            # 10b. goals[] 闭集(可选字段:维护型项目可以一个目标都不挂)
            for g in sorted(mine - g_all):
                out.append(_f("S1-goal-unknown", "error",
                              f"goals 引用了不存在的目标 '{g}' —— "
                              f"闭集见 goal/core/goals.yaml {sorted(g_all)}", v["slug"]))

            # 12b. 已停(done/dropped)目标下不许挂着还在跑的项目
            for g in sorted(mine & g_stopped):
                out.append(_f("S1-archived-running", "error",
                              f"服务于已结束的目标 '{g}' —— 目标都 done/dropped 了项目还在跑"
                              f"(改挂别的目标,或从 goals 里拿掉 —— 只挂 area 是合法的)", v["slug"]))

        # 11. 配额配平(软门:允许短期不平,但每次 CI 都提醒)。**0076 后配额住领域**。
        if not (95 <= a_budget <= 105):
            out.append(_f("S1-budget-unbalanced", "warn",
                          f"active 领域的 budget 之和 = {a_budget}(应 ≈100)—— 注意力配额没配平"))

    return out


# 旧 CLI 文案里的编号前缀(E9/E10/W11/E12)保留 —— 已有验收脚本与文档按它 grep。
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
