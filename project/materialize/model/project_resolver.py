#!/usr/bin/env python3
"""project_resolver.py — project 声明层的读取与归一(对标 team/materialize/model/roster_resolver.py)。

声明源 = `project/core/<slug>.yaml`,**每项目一文件**、人写、慢变、可 review。
本模块只做两件事:读进来、按 schema 语义补默认值。

**运行态一个字都不碰**(ADR 0069 的核心分层):
  · local_workdir / substrate / git_remote / remote_host —— 是**每手的物化产物**,不是项目属性
    (同一项目在 Hermes 容器里是 /workspace/x,在 Windows 上是 C:\\...\\x),归各手落点。
  · memory / squad / 卡 / 消耗 —— 是横向同步的运行态,归 brain-mcp(私域或公网同一套 server)。

读方向永远是**声明 → 手**,单向。任何手侧落点都不得回写这里。
"""
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE                                    # 向上找 project/(深度无关,同 team 的写法)
while os.path.basename(PROJECT) != "project" and PROJECT != os.path.dirname(PROJECT):
    PROJECT = os.path.dirname(PROJECT)
REPO = os.path.dirname(PROJECT)
CORE = os.path.join(PROJECT, "core")

# 与 docs/design/team-memory-bus-sync.md §4 的 SLUG_RE 同源(公网侧 apply.py 也用这条)。
SLUG_RE = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


def core_dir():
    return CORE


def load_labels():
    """project 自己的闭集值域。division 刻意留空 —— 见 labels.yaml 的 defer_to。"""
    p = os.path.join(CORE, "labels.yaml")
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}


def team_divisions():
    """组织树只有一棵:division 值域从 team/core/labels.yaml 读,不在 project 侧复制。"""
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None                                   # team/ 不在(裸 checkout)→ 调用方降级为跳过
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("division", {}) or {}).get("values", []) or [])


def team_project_axis():
    """team/core/labels.yaml 里那份**手抄的项目名册**(project 轴闭集值域)。

    它今天是独立维护的,与本声明层是两份真相 → validate_projects 拿它对账(交叉一致性门)。
    """
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    vals = (dims.get("project", {}) or {}).get("values", []) or []
    return set(v for v in vals if v != "*")


def project_view(rec):
    """一条声明 → 归一视图(补默认值)。**构造式**:只出声明层字段,运行态无从混入。"""
    r = rec or {}
    slug = r.get("slug")
    out = {
        "slug": slug,
        "board": r.get("board") or slug,              # 缺省 = slug
        "title": r.get("title"),
        "category": r.get("category"),
        "area": r.get("area"),                        # 归属领域(单值必填,ADR 0076;缺省 None 由 validate 第 9 条报)
        "description": (r.get("description") or "").strip(),
        "exposure": r.get("exposure") or "private",   # 缺省 private(ADR 0066:漏配保守不泄漏)
        "goals": list(r.get("goals") or []),          # 服务哪些目标(多对多可选,ADR 0073/0076;缺省 [])
        # 谁参与这个项目(实施计划 W5)。缺省 [] = 只有 owner 看得见。
        # ★ **成员资格 ≠ 资源所有权**:进 members 只意味着①看得见这个项目下别人的活;
        #   ②能在这个项目下建自己的活。别人的活对你只读,动作不下发。
        "members": [str(m) for m in (r.get("members") or []) if str(m or "").strip()],
    }
    if r.get("division"):
        out["division"] = r["division"]
    return out


def members_of(slug, core=None):
    """某个项目的成员名单。项目不存在 / 没声明 members → `[]`。

    这是「谁能看见这个项目」的**唯一读点**。刻意从**项目这边**列人,
    而不是从人那边列项目(旧 `OC_PARTNER_USERS[].projects`):
    项目是评审对象、进 repo、有 exposure 字段,而『谁有权』是项目的属性。
    """
    for project in load_projects(core):
        if project.get("slug") == str(slug or ""):
            return list(project.get("members") or [])
    return []


def projects_for_member(user, core=None):
    """某个用户能看见的项目 slug 列表(members 的反向索引,读时算)。

    **不落第二份真相**:它完全由 members 推出,没有独立存储。
    """
    who = str(user or "")
    if not who:
        return []
    return sorted(p["slug"] for p in load_projects(core)
                  if who in (p.get("members") or []) and p.get("slug"))


def load_raw(core=None):
    """读全部声明文件 → [(文件名 stem, dict)],按 stem 排序。不归一、不校验(留给 validate)。"""
    d = core or CORE
    rows = []
    if not os.path.isdir(d):
        return rows
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".yaml") or fn == "labels.yaml":
            continue
        p = os.path.join(d, fn)
        rows.append((fn[:-5], yaml.safe_load(open(p, encoding="utf-8")) or {}))
    return rows


