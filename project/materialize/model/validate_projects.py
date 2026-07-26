#!/usr/bin/env python3
"""validate_projects.py — project 声明层的 as-code 一致性闸(ADR 0069)。

对标 team/materialize/model/validate_roster.py:把"声明↔现实一致即编译失败"写成可跑的
不变式。漂移即非零退出。

这道闸存在的直接理由:`title`/`category`/`exposure` 已经写进 dumper/whitelist.py 的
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


def _hermes_projects():
    """本机 hermes-home 里已存在的项目目录(拿不到就返回 None → 跳过第 8 条)。"""
    root = os.environ.get("HERMES_HOME") or os.path.join(pres.REPO, "hermes-home")
    d = os.path.join(root, "projects")
    if not os.path.isdir(d):
        return None
    return set(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))


def main():
    errs, warns = [], []
    raw = pres.load_raw()
    if not raw:
        print("✗ project/core/ 下没有任何项目声明", file=sys.stderr)
        return 1

    # 1. schema
    schema = None
    try:
        import jsonschema
        schema = json.load(open(os.path.join(CORE, "project.schema.json"), encoding="utf-8"))
    except ImportError:
        warns.append("jsonschema 未装,跳过 schema 校验")
    except Exception as e:
        errs.append(f"[schema] project.schema.json 读不了:{e}")

    if schema is not None:
        import jsonschema
        for stem, rec in raw:
            try:
                jsonschema.validate(rec, schema)
            except Exception as e:
                errs.append(f"[schema] {stem}.yaml 不过 schema:{str(e).splitlines()[0]}")

    # 2. 文件名 == slug + slug 形状
    for stem, rec in raw:
        slug = rec.get("slug")
        if slug != stem:
            errs.append(f"[naming] {stem}.yaml 的 slug='{slug}' 与文件名不一致(两处真相会漂移)")
        if slug and not re.match(pres.SLUG_RE, str(slug)):
            errs.append(f"[naming] slug '{slug}' 不合 SLUG_RE(与公网 apply.py 同一条正则)")

    views = pres.load_projects()

    # 3. 闭集 label
    dims = pres.load_labels()
    cats = set((dims.get("category", {}) or {}).get("values", []) or [])
    for v in views:
        c = v.get("category")
        if c and c not in cats:
            errs.append(f"[label] {v['slug']}:category='{c}' 不在 project/core/labels.yaml 值域 {sorted(cats)}")

    divs = pres.team_divisions()
    if divs is None:
        warns.append("team/core/labels.yaml 不可达,跳过 division 值域校验")
    else:
        for v in views:
            d = v.get("division")
            if d and d not in divs:
                errs.append(f"[label] {v['slug']}:division='{d}' 不在 team/core/labels.yaml 的组织树里")

    # 4. board 唯一
    seen = {}
    for v in views:
        b = v.get("board")
        if b in seen:
            errs.append(f"[board] '{b}' 被 {seen[b]} 与 {v['slug']} 共用 —— 两个项目会串看板")
        seen[b] = v["slug"]

    # 5. 交叉一致性:team 的 project 轴 ⊆ 本层声明
    axis = pres.team_project_axis()
    declared = pres.slugs()
    if axis is None:
        warns.append("team/core/labels.yaml 不可达,跳过 project 轴对账")
    else:
        missing = axis - declared
        if missing:
            errs.append(f"[cross] team/core/labels.yaml 的 project 轴有 {sorted(missing)},"
                        f"但 project/core/ 无对应声明 —— 补 project/core/<slug>.yaml 或从 team 轴删掉")
        extra = declared - axis
        if extra:
            warns.append(f"已声明但 team/core/labels.yaml 的 project 轴没登记:{sorted(extra)}"
                         f" —— team 侧资源无法按 project 轴选中它们")

    # 6. 描述非占位
    for v in views:
        # 认仓库既有的占位约定 `TODO(<谁>)`(同 infra/system.yaml 的 presence 字段),
        # 而非裸 TODO —— 否则正文里引一句 docs/TODO.md 就被误伤。
        if "TODO(" in (v.get("description") or ""):
            warns.append(f"{v['slug']}:description 仍是占位(含 TODO(...))—— 路由面空着,派发器实质看不见这个项目")

    # 7. 出境提示(每次 CI 都打出来,单向门必须常在视野里)
    pub = sorted(v["slug"] for v in views if v.get("exposure") == "public")
    if pub:
        warns.append(f"exposure=public(单向门,已出境内容收不回):{pub}")

    # 8. 未声明项目(软门)
    hp = _hermes_projects()
    if hp is not None:
        undeclared = hp - declared
        if undeclared:
            warns.append(f"hermes-home/projects/ 里有 {sorted(undeclared)} 但本层无声明"
                         f" —— 补一条 project/core/<slug>.yaml(软门,不阻断干活)")

    for w in warns:
        print(f"⚠ {w}")
    for e in errs:
        print(f"✗ {e}", file=sys.stderr)
    if errs:
        print(f"\n{len(errs)} 个错误,{len(warns)} 个警告", file=sys.stderr)
        return 1
    print(f"\n✓ {len(views)} 个项目声明全过({len(warns)} 个警告)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
