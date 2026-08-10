"""Project 域的**数据接口**(ADR 0103)。

取代 `project/core/project.schema.json`(形状定义)与 `project/materialize/api.py`(读门)。
`project/core/*.yaml` 一个字节不动。

## ⚠️ 字段声明顺序 == 落盘顺序

逐字对齐 `brain-mcp/usecases/appliers.py::_apply_project` 的 `data = {...}` 构造序:

    title · category · area · division · exposure · goals · members · description

`board` 排在最后:`_apply_project` **根本不写它**(见下),今天也没有任何项目用它,
所以它的位置是自由的 —— 但必须**声明**,否则 `check()` 会把它当未声明字段拒掉。

## 与 goal 那次不同的两处

① **store 是 `YamlDir`** —— 每个项目一份 `<slug>.yaml`,条目边界就是文件边界。
   代价是**手写注释会被吃掉**(`_apply_project` 的既有行为),这是欠账不是设计。

② **`_apply_project` 从头重建 `data`,不合并旧值** —— 任何 schema 合法却不在它
   写列表里的字段(如 `board`)会被**静默丢掉**。`Citizen.upsert` 是先拷旧行再合并,
   所以对象模型在这一点上**严格更安全**。今天没有项目用 `board`,两者输出一致;
   一旦有,新路会保住它、旧路会丢 —— 那是**改进**,记在这里以免被当成漂移。
"""
import contextvars as _contextvars

from domain import (
    Citizen,
    YamlDir,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
)

_SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"

# ── provenance 头 ────────────────────────────────────────────────────────────
#
# `appliers._apply_project` 在每份声明文件顶部写三行「这条是谁、什么时候落的」。
# 它**进落盘字节**,所以迁移期一个字都不能改(对等性证明 #2 直接盯它)。
#
# ⚠️ 为什么用 contextvar 而不是方法参数:意图 id 不是 Project 的字段,
# 塞进 `@write` 的签名会让它进 MCP schema —— 那是把内部溯源暴露给模型。
# bus 适配器写之前 set 一次,MCP 路径不 set(落到与旧路相同的缺省
# `mcp-project` / `?`,与今天逐字一致)。
#
# 这三行本身是欠账:provenance 该落 `mutation_contract` 审计,而不是文件头
# —— MCP 路径下它恒为「id=mcp-project 提交于 ?」,基本是噪音。修它属于「补齐」。
PROVENANCE = _contextvars.ContextVar("project_provenance", default=None)


def _header(slug, entry):
    intent = PROVENANCE.get() or {}
    return ("# project/core/%s.yaml — 声明层。本条由**公网意图**落地\n"
            "# (ADR 0071 功能面对等;意图 id=%s 提交于 %s)。\n"
            "# 它在 git 里 —— 有 diff、过 CI、可 revert;exposure 仍只能在私域改。\n"
            % (slug, intent.get("id") or "mcp-project", intent.get("submitted_at") or "?"))


class Project(Citizen,
              store=YamlDir("project/core", key="slug", exclude=("labels",),
                            header=_header, env="OC_PROJECT_CORE"),
              key="slug"):
    """一个项目 —— 身份、归属的 Area/Goal、成员可见性与物化落点。

    「一切皆项目」(ADR 0065):它不再只是 repo,个人成长/笔记/日常与创业平级。
    每个项目**必须归属一个 active 领域**(`area`,单值)—— 无主项目 = 注意力黑洞
    (ADR 0076 不变式 9)。
    """

    # 约束逐条对齐 core/project.schema.json —— 那份 JSON Schema 的唯一真相现在在这里。
    title: str = maxlen(80, minlen=1)
    category: str = nonempty()
    area: str = field(pattern=_SLUG)
    division: str | None = field(pattern=_SLUG)
    # ★ 单向门:已出境收不回,只能创始人在私域改(ADR 0071 §4)。
    #   与 goal.status 同属 founder_only —— 工具**完全**不能设,不是"只能经某条迁移设"。
    exposure: str = founder_only("private", choices=("private", "public"))
    goals: list[str] | None = field(item=item(pattern=_SLUG))
    # 可见性名单。**空数组与缺席不是一回事**:缺席 = 未分区(所有人可见,ADR 0091 §2
    # 「声明期的留白不是拒绝」);空数组 = 显式分区给零个人 = 谁都看不见。
    members: list[str] | None = field(maxitems=200, item=item(pattern=r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$"))
    description: str = nonempty()
    # 见模块 docstring:_apply_project 不写它,今天零数据在用,位置自由。
    board: str | None = field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")

    @invariant
    def area_must_be_active(self):
        """项目必须归属一个 active 领域(ADR 0076 不变式 9:无主项目 = 注意力黑洞)。

        ⚠️ 这里查的是**字符串闭集**而不是活引用,与 `Goal.area` 刻意不同:
        `Goal.area: Area` 是活引用,因为目标与领域是同一个域内的父子;
        项目跨域引用 goal 的 Area,做成活引用会让 `project` 在导入期依赖 `goal` ——
        两个公民之间的导入期耦合,代价大于收益。**跨域引用查闭集,域内引用用活引用。**
        """
        from goal.model import Area
        active = Area.keys(status="active")
        assert self.area in active, \
            "area '%s' 不在 active 领域闭集(允许 %s)" % (self.area, sorted(active))

    @invariant
    def goals_must_be_active(self):
        """服务的目标必须都在 active 闭集内(多对多、可跨领域、**可选**)。"""
        if not self.goals:
            return                              # 维护型项目只挂 area 不挂 goals
        from goal.model import Goal
        active = set(Goal.keys(status="active"))
        bad = [g for g in self.goals if g not in active]
        assert not bad, "goals 不在 active 目标闭集:%s(允许 %s)" % (bad, sorted(active))
