"""Goal 域的**操作接口**(ADR 0103)—— 同时是 `goal-manager` profile 的定义。

取代 `goal/domain.yaml` 的 `resources[]`/`mutations[]`/`manager`/`commands`/`disclosure`,
以及 brain-mcp 里的 `domains/goal/goal_resources.py` + `app/goal_resources_api.py` +
`app/declare_api.py` 的 goal/area 部分。

## 两个端口(过渡期 + 长期)

    egress   —— `area_record` / `goal_record` 出境白名单。**长期端口**:
                出境裁剪是 brain-mcp 的横切安全边界(ADR 0091 一族),不属任何单一公民。
    legacy   —— G3–G5 过渡期,写方法转调 `usecases/appliers.py` 的旧实现。
                **G6 搬完实现后与 `_LEGACY` 一并删除。**

## 读面为什么不再读 `projects.v1.json`

今天 `goal_resources._load_view()` 从 **project 域的派生视图**取 goal 的数据 ——
公民读自己的真相才对。内容集合逐条相同,只差排序;这里复刻视图那两条排序规则
(`areas` 按 `(-budget, slug)`、`goals` 按 `(area, slug)`,理由见
`project/materialize/compile/views/gen-projects-view.py:37-44`),故读面输出逐字节不变。
"""
from domain import CitizenError, Manager, compile, read, register_validator, run_script, write
from domain import HumanConfirmation
from goal.model import Area, Focus, Goal

# ── 写后校验(基类按名字查,不硬编码路径)──────────────────────────────────
# 两道闸都要过(规则 8):goal 自身形校验 + project 侧的跨表对账。
register_validator("goal", ["goal/goal-ops/validate_goals.py"])
register_validator("project", ["project/materialize/model/validate_projects.py"])

# 规则 10:写成功后刷派生视图。
#
# ⚠️ 这里刷的是 **project 的** 视图,是一处有意的跨域边:`goal/` 没有自己的
# `materialize/`,它复用 project 那条编译器管线(declaration-modules.md §6 的
# 两处"有意缺席"之一)。goal 有了自己的编译器之后这行就该改指自己的。
_PROJECT_VIEW = "project/materialize/compile/views/gen-projects-view.py"


def _refresh_view():
    run_script(_PROJECT_VIEW)


# ── 端口 ─────────────────────────────────────────────────────────────────────
# 只剩 egress —— 出境裁剪是 brain-mcp 的横切安全边界,不属任何单一公民。
# (G3–G5 那组 legacy 端口已随实现搬入本文件而删除。)
_PORTS = {"area_record": None, "goal_record": None}


def configure_ports(**kw):
    """brain-mcp 在注册期注入出境裁剪器。"""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _row(cls, key):
    """取一条原始行(不解引用)。写路径要拿旧值做合并,不需要对象。"""
    return next((r for r in cls.rows() if r.get(cls.__key__) == key), None)


def _shape(kind, row):
    port = _PORTS.get(kind)
    if port is None:
        raise RuntimeError(
            "%s 端口未注入 —— 出境裁剪属 brain-mcp 的横切边界,"
            "声明层不自带第二份实现(ADR 0103)" % kind)
    return port(row)


def _sorted_areas():
    """与 `gen-projects-view.py:41` 同一条:budget 降序,重要的在前。"""
    return sorted(Area.rows(), key=lambda a: (-int(a.get("budget") or 0), a.get("slug") or ""))


def _sorted_goals():
    """与 `gen-projects-view.py:44` 同一条:同一领域的目标聚在一起。"""
    return sorted(Goal.rows(), key=lambda g: (g.get("area") or "", g.get("slug") or ""))


