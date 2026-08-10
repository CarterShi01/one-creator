---
doc: design
title: "一级公民对象模型 — model.py 数据接口 · manager.py 操作接口 · MCP 面全反射派生"
status: current
summary: "一级公民从『YAML manifest 描述散在别处的实现』收成『一个类同时承载数据形状与操作面』:core/ 只剩人手写声明数据、model.py 是数据接口(取代 api.py 与 core/*.schema.json)、manager.py 是操作接口(取代 domain.yaml 与 brain-mcp 里的 tool/resource 定义);三种方法 kind(@read/@write/@compile)反射成 MCP 面,四层披露是同一个类的四种投影深度;类型注解 area: Area 直接变成 schema enum,founder_only 字段根本不生成参数;声明层零新依赖(stdlib+PyYAML),写路径机械件一律复用。goal 为打样样本;2026-08-11 七个公民全部迁完(G0-G8),workitem 的直写路径清零"
canon: citizen-object-model
adrs: ["0103", "0102", "0101", "0099", "0091", "0073", "0076"]
last_reconciled: "2026-08-11"
---

# 一级公民对象模型

> **本章 = 系统某一面的目标状态(单一真相源)。** ✅ **七个公民全部迁完**(2026-08-11)——
> goal · project · team · workitem · context · architecture · infra。
> 迁移终局与遗留裁决见 [`../handoff/2026-08-10-citizen-migration/029-closeout.md`](../handoff/2026-08-10-citizen-migration/029-closeout.md)。
> 决策与取舍见 [ADR-0103](../adr/0103-citizen-as-object-model-and-manifest-reflection.md);
> 执行步骤见 [`../briefs/goal-citizen-object-pilot-spec-and-plan.md`](../briefs/goal-citizen-object-pilot-spec-and-plan.md)。

## 0.0 落地实况(goal 打样,2026-08-10 跑完)

九步全部落地(G0–G8,9 个 commit,每个独立可 revert),四道对等性证明全绿:

| 证明 | 结果 |
|---|---|
| #1 工具面 | 参数集与 G0 冻结基线一致 · 无 budget/status · `area` 是 active 闭集 enum |
| #2 落盘字节 | 六条用例跑旧/新两条路,`goals.yaml`/`areas.yaml` **逐字节相同** |
| #3 读面 | 5 个模板 + 有序 list(13/12 条)+ **13 个 URI 的 read() 逐字节相同** |
| #4 名录 | catalog 切片 4 处差异,逐条核实(1 计划内 · 2 装饰性 · **1 是修正**) |

**验收硬条件全部满足**:`team/core/commands/ocgoal.md` 零改动 ·
`goal/core/*.yaml` 零改动 · 全量回归 14 项全绿。

**这一轮真正捡到的三件事**(都不是"少写了代码",是"发现了说谎的地方"):

1. **manifest 在撒谎** —— 手写 `validate_after` 只登记了一道闸,而写一条 goal
   从来都跑两道(`validate_goals` + `validate_projects`)。降为派生的第一天就露馅。
2. **类当时不是 schema 的超集** —— 缺 minLength / 数值范围 / enum / pattern /
   maxItems / 元素形状共 9 类。补进字段修饰后,用 21 条构造式反证证明了覆盖。
3. **手改路径上没有岗** —— `Citizen.check()` 只在写路径跑,而创始人是手改 YAML 的。
   `validate_goals.py` 现在也跑 `check_all()`,否则"约束搬进类"对手改等于没搬。

两处与计划的偏离,已在 brief 里逐条记账:`goal_resources.py` 改为**零逻辑委派**
而非删除(四个消费者未迁);`core/*.schema.json` **未删**(删它的前置门是装
`jsonschema` 验一遍,本机无 pip),改为加一道 schema↔类同步闸把那份重复焊死。

## 0. 一句话与判据

