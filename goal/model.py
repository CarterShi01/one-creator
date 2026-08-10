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
    YamlDoc,
    YamlList,
    derived,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
)


class Area(Citizen, store=YamlList("goal/core/areas.yaml", "areas", env="OC_GOAL_AREAS"),
            key="slug"):
    """永不结束的注意力领域 —— 持配额(budget)与维持标准(standard),不持终点。

    领域 ≠ 目标(ADR 0076 §一):领域永不结束、持 budget 与 standard;
    目标有终点、持 horizon 与 success,每条必填 `area` 指回这里。
    拆分前 `venture` 一条同时背着两者,字面意思是"创业 2026-Q4 到期" ——
    那是数据模型失真,展示层修不了。
    """

    # 约束逐条对齐 core/areas.schema.json —— 那份 JSON Schema 的**唯一真相**现在在这里。
    title: str = maxlen(30, minlen=1)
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
            key="slug"):
    """有终点的目标 —— 持 horizon(到期强制复盘)与 success(成果判据)。

    每条**必填单值 `area`** 指回它服务的那个领域:没有归属的目标算不进任何领域的份额,
    等于隐形(ADR 0076 归属唯一)。
    """

    # 约束逐条对齐 core/goals.schema.json。`area` 比 schema **更强**:
    # schema 只查 slug 形状,这里是 active 领域的活引用(闭集直接进 MCP schema 的 enum)。
    area: Area
    title: str = maxlen(30, minlen=1)
    why: str = nonempty(minlen=10, maxlen=500)
    horizon: str = field("2099-Q4", pattern=r"^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$")
    success: list[str] = nonempty(["TODO(创始人):这个目标怎样算成功"],
                                  item=item(minlen=5, maxlen=200))
    status: str = founder_only("active", choices=("active", "done", "dropped"))

    @invariant
    def area_must_be_active(self):
        """目标必须归属一个 active 领域。"""
        status = getattr(self.area, "status", None)
        assert status == "active", \
            "area '%s' 不是 active 领域" % getattr(self.area, "key", self.area)


class Focus:
    """当前主线与不做清单 —— 创始人手写的单例声明,founder-only,无写口。

    它不是 `Citizen`:没有主键、没有列表、今天也没有任何 mutation。
    硬套 `Citizen` 只会给基类塞一个只服务它一个的分支。
    """

    __store__ = YamlDoc("goal/core/focus.yaml", env="OC_GOAL_FOCUS")

    @classmethod
    def current(cls):
        return cls.__store__.read()

    @classmethod
    def scheme(cls):
        return "goal"
