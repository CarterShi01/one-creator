"""Infra 域的**数据接口**(ADR 0103)。

三个公民,三张平级的表(形态与 goal 一模一样 —— `YamlList` × 3):

    Machine    core/machines.yaml    的 `machines[]`     节点
    Hand       core/hands.yaml       的 `hands[]`        执行席位
    Component  core/components.yaml  的 `components[]`   机制/硬件/账号

## ⚠️ 本域零写口 —— ADR 0104 裁定的,不是没做完

`infra` 的写是 `infra-manager` profile **直编 as-code YAML**,刻意无 typed mutation:
审计边界是 git commit(带 author 与 diff),不是 `mutation_contract`。
三条支撑判据与重开条件见 [ADR-0104](../docs/adr/0104-infra-write-model-profile-direct-edit-without-contract.md)。

⇒ 这里的类**只服务读**:给 `keys()` 闭集、给 manifest 派生 `truth.paths` 与 `refs`,
**永不长 `@write`**。按清单 §3「按风险缩放」,0 mutation 只要证明 #1/#3;
而 infra 连 MCP 面都没有(`resources.read` 与 `l3.tools` 都是空的),
两道证明的对象都是**空集** —— 真正承重的是证明 #4(名录切片)。

## ⚠️ 2 缩进不是问题(因为零写口)

`infra/core/*.yaml` 的列表项是 **2 缩进**,而 `YamlList` 的文本手术
(`upsert_entry`)只吃零缩进。**那条前提只在写路径上成立** ——
读走 `yaml.safe_load`,缩进多少都一样。
所以 018 §B-2 提醒的"给它加写口前要先改格式"成立,但 ADR 0104 恰恰裁定**不加写口**,
⇒ **不需要改格式**,也就不动创始人手写的那三份声明的任何一个字节。

## 嵌套 payload 的约束仍在 `core/*.schema.json` 里

`doctor: {check}` · `recovery: {how, data}` · `capacity: {max_active}` 都是嵌套对象,
而基座的 `Field` 表达不了嵌套对象的内部结构(同 team,见
`team/team-ops/selftest_schema_coverage.py`)。
⇒ **infra 的三份 schema 同样不可删**,它们是那些内部形状今天唯一的岗。

## 跨表不变量留在 `infra/api.py`

`machine_ref` 指向已知 Machine · `engine` ∈ team 引擎闭集 · 三张表 name 全局唯一 ·
`surfaces` 不许两条组件同时声明 · `depends_on_refs` 必须指向已知组件 ——
这五条今天在 `api.py::validation_errors()` 里,由 `infra-ops/validate.py` 跑。
**刻意不搬进 `@invariant`**:它们要同时看三张表 + team 的 `hands.yaml`,
搬过来会变成"公民互相 import"的耦合,而 `api.py` 本来就是本域的 `public_read_boundary`。
"""
from domain import Citizen, YamlList, field, item, nonempty

_NAME = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
_REF = r"^(machine|hand|infra)://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"

# 七种探针 —— 闭集。`components.yaml:10–17` 那段注释**就是一份住在注释里的类型定义**,
# 搬到这里它才第一次被校验。
#
# ⚠️ `declared` 不在闭集里,这是刻意的:它是一个 null-object,意思是"没有检查"。
#    而"没有检查"在新模型里的表达是 **没有 Expectation**,不是有一条假的。
_PROBE_KINDS = ("container", "host-cron", "gateway", "backup-age", "port", "path", "cmd")


class Machine(Citizen,
              store=YamlList("infra/core/machines.yaml", "machines", key="name",
                             env="OC_INFRA_MACHINES"),
              key="name", key_field=field(pattern=_NAME)):
    """一台节点 —— 换机必重建、或坏了会疼的那种。"""

    title: str = nonempty(minlen=1)
    description: str | None = field()
    platform: str = field(choices=("linux", "windows", "macos"))
    machine_type: str = field(choices=("virtual", "physical"))
    layer: str | None = field()
    area: str | None = field()
    trust_zone: str | None = field()
    declared_in: str | None = field()
    critical: bool | None = field()
    doctor: dict | None = field()          # {check: …} —— 内部形状归 schema,见模块 docstring
    recovery: dict | None = field()        # {how, data}
    presence: str | None = field()

    @classmethod
    def scheme(cls):
        return "machine"


class Hand(Citizen,
           store=YamlList("infra/core/hands.yaml", "hands", key="name",
                          env="OC_INFRA_HANDS"),
           key="name", key_field=field(pattern=_NAME)):
    """一个执行席位 —— Engine × Machine 的具体落点(它不是 Role)。"""

    title: str = nonempty(minlen=1)
    description: str | None = field()
    engine: str = nonempty(minlen=1)       # ∈ team/core/hands.yaml 的引擎闭集(api.py 查)
    machine_ref: str = field(pattern=r"^machine://.+$")
    status: str | None = field()
    modes: list | None = field()
    area: str | None = field()
    declared_in: str | None = field()
    critical: bool | None = field()
    doctor: dict | None = field()
    recovery: dict | None = field()
    presence: str | None = field()
    capacity: dict | None = field()        # {max_active: n}

    @classmethod
    def scheme(cls):
        return "hand"