> **一个一级公民 = 一个数据类(`model.py`)+ 一个操作类(`manager.py`)。**
> MCP 的工具、资源、schema、白名单、以及 `domain.yaml` 本身,**全部由这两个类反射派生**。

**判据:一件事只写一处。** 不是"CI 抓到两份清单漂了",是**没有第二份可漂**。

这一面的上游约束有两条,都不可动摇:

| 约束 | 内容 |
|---|---|
| **通道恒为 MCP** | 手的 context 里只有 function call。没有 shell、不起子进程、服务端不跑第二个 LLM |
| **声明层零新依赖** | 基类只用 stdlib + PyYAML(与 `goal/api.py` 今天的依赖面一致)。pydantic 不许下沉 |

---

## 1. 骨架:四段 → 五段,不新增目录

```
<citizen>/
├── core/          ① 声明源 —— 只剩人手写的 YAML 数据
├── model.py       ② 数据接口 —— class 定义(取代 core/*.schema.json + api.py)
├── manager.py     ③ 操作接口 —— class Manager(取代 domain.yaml + brain-mcp 的 tool/resource 定义)
├── materialize/   ④ 确定性编译器 —— 不变
└── <x>-ops/       ⑤ 治理工具箱 —— 收窄(类型系统能表达的那些消失)
```

`model.py` 与 `manager.py` 落在今天 `api.py` 的位置(顶层),**一个位置变两个文件**。

| 今天 | 之后 | 是什么 |
|---|---|---|
| `core/*.schema.json` | `model.py` 的类型注解 | 数据接口 |
| `api.py`(公共读门) | `manager.py` 的 `@read` | 操作接口 · 读 |
| `domain.yaml: mutations[]` | `manager.py` 的 `@write` | 操作接口 · 写 |
| 命令散文里的编译活 | `manager.py` 的 `@compile` | 操作接口 · 编译 |

### 1.1 读门为什么可以并进 `manager.py`

[`declaration-modules.md`](declaration-modules.md) §3 给读门三条理由,逐条由类承担:

| 读门为什么必须唯一 | 谁承担 |
|---|---|
| ① 声明格式可迁移 | `store=YamlList(...)` 是类的元数据,换存储只动这一行 |
| ② 唯一挂点(默认值 · 派生字段 · 跨表 join · 校验) | 字段默认值 · `@derived` · 引用 · `@invariant` |
| ③ 位置自由 | 同上 |

**"公共面要显式"这条没丢**:`Goal` 类的裸属性是内部结构,
**只有 `Manager` 上带 `@read` 的方法才是公共读面**。读门没有消失成"什么都公开",
它变成了与写门并排的一组装饰器。

### 1.2 `core/` 的语义第一次全仓无例外

`*.schema.json` 是**形状定义**,不是声明,搬进 `model.py` 反而更合规。搬完之后:

> **`core/` = 人手写的声明数据。判据「有 `core/` ⟺ 有 as-code 声明源 ⟺ 是一级公民」
> 在目录形状上直接可见,不用查表。**

连带:**`domain/` 不该有 `core/`** —— ADR 0101 自己写了它"没有声明源",
今天那个目录名是借来的。三个基类平铺在 `domain/` 顶层。

---

## 2. 元规范:`domain/`

```
domain/
├── citizen.py      class Citizen        ← 取代 core/domain-manifest.schema.json
├── manager.py      class Manager + @read/@write/@compile
├── field.py        founder_only · derived · invariant · maxlen · nonempty
├── store.py        YamlList —— 保注释的文本手术 + 锁 + 原子写
├── schema.py       类型注解 → JSON Schema(手写,约 80 行)
├── atomic_file.py  ← 从 brain-mcp/kernel/ 下沉(stdlib-only,方向必须是 brain-mcp → domain)
└── ops/            结构闸 + gen-catalog.py
```

**`domain/` 依然不是一级公民** —— 它没有 `core/`、没有声明数据。它是①声明面的出生控制。