def load_projects(core=None):
    """全部项目的归一视图,按 slug 排序。这是所有下游(视图生成 / 物化 / 快照)的唯一读点。"""
    return [project_view(rec) for _stem, rec in load_raw(core)]


def slugs(core=None):
    return set(p["slug"] for p in load_projects(core) if p.get("slug"))


def public_slugs(core=None):
    """exposure=public 的项目 —— 公网那份上"有哪些项目"就是这个集合的导出,不是独立声明。"""
    return set(p["slug"] for p in load_projects(core) if p.get("exposure") == "public")


# ── goal 声明层(ADR 0073)——本模块是它在 project 侧的唯一读点 ────────────────────
# 为什么 goal 的 loader 住在 project_resolver 里而不是自己一套:
#   两个下游(validate_projects 第 9-12 条 · gen-projects-view 的 goals 键)都要读它,
#   而 goal 自己不建三层 materialize 架构(它不物化到任何手,design §8.4)。
#   放一个共用读点,比让两处各解析一遍 yaml 少一处漂移。

GOAL_CORE = os.path.join(REPO, "goal", "core")


def load_goals():
    """全部目标声明(list,按文件里的原序)。

    **goal/ 不存在 → 返回 None**(不是 [])——调用方据此**跳过**第 9-12 条,
    而不是判定"一个目标都没有"。两者语义不同:前者是 goal 层尚未落地(允许 CI 仍绿),
    后者是声明了零个目标(那是错误)。

    归一:`why` 与 `success` 各项做 strip —— 与 project_view 对 description 的处理同规矩
    (yaml 的 `>` 折叠标量会留尾换行,不 strip 会把它带进派生视图与快照)。
    """
    p = os.path.join(GOAL_CORE, "goals.yaml")
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    out = []
    for g in doc.get("goals", []) or []:
        g = dict(g or {})
        if "why" in g:
            g["why"] = (g.get("why") or "").strip()
        if "success" in g:
            g["success"] = [str(s).strip() for s in (g.get("success") or [])]
        out.append(g)
    return out


def goal_sets():
    """(全部 slug, active slug, 已停 slug, 0)。

    goal 层不可达 → (None, None, None, None) —— 调用方一律跳过。

    ⚠️ ADR 0076 之后**第四位恒为 0**:budget 已从 goals.yaml 移到 areas.yaml
    (领域持配额,目标不持)。签名保留四元组是为了不动既有调用点的解包形状;
    要配额请用 `area_sets()`。

    「已停」= `status ∈ {done, dropped}`(0076 之前是 archived)。
    语义相同:挂在它下面的 running 项目 = 声明与现实脱节。
    """
    gs = load_goals()
    if gs is None:
        return None, None, None, None
    alls = set(g.get("slug") for g in gs if g.get("slug"))
    act = set(g["slug"] for g in gs if g.get("slug") and g.get("status") == "active")
    stopped = set(g["slug"] for g in gs
                  if g.get("slug") and g.get("status") in ("done", "dropped"))
    return alls, act, stopped, 0


def load_areas():
    """全部领域声明(list,按文件里的原序)。ADR 0076。

    **areas.yaml 不存在 → 返回 None**(不是 [])—— 同 load_goals 的语义分野:
    前者是领域层尚未落地(允许 CI 仍绿),后者是声明了零个领域(那是错误)。

    归一:`why` 与 `standard` 做 strip(同 load_goals 对 why/success 的规矩)。
    """
    p = os.path.join(GOAL_CORE, "areas.yaml")
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    out = []
    for a in doc.get("areas", []) or []:
        a = dict(a or {})
        for k in ("why", "standard"):
            if k in a:
                a[k] = (a.get(k) or "").strip()
        if "objects" in a:
            a["objects"] = [str(o).strip() for o in (a.get("objects") or [])]
        out.append(a)
    return out


def area_sets():
    """(全部 slug, active slug, archived slug, active budget 之和)。ADR 0076。

    领域层不可达 → (None, None, None, None) —— 调用方一律跳过。
    **配额住这里**:0076 把 budget 从目标移到了领域(目标有终点,给有终点的东西配额没意义)。
    """
    ars = load_areas()
    if ars is None:
        return None, None, None, None
    alls = set(a.get("slug") for a in ars if a.get("slug"))
    act = set(a["slug"] for a in ars if a.get("slug") and a.get("status") == "active")
    arch = set(a["slug"] for a in ars if a.get("slug") and a.get("status") == "archived")
    bsum = sum(int(a.get("budget") or 0) for a in ars if a.get("status") == "active")
    return alls, act, arch, bsum
