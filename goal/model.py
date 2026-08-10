"""Goal 域的**数据接口**(ADR 0103)。

取代 `goal/core/{areas,goals}.schema.json`(形状定义)与 `goal/api.py`(读门)。
`goal/core/*.yaml` 一个字节不动 —— 那是创始人手写的声明数据,仍在 git、仍可 diff。

## ⚠️ 字段声明顺序 == 落盘顺序

`Citizen.upsert()` 按 `__fields__` 的声明序组装,`store.render_entry` 用 `sort_keys=False`。
两个类的顺序**逐字对齐** `brain-mcp/usecases/appliers.py` 里那两段 `ordered = {...}`:

    Area:  title · why · budget · standard · status · objects      (appliers.py:580-581)
    Goal:  area · title · why · horizon · success · status         (appliers.py:490-491)

**改这里的顺序 = 改落盘字节。** 打样的对等性证明 #2 直接盯这一条。
"""
from domain import (
    Citizen,
    Document,
    YamlDoc,
    YamlList,
    derived,
    field,
    founder_only,
    invariant,
    item,
    nonempty,
    truncate,
)

_SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"


class Area(Citizen, store=YamlList("goal/core/areas.yaml", "areas", env="OC_GOAL_AREAS"),
            key="slug", key_field=field(pattern=_SLUG_PATTERN)):
    """永不结束的注意力领域 —— 持配额(budget)与维持标准(standard),不持终点。

    领域 ≠ 目标(ADR 0076 §一):领域永不结束、持 budget 与 standard;
    目标有终点、持 horizon 与 success,每条必填 `area` 指回这里。
    拆分前 `venture` 一条同时背着两者,字面意思是"创业 2026-Q4 到期" ——
    那是数据模型失真,展示层修不了。
    """

    # ★ 这里就是约束的唯一真相源。原 `core/areas.schema.json` 已于 G8-2 删除
    #   (删前证过覆盖:26 条 ⑨ 同步闸 + 46 条构造式反证全绿),现由
    #   `selftest_goal_reflect::_schema_coverage` 的构造式反证守着。
    title: str = truncate(30, minlen=1)
    why: str = nonempty(minlen=10, maxlen=500)
    budget: int = founder_only(0, minimum=0, maximum=100)
    standard: str = field("TODO(创始人):这个域什么算健康", minlen=5, maxlen=300)
    status: str = founder_only("paused", choices=("active", "paused", "archived"))
    objects: list[str] = nonempty(["Note"], maxitems=12,
                                  item=item(pattern=r"^[A-Z][A-Za-z]{1,30}$"))

    @derived
    def goals(self):
        """挂在本域下的目标 —— 反向引用,不存储、不会漂。"""
        return [g for g in Goal.all() if getattr(g.area, "key", None) == self.key]

    @invariant(scope="all")
    def active_budgets_sum_to_100(areas):
        """active 领域的配额之和必须是 100(全局不变式,ADR 0076)。"""
        total = sum(a.budget or 0 for a in areas if a.status == "active")
        assert total == 100, "active 领域 budget 合计 %s ≠ 100" % total


class Goal(Citizen, store=YamlList("goal/core/goals.yaml", "goals", env="OC_GOAL_GOALS"),
            key="slug", key_field=field(pattern=_SLUG_PATTERN)):
    """有终点的目标 —— 持 horizon(到期强制复盘)与 success(成果判据)。

    每条**必填单值 `area`** 指回它服务的那个领域:没有归属的目标算不进任何领域的份额,
    等于隐形(ADR 0076 归属唯一)。
    """

    # ★ 同 Area:约束的唯一真相源,原 `core/goals.schema.json` 已于 G8-2 删除。
    #   `area` 比那份旧 schema **更强**:它只查 slug 形状,
    #   这里是 active 领域的活引用(闭集直接进 MCP schema 的 enum)。
    area: Area = field(ref_where={"status": "active"})
    title: str = truncate(30, minlen=1)
    why: str = nonempty(minlen=10, maxlen=500)
    horizon: str = field("2099-Q4", pattern=r"^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$")
    success: list[str] = nonempty(["TODO(创始人):这个目标怎样算成功"],
                                  item=item(minlen=5, maxlen=200))
    status: str = founder_only("active", choices=("active", "done", "dropped"))

class Focus(Document, store=YamlDoc("goal/core/focus.yaml", env="OC_GOAL_FOCUS")):
    """当前主线与不做清单 —— 创始人的注意力声明,founder-only。

    它是 `Document` 不是 `Citizen`:判据是「问『哪一个 Focus?』有没有意义」——
    没有。单实例、无主键(ADR 0103 · lane-a 009 §1.1)。

    ## 这份文件的来历(自 `focus.yaml` 头注释迁来,2026-08-10)

    2026-07-28 从 `dumper/` 搬来:它是创始人手写的**声明**,与 `goals.yaml` /
    `areas.yaml` 同族(设计 `opc-cockpit.md` §6.2 明说「手动数据 = 人工 commit」;
    落点见 FIELD-MAP §2.1)。下一轮 dump 会把它带上快照顶条。

    > **为什么把这段搬进 docstring**:`YamlDoc.patch` 靠 `safe_dump` 整份重写,
    > **吃注释**(单例文档没有条目边界,文本手术无处下刀)。所以 `focus_update`
    > 第一次写这个文件时,那 5 行头注释就会消失。
    > 与其让它**默默**没掉,不如现在就把知识搬到它该在的地方 —— 类旁边。
    > 这正是 ADR 0103 的主张:声明与实现是同一个工件,散文该跟着形状走。
    > **`focus.yaml` 的字节此刻一个没动**;头注释会在第一次工具写时自然退场。
    >
    > ⚠️ 与 ADR 0104 拒绝给 infra 上 typed mutation **不矛盾**:
    > `components.yaml` 的散文在**条目内部**(14%),任何 header 机制都救不回来;
    > 这里的散文是**文件头**,可以整段迁走且不丢信息。两者差别在这一点上。
    """

    main_thread: str = nonempty(maxlen=200)
    week_top: list[str] = field(factory=list, item=item(minlen=1, maxlen=200))
    not_doing: list[str] = field(factory=list, item=item(minlen=1, maxlen=200))

    @classmethod
    def scheme(cls):
        # 类名是 Focus,域是 goal —— 默认取类名小写,这里必须覆盖
        return "goal"