> ⚠️ **打样期 `domain/core/domain-manifest.schema.json` 保留,与新基类并存。**
> 另外六个公民的 `domain.yaml` 还靠它校验;删它是七个公民全迁完之后的事。
> 上面那棵树是**终态**。同理 `brain-mcp/kernel/atomic_file.py` 会留一个薄 shim
> 指向下沉后的 `domain/atomic_file.py`(仓内 6 处 `import atomic_file` 因此零改动)。

### 2.1 `Citizen` 的契约

```python
class Citizen:
    """一个一级公民的实例类型。子类声明字段,不声明行为。"""

    def __init_subclass__(cls, *, store=None, key="slug", **kw):
        cls.__store__     = store          # 持久化在哪
        cls.__key__       = key            # 主键字段名
        cls.__fields__    = _collect(cls)  # 从 __annotations__ + 类属性收集
        cls.__invariants__= _invariants(cls)

    # ── 类级读面 ────────────────────────────────────────────
    @classmethod
    def all(cls) -> list["Citizen"]: ...
    @classmethod
    def get(cls, key) -> "Citizen": ...        # 缺失 raise CitizenNotFound(不返回 None)
    @classmethod
    def keys(cls, **where) -> list[str]: ...   # ★ 闭集 —— schema enum 的唯一来源

    # ── 实例 ────────────────────────────────────────────────
    def to_dict(self) -> dict: ...             # 字段声明顺序 == 落盘顺序
    def check(self) -> list[str]: ...          # 跑本实例的 @invariant
```

五条硬性质:

1. **`get()` 缺失就抛,不返回 `None`。** 与 `architecture/api.py::ArchitectureModelError`
   同一条纪律:读不到就响亮地说,不静默降级。
2. **`keys()` 是闭集的唯一来源。** schema enum、外键校验、命令的候选列表都从它来,不各自算一份。
3. **字段声明顺序 == 落盘顺序。** `to_dict()` 按 `__fields__` 的声明序输出,
   `YamlList` 用 `sort_keys=False` 落盘 —— 这是与今天 `_apply_goal` 那段 `ordered = {...}`
   逐字节对齐的前提。
4. **读不跑不变量。** `all()` / `get()` 只做加载与解引用,**不跑 `@invariant`**;
   `check()` 只在**写后**与 `<x>-ops/` 里跑。理由:创始人手改坏一个字段,今天只是
   `validate_goals.py` 报红;若读也跑不变量,整个读面会全炸 —— 那是比问题本身更坏的故障。
5. **引用解析失败不抛,置 `BrokenRef(raw)`。** 一条坏引用不该让 `Goal.all()` 整体不可用;
   `check()` 负责把它报出来。这与 ① 不冲突:`get("不存在")` 是"你要的东西不在"(抛),
   `all()` 里某条的 `area` 指不到是"数据有一处坏"(标记)。

### 2.2 字段修饰(`field.py`)

| 修饰 | 反射后果 | 取代今天的 |
|---|---|---|
| `founder_only(default)` | **`@write` 的参数里根本不生成它** | 签名故意不含参数 · ingress 白名单 · applier `raise` · selftest 签名断言 · `forbidden_fields` · 命令红线散文(**六处**) |
| `maxlen(n)` / `nonempty()` | schema 的 `maxLength` / `minLength` | applier 里的 `[:30]` 截断、`if not x: raise` |
| `@derived` | 不存储、不进写面;进 `@read` 的返回 | `goal_resources.py` 里手算的字段 |
| `@invariant` | `check()` 与 `ops` 结构闸都跑它 | `validate_goals.py` 的规则 · `validate_projects.py` 的跨表对账 |

**`founder_only` 不是"传了会被拒",是 schema 里没有那个参数。** 模型看不见的东西,谈不上绕过。

### 2.3 `Manager` 的契约