class Component(Citizen,
                store=YamlList("infra/core/components.yaml", "components", key="name",
                               env="OC_INFRA_COMPONENTS"),
                key="name", key_field=field(pattern=_NAME)):
    """一件机制 / 硬件 / 账号 —— 入选判据:换机必重建、或坏了会疼。

    ⚠️ 它的 ref scheme 是 **`infra://`**,不是 `component://`。
    旧 manifest 的 `refs.schemes` 第三格写的是 `component` —— 那是**说了假话**:
    全仓 `component://` 出现 **0 次**、`infra://` 出现 10 次
    (`api.py::resolve` 的表键、`resources()` 拼的 ref、components.yaml 的
    `depends_on_refs` 全是 `infra://`)。G7 降派生时这一格会被自动纠正。
    """

    layer: str | None = field()
    area: str | None = field()
    category: str = field(choices=("mechanism", "hardware", "account"))
    domain: str | None = field()           # 仅 category=mechanism 填,前期写死封闭集
    critical: bool | None = field()
    doctor: dict | None = field()
    recovery: dict | None = field()
    declared_in: str | None = field()
    surfaces: list | None = field()
    depends_on_refs: list | None = field()
    presence: str | None = field()

    @classmethod
    def scheme(cls):
        return "infra"


class Expectation(Citizen,
                  store=YamlList("infra/core/expectations.yaml", "expectations",
                                 key="name", env="OC_INFRA_EXPECTATIONS"),
                  key="name", addressable=False,
                  key_field=field(pattern=_NAME)):
    """一句**关于**系统的断言 —— 它不是系统里的一个东西。

    ## 为什么它必须独立成型

    `doctor` 此前是节点上的一个字段,于是**一个节点只能有一条检查**。两个后果:

    ① 想给一个对象加第二条断言,就得**伪造一个组件**。`records-substrate-drift`
       这类条目的全部内容就是 `doctor` + `recovery`,它们穿着 Component 的外衣,
       实际是断言。
    ② 想表达"这个对象没人看着",只能写 `doctor: {check: declared}` —— 一个
       null-object。全仓 7 条这么写,而"没有检查"本该在**数据形状**上直接可见。

    独立之后:一个节点挂 0..n 条断言;`declared` 不再需要存在;
    探针的 7 种 kind 第一次被校验(此前是按字符串前缀分发的注释约定)。

    ## `severity` 为什么在这里而不在节点上

    `critical` 回答的是"**这条红了要不要叫醒人**" —— 那是**断言**的属性,不是节点的。
    同一个节点可以有一条必须叫醒人的断言和一条只记账的断言。

    ## 不可寻址

    `addressable=False`:断言由它的 `asserts` 目标反查,全系统没有一处写
    `expectation://x`。声明成可寻址会让 manifest 的 `refs.schemes` 多一个
    谁都不解析的 scheme。
    """

    asserts: str = field(pattern=_REF)          # 断言的对象(machine/hand/infra ref)
    probe: dict = field(
        shape={"kind": field(choices=_PROBE_KINDS, annotation=str),
               "args": field(annotation=list, maxitems=4,
                             item=item(annotation=str, nonempty=True)),
               "timeout_s": field(annotation=int | None, minimum=1, maximum=600)},
        required=["kind", "args"])
    severity: str = field(choices=("critical", "warn"))
    why: str | None = field(maxlen=400)


class Procedure(Citizen,
                store=YamlList("infra/core/procedures.yaml", "procedures",
                               key="name", env="OC_INFRA_PROCEDURES"),
                key="name", addressable=False,
                key_field=field(pattern=_NAME)):
    """一类事的**标准路径** —— 写终态,不写步骤散文。

    ## 为什么不写步骤

    「怎么做」今天散在 8 份 runbook + `external/*/README.md` 的接入路线图里,
    **而散文会烂**:`external/mcp/inbound/README.md` 自称 "✅ LIVE",它描述的
    `server.py` / `docker-compose.inbound.yml` 在仓里根本不存在。

    所以规程只声明两样,都是**从活声明算出来、烂不掉**的:

        produces    跑完之后图上**该有什么** ⇒ `produces − 现状` = 你还差什么
        exemplars   这条路径的**已完成实例** ⇒ agent 直接展开它们的当前子图当模板

    ## `produces` 的硬约束:**只写可验证的**

    每一条都必须能对着 `api` 的读面判真假。不可验证的步骤(如"去 gateway 配路由")
    归 `gates` / `refs`,**不许混进 `produces`** —— 混进去会让
    `procedure_diff()` 对已完成的 exemplar 也报差,那份差集就再没人信。

    这条约束由 selftest 强制:**每个 exemplar 必须满足它自己的规程,差集恒为空。**

    ## 这是漂移体检机的第三根轴

        records-substrate-drift    【声明 ↔ 现实】
        project-declaration-drift  【物化 ↔ 声明】
        procedure_diff             【规程 ↔ 声明】   ← 本类
    """

    title: str = nonempty(maxlen=60)
    subject_hint: str = nonempty(maxlen=200)     # `{subject}` 该填什么
    produces: list = field(
        nonempty=True, maxitems=16,
        item=item(annotation=dict,
                  shape={"kind": field(choices=("component", "capability",
                                                "expectation", "edge"),
                                       annotation=str),
                         "name": field(annotation=str | None, maxlen=120),
                         "asserts": field(annotation=str | None, maxlen=120),
                         "rel": field(annotation=str | None, maxlen=40),
                         "src": field(annotation=str | None, maxlen=120),
                         "dst": field(annotation=str | None, maxlen=120),
                         "where": field(annotation=dict | None),
                         "why": field(annotation=str | None, maxlen=300)},
                  required=["kind"]))
    exemplars: list = field(nonempty=True, maxitems=8,
                            item=item(annotation=str, pattern=r"^[a-z0-9._-]+$"))
    gates: list | None = field(maxitems=8, item=item(annotation=str, maxlen=300))
    refs: list | None = field(maxitems=8, item=item(annotation=str, maxlen=200))