class GoalManager(Manager, owns=[Area, Goal], profile="goal-manager", domain="goal",
                  manifest={
                      # ↓ 类自己说不出来的那几项(ADR 0103 G7)。能推出来的一律不写这里。
                      "title": "Goal",
                      "summary": "OC Area、Goal 与 Focus 的注意力声明域。",
                      "truth_kind": "declaration-yaml",
                      "truth_extra_paths": ["goal/core/focus.yaml"],   # Focus 不是 Citizen
                      "public_read_boundary": "goal/api.py",
                      "providers": ["brain-mcp/domains/goal/goal_resources.py"],
                      "api_bindings": ["brain-mcp/app/goal_resources_api.py"],
                      "mutation_api_binding": "brain-mcp/app/declare_api.py",
                      "hand": "hermes",
                      "skills": ["goal-governance"],
                      "tasks": ["review", "propose", "mutate", "validate"],
                      # ★ 两条都要在:写一条 goal/area 实际会跑这两道闸
                      #   (`@write(revalidate=("goal","project"))`)。手写 manifest 时
                      #   只登记了第一条 —— G7 的生成器把这处**说了假话**抓了出来。
                      #   第二条是那处有意的跨域边(goal 复用 project 的编译器管线)。
                      "ops": {"validate": ["python3 goal/goal-ops/validate_goals.py",
                                           "python3 project/materialize/model/validate_projects.py"],
                              "checkup": ["python3 project/project-ops/checkup.py"]},
                      "commands": [{"name": "ocgoal", "purpose": "explicit-domain-entry",
                                    "phases": ["inspect", "review", "propose",
                                               "mutate", "validate"],
                                    "status": "implemented"}],
                      "disclosure_l2": ["goal://focus", "area://index", "goal://index"],
                  }):
    """OC 的注意力声明域:领域(永不结束·持配额)与目标(有终点·持判据)。

    【交付物】Goal/Area 声明变更草案,或 `goal_upsert`/`area_upsert` 后的校验报告
    【不做】改 budget/status 这类人工判断字段 / 把当前 Codex thread goal 当 OC Goal /
            改 Project 执行态
    """

    # ── @read ────────────────────────────────────────────────────────────
    # ⚠️ 定义顺序承重:`resources/list` 按「静态地址定义序 → 模板实例定义序」排,
    #    复刻 `goal_resources.list_()` 的既有次序(对等性证明 #3)。别重排这五个方法。
    @read(address="area://index", name="area-index",
          title="OC area declaration index", list_title="领域声明索引")
    def areas(self):
        """领域名册:配额与维持标准。"""
        records = [_shape("area_record", a) for a in _sorted_areas()]
        return {"count": len(records),
                "active_budget_sum": sum(r.get("budget") or 0 for r in records
                                         if r.get("status") == "active"),
                "areas": records}

    @read(address="goal://index", name="goal-index",
          title="OC goal declaration index", list_title="目标声明索引")
    def goals(self):
        """目标名册:期限与成功判据。"""
        records = [_shape("goal_record", g) for g in _sorted_goals()]
        return {"count": len(records), "goals": records}

    @read(address="goal://focus", name="goal-focus", visibility="founder",
          title="Current OC focus declaration", list_title="当前焦点声明", priority=0.9)
    def focus(self):
        """当前主线与不做清单(founder-only)。"""
        return Focus.current()

    @read(address="area://{area}", name="area-declaration",
          title="OC area declaration",
          listing=lambda: [(a["slug"], "领域声明 · %s" % (a.get("title") or a["slug"]))
                           for a in _sorted_areas() if a.get("slug")])
    def area(self, area: str):
        """单个领域声明。"""
        for row in _sorted_areas():
            if row.get("slug") == area:
                return _shape("area_record", row)
        raise KeyError("area://%s" % area)

    @read(address="goal://{goal}", name="goal-declaration",
          title="OC goal declaration",
          listing=lambda: [(g["slug"], "目标声明 · %s" % (g.get("title") or g["slug"]))
                           for g in _sorted_goals() if g.get("slug")])
    def goal(self, goal: str):
        """单个目标声明。"""
        for row in _sorted_goals():
            if row.get("slug") == goal:
                return _shape("goal_record", row)
        raise KeyError("goal://%s" % goal)

    # ── @write ───────────────────────────────────────────────────────────
    #
    # 通用五步(锁 · 读旧值 · 文本手术落盘 · revalidate · 红则整文件回滚)在
    # `Citizen.upsert` 里,**方法体只写这个域特有的规则** —— 今天 `_apply_goal` 与
    # `_apply_area` 把那五步各抄了一遍(96 + 82 行,结构完全同型)。
    @write(approval=HumanConfirmation, revalidate=("goal", "project"),
           writes=("goal/core/goals.yaml",))
    def goal_upsert(self, slug: str, why: str, area: Area | None = None,
                    title: str | None = None, horizon: str | None = None,
                    success: list[str] | None = None):
        """建/改**目标**声明(goal/core/goals.yaml —— 有终点的那一层)。
        **status 不可由此设**(完成/放弃是创始人的判断);budget 已搬至领域。
        area = 归属领域(单值,新建必填,ADR 0076)。"""
        existing = _row(Goal, slug)
        # 规则 3:新建必填 area 且 ∈ active 闭集。schema enum 已挡住模型,
        # 这里挡的是绕过 schema 的直调 —— **两层都要有**。
        resolved = getattr(area, "key", area) or (existing or {}).get("area")
        active = Area.keys(status="active")
        if not resolved:
            raise CitizenError(
                "goal 意图缺 area —— 目标必须归属一个领域(active:%s)" % sorted(active))
        if resolved not in active:
            raise CitizenError(
                "goal 的 area '%s' 不在 active 领域闭集(允许 %s)" % (resolved, sorted(active)))

        result = Goal.upsert(slug, {
            "area": resolved,
            "title": title or (existing or {}).get("title") or slug,   # 规则 1
            "why": why,                                                # 规则 2
            "horizon": horizon,
            "success": list(success) if success else None,
        }, revalidate=("goal", "project"), after_write=_refresh_view)
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "area": entry.get("area"), "status": entry["status"]}    # 规则 11

    @write(approval=HumanConfirmation, revalidate=("goal", "project"),
           writes=("goal/core/areas.yaml",))
    def area_upsert(self, slug: str, why: str, title: str | None = None,
                    standard: str | None = None, objects: list[str] | None = None):
        """建/改**领域**声明(goal/core/areas.yaml —— 永不结束、持配额的那一层)。
        **budget 与 status 不可由此设** —— 它们是 project-learner 被考核的分母,
        指标不能被被测者修改(Goodhart,ADR 0073 裁决 D / 0076)。
        新建一律 budget=0 / status=paused,激活须创始人在私域手改。"""
        existing = _row(Area, slug)
        result = Area.upsert(slug, {
            "title": title or (existing or {}).get("title") or slug,   # 规则 1
            "why": why,                                                # 规则 2
            "standard": standard,
            "objects": list(objects) if objects else None,
        }, revalidate=("goal", "project"), after_write=_refresh_view)
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "budget": entry["budget"], "status": entry["status"]}    # 规则 11

    # ── @compile ─────────────────────────────────────────────────────────
    @compile(gate=lambda mgr: bool(Goal.rows()))
    def review(self):
        """审查 Project→Area→Goal 链所需素材:断链 / 过期 / 无承载 / 预算错位。

        **只给素材,不给结论** —— join 是确定性的,在服务端做完;判断是模型的活。
        """
        raise NotImplementedError(
            "review 的方法体不在打样范围(ADR 0103 §不在本次范围)。"
            "本步只落 kind 与反射,让它进 L1 阶段档。")