```python
class Manager:
    """一个域的操作面。它同时是这个域的 profile 定义。"""

    def __init_subclass__(cls, *, owns=(), profile=None, domain=None, **kw):
        cls.__owns__    = owns      # 这个 manager 管哪些 Citizen
        cls.__profile__ = profile   # roster 里的 profile 名 —— roster 是本字段的投影
        cls.__domain__  = domain or _infer(cls)
```

**一个类两个身份**:这个域对外的方法面(反射成 MCP)+ 那个 profile 的定义。
`roster.yaml` 与 `profile_ask` 的白名单都是 `Manager.__subclasses__()` 的投影 ——
manager 同步问题在这里结掉,不是"被守住",是没有第二份。

---

## 3. 方法 kind(闭集)

| kind | 反射成什么 | 判据 | 自动挂什么 |
|---|---|---|---|
| `@read(address=...)` | 有稳定地址 → **resource**;需查询 → tool | [`disclosure-plane.md`](disclosure-plane.md) 主张一「有没有地址」,**由 `address=` 有无自动判**,不用人裁 | visibility 过滤 |
| `@write(approval=…, revalidate=[…])` | tool | 改 truth | approval 三元组参数 · `mutation_contract` 审计 · 写后 revalidate · 失败整文件回滚 |
| `@compile(gate=…)` | tool | 把判断素材 join 好交给**手的** LLM | 状态门控(不满足就不列进 L1) |

★ 2026-08-11:写族已从 `@write` 一种**长到五种** —— 打样期只有 goal/project 那类
「读旧值 · 合并 · 落盘」的扁平写,workitem 迁进来才逼出其余四种:

| 写 kind | 什么形状 | 基座替你做什么 |
|---|---|---|
| `@write(mode="create")` | 只建不改 | `idempotent_on` 相同 = 重放 no-op,不同 = 冲突 |
| `@transition(state_field=, from_=, to=)` | 状态迁移 | 非法迁移**落不下去**;证据字段与状态同一次 CAS 落 |
| `@append(into=, identity=)` | 只增不改的台账 | 按 identity 去重;**一条都不新就真的不写**(幂等 ≠ 效果一样) |
| `@amend(into=, select=, sets=)` | 改数组里某几条的某个字段 | 逐条 guard;无真改动不落盘 |
| `@document` | 单例文档(没有主键) | 与上面同一套前置/审批/审计 |

**这一格就是本次迁移的技术核心**:把「这是哪一种改动」从实现细节**提升成声明**,
于是那一类改动的协议(CAS / 幂等 / 审批 / 校验 / revision 顶格)由基座实现一次,
七个域共享 —— 而不是每个域各抄一份、各带各的 bug。

**`@compile` 是被舍弃的 code-as-action 的替身。** 手不能自己遍历对象图,
那就让服务端把它需要的那次遍历做完再给它:

```
join 是确定性的 → 服务端做完
判断是模型的活 → 交给手
```

`review()` 不返回结论,返回 `{orphan_goals, expired, budget_drift, criteria}`。
这是 CLAUDE.md 那台上下文编译器在「给 agent 的分辨率」上的落地。

> ⚠️ **`Citizen` 与 `Manager` 的方法体不许是 `...`。** 论文那条 LLM 补全方法体需要
> 拥有 agent loop,OC 不拥有手的 loop;而声明层的写必须确定性(编译器是纯函数)。
> 这条在 `domain/ops/` 里是断言,不是注释。

---

## 4. 类型注解怎么变成 schema(`domain/schema.py`)

| 注解 | 生成的 JSON Schema | 说明 |
|---|---|---|
| `str` / `int` / `bool` | `{"type": "string"｜"integer"｜"boolean"}` | |
| `list[str]` | `{"type":"array","items":{"type":"string"}}` | |
| `X \| None = None` | 同 `X`,不进 `required` | |
| **`area: Area`** | **`{"type":"string","enum": Area.keys(status="active")}`** | ★ 外键在 schema 层就传不错 |
| `maxlen(30)` | `+ {"maxLength": 30}` | |
| `founder_only(...)` | **不生成** | |
| docstring | `description` | |

