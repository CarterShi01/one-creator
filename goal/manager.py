"""Goal 域的**操作接口**(ADR 0103)—— 同时是 `goal-manager` profile 的定义。

取代 `goal/domain.yaml` 的 `resources[]`/`mutations[]`/`manager`/`commands`/`disclosure`,
以及 brain-mcp 里的 `domains/goal/goal_resources.py` + `app/goal_resources_api.py` +
`app/declare_api.py` 的 goal/area 部分。

## 唯一的端口:egress

`area_record` / `goal_record` 出境白名单。出境裁剪是 brain-mcp 的**横切安全边界**
(ADR 0091 一族),不属任何单一公民,所以它是长期端口不是过渡件。
(G3–G5 那组 legacy 端口已随实现搬进本文件而删除。)

## 读面为什么不再读 `projects.v1.json`

旧 `goal_resources._load_view()` 从 **project 域的派生视图**取 goal 的数据 ——
公民读自己的真相才对。内容集合逐条相同,只差排序;这里复刻视图那两条排序规则
(`areas` 按 `(-budget, slug)`、`goals` 按 `(area, slug)`,理由见
`project/materialize/compile/views/gen-projects-view.py:37-44`),故读面输出逐字节不变。
"""
from domain import (CitizenError, Manager, ValidatorSpec, compile, document, read,
                    run_script, write)
from domain import HumanConfirmation
from goal.model import Area, Focus, Goal

# ── 写后校验(基类按名字查,不硬编码路径)──────────────────────────────────
# 两道闸都要过(规则 8):goal 自身形校验 + project 侧的跨表对账。
GOAL_VALIDATOR = ValidatorSpec("goal", ("goal/goal-ops/validate_goals.py",))
PROJECT_VALIDATOR = ValidatorSpec(
    "project", ("project/materialize/model/validate_projects.py",))
_WRITE_VALIDATORS = (GOAL_VALIDATOR, PROJECT_VALIDATOR)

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


class GoalManager(Manager, owns=[Area, Goal, Focus], profile="goal-manager", domain="goal",
                  manifest={
                      # ↓ 类自己说不出来的那几项(ADR 0103 G7)。能推出来的一律不写这里。
                      "title": "Goal",
                      "summary": "OC Area、Goal 与 Focus 的注意力声明域。",
                      "truth_kind": "declaration-yaml",
                      # `truth_extra_paths` 已删:`Focus` 进 `owns` 之后
                      # `goal/core/focus.yaml` 由 `Focus.__store__` 派生,不必手写。
                      "public_read_boundary": "goal/model.py",
                      "providers": ["brain-mcp/domains/goal/goal_resources.py"],
                      "api_bindings": ["brain-mcp/app/goal_resources_api.py"],
                      "mutation_api_binding": "brain-mcp/app/declare_api.py",
                      "hand": "hermes",
                      "skills": ["goal-governance"],
                      "tasks": ["review", "propose", "mutate", "validate"],
                      # validate 由 OperationSpec.validators 派生;这里只留非写路径的 checkup。
                      "ops": {"checkup": ["python3 project/project-ops/checkup.py"]},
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
        # ⚠️ 用 `read()` 不是 `current()`:`Document.current()` 返回**对象**,
        #    而这里的读面契约是**原始映射**(旧实现就是 `__store__.read()`)。
        #    换成 `current()` 会静默改掉 `goal://focus` 的载荷形状 —— 读面漂移。
        return Focus.read()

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
    @write(target=Goal, fields=("why", "area", "title", "horizon", "success"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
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
            "success": list(success) if success is not None else None,
        }, after_write=_refresh_view)
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "area": entry.get("area"), "status": entry["status"]}    # 规则 11

    @write(target=Area, fields=("why", "title", "standard", "objects"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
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
            "objects": list(objects) if objects is not None else None,
        }, after_write=_refresh_view)
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "budget": entry["budget"], "status": entry["status"]}    # 规则 11

    # ── @document ────────────────────────────────────────────────────────
    @document(target=Focus, fields=("main_thread", "week_top", "not_doing"),
              approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
              writes=("goal/core/focus.yaml",))
    def focus_update(self, main_thread: str | None = None,
                     week_top: list[str] | None = None,
                     not_doing: list[str] | None = None):
        """改**当前注意力声明**(goal/core/focus.yaml —— 全系统一份,founder-only)。

        **没给 = 不碰**(不是"保留旧值"的兜底):本操作只改既有文档、不兼管新建,
        所以 `None` 一律当没提。**要清空某一项得给显式空值**(`[]` 或 `""`),
        不能靠"不传"来删 —— 手的 LLM 直接按这条调用。

        写入比 `goal_upsert` / `area_upsert` **更严**:三项全不给即拒
        (空调用清不掉焦点,也不产生一次无意义的审批 + 落盘)。
        出处 `domain-resource-protocol.md` §4.3:「focus 是 founder-only 的当前注意力声明,
        写入应比普通 goal/area 更严格,可单独建 `focus_update` mutation」。
        """
        if main_thread is None and week_top is None and not_doing is None:
            raise CitizenError(
                "focus_update 至少要给一项 —— 空调用不改任何东西,"
                "要清空某项请给显式空值([] 或 \"\")")
        return Focus.patch({"main_thread": main_thread,
                            "week_top": week_top,
                            "not_doing": not_doing}, after_write=_refresh_view)

    # ── @compile ─────────────────────────────────────────────────────────
    @compile(gate=lambda mgr: bool(Goal.rows()), status="planned")
    def review(self):
        """审查 Project→Area→Goal 链所需素材:断链 / 过期 / 无承载 / 预算错位。

        **只给素材,不给结论** —— join 是确定性的,在服务端做完;判断是模型的活。
        """
        raise NotImplementedError(
            "review 的方法体不在打样范围(ADR 0103 §不在本次范围)。"
            "本步只落 kind 与反射,让它进 L1 阶段档。")
