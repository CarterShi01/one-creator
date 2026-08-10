"""Team 域的**数据接口**(ADR 0103)。

两个公民,住两份声明源、两种 authority —— 这正是 `team_upsert` 当年把它们
合成一个 `scope` 参数所掩盖的区别(交接槽 008 §2 / lane-a 009 §1.2 裁决 A):

    Role      team/core/roster.yaml  的 `roles[]`      authority = domain-truth
    Resource  team/core/catalog.yaml 的 `resources[]`  authority = capability-catalog

## ⚠️ 字段声明顺序 == 落盘顺序

`Citizen.upsert()` 按 `__fields__` 声明序组装,`store.render_entry` 用 `sort_keys=False`。
两个类的顺序**逐字对齐今天文件里的实际键序**(机械统计,不是印象):

    Role      name · labels · model · description · bind            (45 条,4 种组合)
    Resource  name · labels · description · license|mcp|command|hook · metadata
                                                                    (125 条,8 种组合)

**改这里的顺序 = 改落盘字节。** 对等性证明 #2 直接盯这一条。

## 为什么把 schema 里的闭集原样搬进字段

`roster.schema.json` 的 `$defs.role` 与 `catalog.schema.json` 的 resource 项
**都是 `additionalProperties: false`** —— 键集**本来就是闭的**。
所以 typed 字段**不是一次收窄**,只是把已经存在的闭集换一种记法(证明 #1 因此守得住)。

一处刻意**不声明**:Role 的 `metadata` —— schema 里有、数据里零条在用,
留给它自然长出来(`Citizen.upsert` 的 `ordered.update(...)` 会把未声明键原样保留)。

> `cc-plugin` **曾经**也在这一列 —— 理由是「Python 标识符不能带连字符」。
> lane-a 的 `Field(source=)`(024 §3.1)解掉了它:属性名与存储键名从此是两个东西。
> 现在它是**声明字段**,虽然全仓 125 条里今天零条在用。

## ⚠️ `core/*.schema.json` 为什么**没有**随 G8 删掉

goal 的 G8-2 删了它的两份 schema,判据是「构造式反证全绿 ⇒ 类是 schema 的超集」。
**team 走不通**:实测 11 条约束,类接住 6 条、**漏 5 条**,漏的全部是**嵌套 payload 形状**
(`bind[]` 的元素结构 · `mcp` 块 · `hook.intent` 闭集 · `command` 块)。

根因是基座的字段系统**表达不了嵌套对象的内部结构** —— `mcp: dict` 反射成
`{"type":"object"}` 就到头了。goal 的字段全是扁平标量与标量列表,所以碰不到这堵墙。

⇒ 两份 schema 是这 5 类违例**今天唯一的岗**,不是历史包袱。
结论钉在 `team/team-ops/selftest_schema_coverage.py`,它会在基座长出嵌套契约时**主动提醒**可以删了。

## 正文侧车不是 store

`roles/*.md` `skills/*.md` `commands/*.md` 是**声明行的正文**,不是独立公民
(lane-a 006 §3:判据「能不能脱离声明行单独存在」)。`BodyFile` 是独立辅助件、
没有接进 `Citizen`,所以这里当**普通类属性**挂,由 Manager 显式取用。

`Resource` 的正文按 `labels.kind` 落在**两个不同目录**(skill→`skills/`、
command→`commands/`),所以它挂的是一张 kind→BodyFile 的表,不是单个侧车。
"""
from domain import BodyFile, Citizen, YamlList, field, invariant, item, nonempty

_ROLE_NAME = r"^[a-z][a-z0-9-]*$"