`area: Area` 那一行取代今天的六处(`_valid_areas()` · ingress 形校验 · applier 两道 `raise` ·
`api.py::area_refs()` · `validate_projects` 不变量 9 · `domain.yaml: refs.schemes`),
而且性质变了:**今天是写进去再校验再回滚,之后是模型在语法上就传不出那个值。**

反射器在**调用前**把字符串强制成对象(`Area.get(v)`),方法体里拿到的永远是对象。

---

## 5. 四层披露 = 同一个类的四种投影深度

手的 context 里只有 function call,所以披露必须完全表达在「哪些 function 出现 + description 怎么写」上。

```
L0 常驻(每会话):
    goal(...) project(...) team(...) work(...) context(...) infra(...) arch(...)
        ↑ 7 个域路由器,每个 = Manager 类 docstring 首行
    approval_prepare(...)  +  ~8 个工作循环写动词

L1 下钻(调了域路由器之后,在【返回值】里):
    goal() → "这个域现在能做:
                goal_areas   看领域与配额(3 个 active)
                goal_review  审查 Project→Area→Goal 链(2 个目标过期)
                goal_upsert  建/改目标  ⚠️ 需先 approval_prepare
              读:goal://focus · area://index · goal://index"

L2 展开(真要调时):  goal_upsert 的完整 typed schema
L3 数据(执行中):    goal://index 等 resource,零常驻
```

| 层 | 数据源(单一) |
|---|---|
| **L0** | `Manager` 类 docstring 首行 × 7 |
| **L1** | 方法名 + 方法 docstring 首行,经 `@compile(gate=…)` 状态过滤 |
| **L2** | 方法签名 → JSON Schema + 完整 docstring |
| **L3** | `@read(address=…)` → resource URI |

**两条关键性质:**

1. **L1 不靠协议换工具集。** [`disclosure-plane.md`](disclosure-plane.md) §5 已裁定不押注
   `notifications/tools/list_changed`(CC 按 server name 缓存 · Codex 拒绝实现)。
   L1 是**一个 function 的返回值** —— 带内披露,零协议依赖。
2. **常驻 = O(域数)。** 加一个方法 → +0;加一个域 → +1 行。

> 📌 [`disclosure-plane.md`](disclosure-plane.md) §9 **未决 1**(`phases` 写在能力上还是命令上)
> 在此结清:**写在方法上**,而域路由器的返回值就是那张"一眼读全"的表 ——
> 而且它是运行时算的、带状态门控,比派生一张静态表更强。当时顾虑的"阶段档不可一眼读全"消失。

---

## 6. 反射器 `brain-mcp/kernel/boundary/citizen_reflect.py`

```python
def register(mcp, manager_cls, *, io, principal, role):
    """把一个 Manager 类反射成 MCP 面。7 个公民共用这一份。"""
    for name, m in public_methods(manager_cls):
        if m.__kind__ == "read" and m.__address__:
            mcp.resource(m.__address__)(bind(m))                 # 有地址 → resource
        else:
            mcp.tool()(bind(m, schema=schema.of(m),              # 其余 → tool
                            description=m.__doc__,
                            visible=persona.can(principal, role, m)))
```

**边界(复用 `team-layout.md` 那条铁律):`domain/` 是设计时(什么算一个公民),
brain-mcp 是运行时(公民怎么被调用)。** 反射器属③控制面,按
[`brain-mcp-architecture.md`](brain-mcp-architecture.md)「聚合与注册留在 app」落 `app/`。

**工具名 = 方法名。** 没有映射表。打样期这是硬要求:`goal_upsert` / `area_upsert`
逐字节不变,`/ocgoal` 一个字不改。

---

## 7. 样本:`goal`

### 7.1 `goal/model.py`

