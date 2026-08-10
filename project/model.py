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
import os as _os

from domain import (
    Citizen,
    YamlDir,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
    transition_only,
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
    # ⚠️ `nonempty` 不是"必填"是"给了就不许是空数组" —— schema 的 `minItems: 1`。
    #    `| None` 让它仍可缺席(一个项目可以还没挂目标),但**显式的 `goals: []`
    #    是坏数据**:那既不是"没挂"也不是"挂了",是一个说不清的中间态。
    #    (2026-08-10 · A-3 的 schema 对账抓到 —— A2 迁移时漏搬了这条。)
    goals: list[str] | None = nonempty(item=item(pattern=_SLUG))
    # 可见性名单。**空数组与缺席不是一回事**:缺席 = 未分区(所有人可见,ADR 0091 §2
    # 「声明期的留白不是拒绝」);空数组 = 显式分区给零个人 = 谁都看不见。
    # `uniqueItems` 同样是 A2 漏搬的 —— 那时基座还没有 `uniqueitems=`(它随 A3 才长出来)。
    members: list[str] | None = field(maxitems=200, uniqueitems=True,
                                      item=item(pattern=r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$"))
    description: str = nonempty()
    # 见模块 docstring:_apply_project 不写它,今天零数据在用,位置自由。
    # 退场轴(ADR 0106)。**词汇原样复用 `Area`,不造新词。**
    #   active   在做
    #   paused   这阵子不做 —— **可逆**。没有它,人一定会拿 archived 当暂停用,
    #            于是那道不可逆的门被当成可逆的使,比没有门更危险
    #   archived 退场态**不是删除** —— 声明仍在、`project://<slug>` 仍读得到,
    #            消失的只是它在**闭集**里的位置。**没有取消归档的回路**
    #            (同 `workitem_abandon`:一个可逆的终态不是终态)
    #
    # 修饰是 `transition_only` 而不是 Area/Goal 的 `founder_only`:project 是本仓
    # **唯一一个公网也能建**的声明公民(ADR 0071/0072),建的入口有三个、
    # 收的入口一个都没有 —— 那不是保守是残缺。而它比 founder_only **更严**:
    # `@write` 永远碰不到它,只有那三个 transition 能。
    status: str = transition_only("active", choices=("active", "paused", "archived"))
    board: str | None = field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")

    @classmethod
    def normalized(cls):
        """**归一后**的行(list[dict]),按 slug 序 —— 旧 `materialize/api.py::projects()` 的形状。

        ★ 这是**读投影,不是字段默认值**。归一补的三样(`board` 缺省 = slug ·
        `description` 去首尾空白 · `goals`/`members` 缺省 `[]`)只在读面出现;
        写面保原样 —— 若把它们做成字段默认值,`to_dict()` 会把 `members: []`
        写回声明文件,落盘字节就变了。

        复用 `project_resolver.project_view()`,**不手抄第二遍**(它有 8 条归一)。
        把 store 解析出的路径传下去,`OC_PROJECT_CORE` 重定向才能到底。
        """
        import sys as _sys
        from domain.store import REPO as _REPO
        model_dir = _os.path.join(_REPO, "project", "materialize", "model")
        if model_dir not in _sys.path:
            _sys.path.insert(0, model_dir)
        import project_resolver
        return project_resolver.load_projects(core=cls.__store__.path)

    @classmethod
    def refs(cls, *, include_retired=False):
        """`project://<slug>` **活**闭集 —— 给别的域做外键校验用。

        ⚠️ **只收 `active`**(ADR 0106)。闭集是**给 agent 用的选项集**,
        不是给人看的档案 —— 两者今天曾被同一个函数回答,于是「这个项目还在不在」
        与「还该不该往里放新东西」被压成了同一个问题。

        `paused` 也不收:暂停的意思就是「这阵子别往里放」。
        要档案视图给 `include_retired=True`,或直接 `keys()`。
        """
        slugs = cls.keys() if include_retired else cls.keys(status="active")
        return {"project://%s" % slug for slug in slugs}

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