class Role(Citizen,
           store=YamlList("team/core/roster.yaml", "roles", key="name", env="OC_TEAM_ROSTER"),
           key="name", key_field=field(pattern=_ROLE_NAME)):
    """一个路由身份 —— A2A AgentCard 的 description 与 Hermes 路由串同源于此。

    `name` = 路由身份 = workflow/卡 assignee 的引用,greenfield 后保持稳定。
    """

    # 顺序即落盘序,见模块 docstring。可选字段一律**不给默认值** ——
    # 给了默认值 `Citizen.upsert` 会在缺席时补进去,那就是落盘字节变化。
    labels: dict = field()
    model: str | None = field()
    description: str = nonempty(minlen=1)
    # ★ 2026-08-11:`bind[]` 的元素结构从手写 schema 搬进类(`shape=`)。
    #   基座在 `93f78aa2` 就长出了 `shape=`(lane-a 交接单 020 §1 明确告知过并给了
    #   可粘的形状),而这里一直是光秃秃的 `field()` —— 于是 `{'skil': ...}` 这种拼写错误
    #   类放行、只有 schema 拦得住,而拼错的 bind 会**静默解析成 []**(那个角色悄悄少一项能力)。
    bind: list | None = field(item=item(shape={
        "skill":     field(annotation=str | None),
        "mcp":       field(annotation=str | None),
        "cc-plugin": field(annotation=str | None),
        "allow":     field(annotation=list | None, item=item(annotation=str)),
    }))
    metadata: dict | None = field()

    #: 角色 prompt 正文侧车,缺席合法(新角色还没写 prompt)。
    __body__ = BodyFile("team/core/roles")

    @classmethod
    def scheme(cls):
        """角色的稳定引用是 `agent://<name>` —— OC 的逻辑执行者身份
        (`system-topology.md` §Agent/Role;它不是 Hand)。
        默认取类名小写会得到 `role://`,那个 scheme 全仓没有人用。"""
        return "agent"

    @invariant()
    def labels_declare_hard_axes(self):
        """硬轴 `hand` 必须显式 —— 路由靠它选执行器,缺了就落不到手上。

        `project` 有 schema 缺省 `'*'`,`hand` 没有,所以只查这一个。
        """
        assert (self.labels or {}).get("hand"), "labels.hand 缺失(硬轴必须显式)"


class Resource(Citizen,
               store=YamlList("team/core/catalog.yaml", "resources", key="name", env="OC_TEAM_CATALOG"),
               key="name", key_field=field(minlen=1)):
    """全局能力注册表里的一条 —— skill / mcp / cc-plugin / command / hook。

    `labels.kind` 是协议判别位;`hand`/`project` 缺省 `'*'`(全局)。
    """

    labels: dict = field()
    description: str = nonempty(minlen=1)
    license: str | None = field()
    # 三个 kind-exclusive payload 块:形状逐字搬自 catalog.schema.json,
    # 闭集用 `choices=`(= schema 的 enum),未声明的键一律拒(= additionalProperties:false)。
    mcp: dict | None = field(shape={
        "transport": field(choices=("http", "stdio", "cli"), annotation=str | None),
        "endpoint":  field(annotation=str | None),
        "identity":  field(annotation=str | None),
    })
    # 属性名不能带连字符,存储键名必须是 `cc-plugin` —— `source=` 就是为这个(024 §3.1)。
    cc_plugin: dict | None = field(source="cc-plugin")
    command: dict | None = field(shape={
        "argument-hint": field(annotation=str | None),
    })
    hook: dict | None = field(shape={
        "intent":  field(choices=("session-start", "periodic-nudge", "post-turn", "pre-tool"),
                         annotation=str | None),
        "file":    field(annotation=str | None),
        "gate":    field(annotation=str | None),
        "matcher": field(annotation=str | None),
        "scope":   field(choices=("global", "role", "project"), annotation=str | None),
        "enabled": field(annotation=bool | None),
    })
    metadata: dict | None = field()

    #: 正文按 kind 分目录 —— 与 Role 的单一侧车不同,见模块 docstring。
    __bodies__ = {
        "skill": BodyFile("team/core/skills", exclude=("README",)),
        "command": BodyFile("team/core/commands", exclude=("README",)),
    }

    @classmethod
    def scheme(cls):
        """能力注册表住 `team://` 地址空间(旧 manifest 的 `refs.schemes: [team, agent]`
        就是这两条)。默认的 `resource://` 全仓没有人用。"""
        return "team"

    @classmethod
    def body_for(cls, kind):
        """该 kind 的正文侧车;没有正文概念的 kind(mcp/cc-plugin/hook)→ None。"""
        return cls.__bodies__.get(kind)

    @invariant()
    def labels_declare_kind(self):
        """`kind` 是协议判别位,缺了整条读不出该走哪个 payload 块。"""
        assert (self.labels or {}).get("kind"), "labels.kind 缺失(协议判别位)"