```python
"""Goal 域的数据接口。"""
from domain import Citizen, YamlList, founder_only, maxlen, nonempty, derived, invariant

class Area(Citizen, store=YamlList("goal/core/areas.yaml", "areas"), key="slug"):
    """永不结束的注意力领域 —— 持配额(budget)与维持标准(standard),不持终点。

    领域 ≠ 目标:领域永不结束、持 budget 与 standard;目标有终点、持 horizon 与 success。
    拆分前 venture 一条同时背着两者,字面意思是"创业 2026-Q4 到期" —— 那是数据模型失真。
    """
    # ★ 声明顺序 == 落盘顺序,与今天 _apply_area 的 ordered 一致
    title:    str        = maxlen(30)
    why:      str        = nonempty()
    budget:   int        = founder_only(0)          # Goodhart:被测者不能改分母
    standard: str        = "TODO(创始人):这个域什么算健康"
    status:   str        = founder_only("paused")   # 新建即空壳
    objects:  list[str]  = nonempty(["Note"])

    @derived
    def goals(self) -> list["Goal"]:
        """挂在本域下的目标 —— 反向引用,不存储、不会漂。"""
        return [g for g in Goal.all() if g.area is self]

    @invariant(scope="all")
    def active_budgets_sum_to_100(areas):
        active = [a for a in areas if a.status == "active"]
        assert sum(a.budget for a in active) == 100, "active 领域配额之和必须是 100"


class Goal(Citizen, store=YamlList("goal/core/goals.yaml", "goals"), key="slug"):
    """有终点的目标 —— 持 horizon(到期强制复盘)与 success(成果判据)。"""
    area:    Area                                    # ★ 活引用 → schema enum
    title:   str        = maxlen(30)
    why:     str        = nonempty()
    horizon: str        = "2099-Q4"
    success: list[str]  = ["TODO(创始人):这个目标怎样算成功"]
    status:  str        = founder_only("active")     # 完成/放弃是创始人的判断

    @invariant
    def area_must_be_active(self):
        assert self.area.status == "active", \
            "没有归属 active 领域的目标算不进任何份额,等于隐形"
```

### 7.2 `goal/manager.py`

```python
"""Goal 域的操作接口 —— 同时是 goal-manager profile 的定义。"""
from domain import Manager, read, write, compile, HumanConfirmation
from goal.model import Area, Goal, Focus

class GoalManager(Manager, owns=[Area, Goal, Focus],
                  profile="goal-manager", domain="goal"):
    """OC 的注意力声明域:领域(永不结束·持配额)与目标(有终点·持判据)。

    【交付物】声明变更草案,或 upsert 后的校验报告
    【不做】改 budget/status / 把 Codex thread goal 当 OC Goal / 改 Project 执行态
    """
    #  ↑ 首行 = L0 常驻那一行;整段 = roster 里 goal-manager 的 description

    # ── @read ────────────────────────────────────────────────
    @read(address="goal://focus", visibility="founder")
    def focus(self) -> Focus:
        """当前主线与不做清单。"""

    @read(address="area://index")
    def areas(self) -> list[Area]:
        """领域名册:配额与维持标准。"""

    @read(address="goal://index")
    def goals(self) -> list[Goal]:
        """目标名册:期限与成功判据。"""

    # ── @write ───────────────────────────────────────────────
    @write(approval=HumanConfirmation, revalidate=["goal", "project"])
    def goal_upsert(self, slug: str, why: str, area: Area,
                    title: str | None = None, horizon: str | None = None,
                    success: list[str] | None = None) -> Goal:
        """建/改一个目标声明。新建必须挂 active 领域。
        status 不可由本工具设(完成/放弃是创始人的判断);budget 已搬至领域。"""

    @write(approval=HumanConfirmation, revalidate=["goal", "project"])
    def area_upsert(self, slug: str, why: str, title: str | None = None,
                    standard: str | None = None,
                    objects: list[str] | None = None) -> Area:
        """建/改一个领域声明。
        budget 与 status 不可由本工具设 —— 指标不能被被测者修改(Goodhart)。
        新建一律 budget=0 / status=paused,激活须创始人手改。"""

    # ── @compile ─────────────────────────────────────────────
    @compile(gate=lambda s: s.goals)
    def review(self) -> dict:
        """审查 Project→Area→Goal 链所需素材:断链 / 过期 / 无承载 / 预算错位。"""
```

### 7.3 注意 `goal_upsert` 的签名里没有 `status`,`area_upsert` 里没有 `budget`/`status`

这**不是靠记得不写**,是 `founder_only` 的结构后果 —— 反射器不为这些字段生成参数。
今天守同一件事要六处,现在是字段上的一个属性。

---

## 7.5 跑得起来的最小例子(40 行声明)

    python3 domain/ops/selftest_example_note.py

**例子是选测,不是文档里的代码块** —— 文档里的示例会烂(基座改了签名,示例不会红);
写成选测,它同时是例子和**它自己没过期的证据**。所以本节只说它证明了什么,
代码不在这里复制一份。

一个 `Note` 公民(6 个字段)+ 四个操作(`@read` / `@write(mode="create")` /
`@write`+CAS / `@append`),**下面这些一行都没手写**:

| 自动得到的 | 从哪一格声明来 |
|---|---|
| agent 看到的工具面 JSON Schema | `field(minlen=1)` → `minLength`;类型标注 → `type` |
| 参数 `expected_revision` | `precondition=cas("revision", "expected_revision")` |
| 主键的 pattern | `key="slug"` |
| **服务端字段不出现在工具面上** | `field(server_managed=True)` |
| 乐观并发(拿旧 revision 改 → `ConflictError`) | 同上那个 `cas(...)` |
| 幂等追加(同一条再追加 `appended=0`、revision 不动) | `@append(identity=("author","text"))` |

外加**三道封装**,演示里逐条撞过:

1. `Note.create(...)` 直调 → 拒(必须经声明了 `mode="create"` 的操作)
2. `manager.note_update(...)` 直调 → 拒(写必须在 `invoke()` 建立的操作上下文里)
3. 三类**声明错误在类创建期就炸**,不是运行期:
   - 把 server_managed 字段写进 `fields=` → 「暴露 write-locked 字段」
   - 签名与 `OperationSpec` 对不上 → 当场列出差集
   - `cas()` 指向不存在的字段 → 「CAS 字段不存在」

> 第 3 条是这套东西最值钱的性质:**声明写错的代价是 import 失败,不是线上错误。**
> 而这正是迁移前做不到的 —— 那时候「manifest 说了什么」与「代码做了什么」
> 是两份互不相干的文本,只能靠人 review 看出来(本轮实测:漏看了 10 次)。

---

## 8. 一次 `@write` 的完整链路

```
手:goal_upsert(slug=…, why=…, area="venture", approval_ref=…)
 └→ reflect.py
    ├ ① persona 可见性                        —— 不可见就没注册,不在这里判
    ├ ② schema 校验(area 必须 ∈ enum 闭集)
    ├ ③ 强制成对象:area = Area.get("venture")
    ├ ④ mutation_contract.require("goal_upsert")   契约 preflight,查不到就抛
    ├ ⑤ approval 上下文
    └→ GoalManager.goal_upsert(...)
       └→ Citizen 基类的写机械(不在方法体里重复):
          ├ ⑥ YamlList.lock(goals.yaml)              atomic_file.file_lock
          ├ ⑦ 读旧值 → 合并 → founder_only 字段原样保留
          ├ ⑧ instance.check()                       跑 @invariant
          ├ ⑨ 文本手术落盘                            _upsert_yaml_entry(保注释)+ 原子写
          ├ ⑩ revalidate: goal · project              红则整文件回滚
          └ ⑪ 刷派生视图 projects.v1.json
       └→ mutation_contract 审计一行(不记参数)
```

**⑥⑦⑨⑩⑪ 全在基类里,方法体只写这个域特有的规则** —— 今天这五步在
`_apply_goal` 与 `_apply_area` 里**各抄了一遍**(两段 96 + 82 行,结构完全同型)。

---

## 9. 账:goal 这一个域,什么消失了

| 今天承载它的 | 行数 | 之后 |
|---|---|---|
| `goal/api.py` | 42 | 消失(类就是门) |
| `goal/core/{areas,goals}.schema.json` | — | 消失(→ 类型注解) |
| `goal/domain.yaml` | 91 | 降为派生物(`.gen/` diff 闸) |
| `brain-mcp/usecases/declare.py` 的两个函数 | ~18 | 消失(纯转发) |
| `brain-mcp/app/declare_api.py` 的 goal/area 部分 | ~90 | 反射 |
| `brain-mcp/usecases/appliers.py::_apply_goal/_apply_area` | 178 | 方法体 + 基类 |
| `brain-mcp/domains/goal/goal_resources.py` | ~170 | 反射 |
| `brain-mcp/app/goal_resources_api.py` | ~50 | 反射 |
| `domain/core/domain-manifest.schema.json` | 295 | `Citizen`/`Manager` 基类 |
| `domain/ops/validate_domains.py` | 687 | 收窄成结构闸(~150) |

**新增**:`domain/` 核心文件 + `goal/{model,manager}.py` +
`brain-mcp/kernel/boundary/citizen_reflect.py` ——
其中 `domain/` 与 `reflect.py` **写一次服务七个公民**。

---

## 10. 关键不变量 / 边界

1. **一件事只写一处。** 仓内不得存在描述同一约束的第二份声明。
2. **`core/` 只放人手写的声明数据** —— 无 schema、无代码、无派生物;
   没有 `core/` 的模块不是一级公民。
3. **声明层依赖面 = stdlib + PyYAML。** 基类不许 import pydantic、不许 import brain-mcp。
4. **依赖方向恒为 brain-mcp → domain → citizen**,永不反向。
5. **`Citizen` / `Manager` 的方法体不许是 `...`。**
6. **`@write` 的参数里不许出现 `founder_only` 字段** —— 出现即结构错误(控制器被当成了数据)。
7. **字段声明顺序 == 落盘顺序**,`to_dict()` 与 `YamlList` 都按声明序。
8. **工具名 = 方法名**,无映射表。
9. **写机械件复用不重写**:文本手术 · 锁 · 原子写 · 审计 · 构造式白名单。
10. **常驻成本 = O(域数)**,不随方法数增长。
11. **manifest 是派生物**,`.gen/` 的 diff 闸原样保留。

---

## 11. 明确不做

- **不做 pass-by-reference / CodeAct / 子进程 / CLI 执行面**。通道恒为 MCP。
- **不在服务端跑第二个 LLM**。判断永远交给手。
- **不动 `core/*.yaml` 的一个字节**,不改工具名,不改 `/ocgoal`。
- **不引 pydantic 进声明层。** JSON Schema 生成器手写,这是自觉付的税。
- **不一次迁多个公民。** `capability/` 的教训:半套骨架说明它不是一个模块。

---

## 12. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 今天那套四段骨架(其余六个公民仍在用) | [`declaration-modules.md`](declaration-modules.md) |
| 今天的 manifest 协议(本章要取代的) | [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| 四层披露的判据与降级 | [`disclosure-plane.md`](disclosure-plane.md) |
| 反射器落在 brain-mcp 哪一层 | [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| 六根功能轴 | [`system-model.md`](system-model.md) |
| 执行步骤 | [`../briefs/goal-citizen-object-pilot-spec-and-plan.md`](../briefs/goal-citizen-object-pilot-spec-and-plan.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。
goal 打样跑通并铺到第二个公民时,把 `status` 从 `draft` 改 `current`,
并与 [`declaration-modules.md`](declaration-modules.md) 合并或明确分工。*
</content>
