---
doc: research
title: "Citizen 这条线的实现审计 —— 声明 / 反射 / 编译 / MCP 面"
adrs: ["0103", "0108"]
last_reconciled: "2026-08-19"
---

> ⚠️ **历史调研档(去锚定,无权威)。** 系统现状以 [`../design/`](../design/) 为准
> (本主题:[`../design/2-citizens/citizens.md`](../design/2-citizens/citizens.md) +
> [`../design/2-citizens/domain-surface.md`](../design/2-citizens/domain-surface.md));
> 当年为什么这么定看 [`../adr/0103-citizen-as-object-model-and-manifest-reflection.md`](../adr/0103-citizen-as-object-model-and-manifest-reflection.md)。
>
> **审计日期 2026-08-19,基线 `2bfcbd66`。** 这是一次**一次性实现审计**:把 Citizen 这条线
> (基类 → 字段系统 → 建类期契约 → 两个反射器 → 写入漏斗 → MCP 面)从源码走一遍,
> 每条结论都在本机跑过复现,不是从注释或设计文档推的。**代码会变,本文不会自动跟。**
> 凡本文提出的改动被采纳,应先落 [`../briefs/`](../briefs/) 再进 `../design/`。
>
> 口径:本文只覆盖 Citizen 这条线。Distribution / target adapter / MCP host /
> 那 89 个没有公民支撑的手写工具,不在范围内。

# Citizen 这条线的实现审计

## 0. 一句话

**这条线的架构成就是「一份 frozen `OperationSpec` 同时喂四个消费者,任意两者不一致会在 import 时炸」;
它的问题几乎全部不在机制本身,而在机制与它自己的文档之间的漂移。**

12 条发现里,5 条后果越出声明层(其中 2 条与安全/审计相关),7 条是代码与自述不符 ——
包括 `docs/design/2-citizens/citizens.md` 少算了两个公民。

---

## 1. 地图与体量

```
── 内核 · 只依赖 stdlib + PyYAML · 有静态闸禁止一切向上 import ──────────────
  citizen.py    867   基类、5 种写、merge 规则、写入漏斗守卫
  store.py      731   YamlList · YamlDir · YamlDoc · InjectedStore · InjectedDocumentStore · BodyFile
  context.py    495   ContextProtocol / ContextPack —— 按接收者的投影
  manager.py    471   7 个装饰器 + 分 kind 的签名契约
  field.py      371   Field(26 slots) + 9 个构造器 + violations() + coerce()
  operation.py  268   OperationSpec(frozen, 22 字段) · Precondition/cas · ContextVar
  schema.py     255   注解 & Field → JSON Schema(7 条规则,「不许加第八条」)
  document.py   161   单例变体
  refs.py        90 · provider.py 38
                另有 compiler/ 476 · ops/ 1027(4 套一致性套件)

── 声明 · 8 对 ────────────────────────────────────────────────────────────
  workitem 1063 · project-intent 679 · activity 500 · project 461
  goal 408 · infra 359 · team 343 · architecture 217

── 两个反射器 ──────────────────────────────────────────────────────────────
  A  domain/compiler/                    476   构建期 → .gen/domain-surfaces.v2.json
  B  kernel/boundary/citizen_reflect.py  700   启动期 → 活的 FastMCP + client manifest
```

| 量 | 值 | 备注 |
|---|---|---|
| Citizen 子类 | **17** | 另有 1 个 Document(`Focus`) |
| 声明字段 | **172** | 不含主键 |
| write-locked 字段 | **40** | 32 server_managed · 4 founder_only · 4 transition_only |
| 不变量 | **26** | instance + all 两种 scope |
| 嵌套 shape 字段 | **16** | 其中 6 个在 WorkItem 上 |
| 活引用(`ref_to`) | **1** | 只有 `Goal.area` |
| 编译出的操作 | **53** | 41 个上 wire |
| Store 后端 | 6 种 | 其中 2 种无生产使用者 |

机制与声明大约 **1 : 0.75**。内核偏重的原因见 §4:大部分代码存在的意义是把契约漂移变成**建类期错误**。

---

## 2. 一份声明的完整解剖

`Goal` 是最小的、能跑满全部机制的公民:活引用、嵌套配置字段、两种 write-locked、CAS、
approval、两个校验器、五个读地址、一个 context protocol。

### ① 源码 `goal/model.py:61`

```python
class Goal(Citizen, store=InjectedStore("goal", key="slug"),
           key="slug", key_field=field(pattern=_SLUG_PATTERN)):
    area:    Area       = field(ref_where={"status": "active"})   # 活引用
    title:   str        = truncate(30, minlen=1)                  # 超长被【截断】
    why:     str        = nonempty(minlen=10, maxlen=500)         # 超长被【拒绝】
    horizon: str        = field("2099-Q4", pattern=r"^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$")
    success: list[str]  = nonempty([...], item=item(minlen=5, maxlen=200))
    status:  str        = founder_only("active", choices=("active","done","dropped"))
    context: dict       = context_config_field(factory=...)       # 6 键嵌套 shape
    owner_ref/revision/created_at/updated_at = server_managed(...)

    @invariant
    def context_is_valid(self): ...        # 跨字段判断,不是形状
```

### ② 建类期 `citizen.py:277`

```
__fields__      11 个 Field,【按声明序】(= 持久化序)
                Goal.area 因注解是 Citizen 子类而拿到 ref_to = Area
__key_field__   合成:nonempty + 声明的 pattern
__invariants__  [("context_is_valid", fn, "instance")]
_REGISTRY["Goal"] = Goal        # 模块级全局,靠 import 副作用填充
# Field 对象被 delattr 掉,免得冒充默认值
```

### ③ 操作声明 `goal/manager.py:176`

```python
@write(target=Goal, fields=("why","area","title","horizon","success"),
       precondition=cas(), approval=HumanConfirmation,
       revalidate=(GOAL_VALIDATOR, PROJECT_VALIDATOR),
       writes=("storage://oc.object-db#goal",))
def goal_upsert(self, slug, why, area=None, title=None, horizon=None,
                success=None, expected_revision=None): ...
```

`Manager.__init_subclass__` 在 import 那一刻校验:参数集合必须**恰好**等于
`{slug} ∪ fields ∪ {expected_revision}`;`patch_fields` 里不许有 write-locked
(`status`/`owner_ref`/`revision` 因此进不来);CAS 字段必须存在于 `Goal`。

### ④ 反射器 A → `.gen/domain-surfaces.v2.json`

```
ObjectSurface
  ref            domain://goal/object/goal
  schema         完整持久化文档,【含】write-locked 字段;12 个 required
  schema_digest  sha256:482c2e9f693ce…

OperationSurface
  ref                 domain://goal/operation/upsert     # 域前缀被剥掉再 kebab
  kind/publication    mutation / public
  contract_kind       cas-update                          # 由 write + precondition 推出
  approval            explicit-human-confirmation
  writes              [storage://oc.object-db#goal]
  validators          [python3 goal/goal-ops/validate_goal_objects.py,
                       python3 project/project-ops/validate_project_objects.py]
  implemented_by      goal/manager.py
  schema_status       typed
  input_schema_digest sha256:478870d9359f7f92…

ResourceSurface × 7
  area://index · area://{area} · goal://index · goal://{goal} · goal://focus(founder)
  goal://{goal}/context · goal://{goal}/session
```

### ⑤ 工具集派生 `persona.py:333`

```python
DECLARE = disclosure_catalog.mutation_tools(domains={"project","team","goal"},
                                            command_exposure="l3")
```

面是**从编译产物反读出来的**,不是手写清单。`declare_api._declared_tools()` 调同一个函数,
所以 persona 与注册器不可能各说各话 —— 不一致会让 Brain 在 `server.py:285` 启动时拒绝起来。

### ⑥ 反射器 B → wire

工具名 = 方法名,逐字节相同,无映射表。schema 里 `area` 只带 pattern、**没有 enum**(见 F1)。
因为声明了 approval,自动追加 `approval_ref`/`approval_choice`/`approval_source` 三元组。
每条约束都走了一遍 `注解 → JSON Schema → Python 注解` 的往返:enum 变 `typing.Literal`,
范围变 `Annotated[..., pydantic.Field(...)]` —— 因为 FastMCP 是靠 inspect 包装函数的**真实签名**
来建 schema 的,`**kwargs` 会产出空 schema。

### ⑦ 一次调用

```
tools/call goal_upsert
  → tool_audit 包装(默认关)
  → 摘掉 approval 三元组 · 本操作无 injected · 无 guard
  → _io()  工作线程,"database is locked" 重试 3 次
  → coerce_args:拒未知参数 · "venture" → Area.get("venture")
  → MUTATION.execute("goal_upsert", …)
       require():声明存在? implemented? writes/approval/implemented_by/validators 齐?
  → Manager.invoke → operation_context(spec)      ← 基类要检查的那个 ContextVar
  → Goal.upsert:
       lock · snapshot · CAS revision==expected
       merge:给了→coerce · locked→保留旧值 · 没给→旧值,再没有→默认
       probe.check()   字段契约 + BrokenRef + @invariant
       store.write_entry(..., expected=)          ← CAS 第二次,这次在一条 SQL 里
       跑 2 个校验器子进程;任一失败 ⇒ 恢复该行并重抛
  → 审计行写入 ledger.audit/mutations.jsonl
```

### ⑧ 落点

```sql
CREATE TABLE goal (
  slug TEXT PRIMARY KEY, owner_ref TEXT, area TEXT, status TEXT, revision INTEGER,
  created_at TEXT, updated_at TEXT,
  context_json TEXT CHECK(json_valid(context_json)),
  doc TEXT NOT NULL,                        -- 其余全部,按 key 排序的 JSON
  FOREIGN KEY(area) REFERENCES area(slug));
```

哪些列被索引,由 `object_repository._TABLES` 逐表声明。公民的字段序仍管着 `doc` blob,
而查询面是一份手挑的子集 —— 干净的切分,但也多了一处「新字段若要能被过滤就得再登记一次」。

---

## 3. 字段系统能表达什么

`Field` 的统治规则写在它自己的 docstring 上:**字段方法只判形状,跨字段/跨表的判断归 `@invariant`**。
这正是 `schema.py` 能在不执行业务逻辑的前提下生成 schema 的前提,
也是「schema ≡ 运行期检查」这件事能被**证明**而不只是**打算**的原因。

| 声明 | `Field.violations()` 判 | `schema.of_field()` 产出 |
|---|---|---|
| `str/int/float/bool/list/dict` | isinstance;int/float 排除 bool | `type` |
| `X \| None` | None 合法 | 不进 `required` |
| 注解是 Citizen 子类 | 必须是其实例,再判 `ref_where` 等值 | `type:string` + 其 key field 的 `pattern` + `keys(**ref_where)` 的 `enum` |
| `minlen/maxlen` | 字符串长度 | `minLength/maxLength` |
| `nonempty` | 非 `""`、非 `[]` | `minLength:1` 或 `minItems:1` |
| `pattern` / `choices` | `re.match` / 成员 | `pattern` / `enum` |
| `minimum/maximum` | int 比较(bool 跳过) | `minimum/maximum` |
| `maxitems/uniqueitems` | 长度、重复扫描 | `maxItems/uniqueItems` |
| `item=item(...)` | 逐元素递归 | `items` |
| `shape={...}, required=(...)` | 未声明键 · 缺必填 · 逐键递归 | `type:object` + `additionalProperties:false` + `properties` + `required` |
| `truncate_at` | ——(改由 `coerce()` 截断) | `maxLength` |
| `write_locked` | —— | **该属性根本不存在** |
| `doc` | —— | `description` |

只有最后三行不是忠实双向投影,而它们恰好是形状与行为分岔的地方:
`truncate_at` 是唯一说「静默改写」的声明,`write_locked` 是唯一说「这根本不在接口里」的声明。

**`Field.write_locked`(`field.py:210`)是承重最大的那一条判据。** 它把三种锁塌缩成一个问题
——「参数存不存在」——同时在写路径上保持三者不同(保留旧值 / 保留但允许迁移写 / 由系统填)。
三层落实:`of_fields()` 排除、`@write` 不许列、`_validate_operations` 在建类期直接拒。

### 嵌套,以及它的坑

`shape=` 管对象的键,`item=` 管数组元素,两者可组合。这补上了从前只能把嵌套契约塞进
(反射看不见的)`@invariant` 或第二份手写 schema 的缺口 —— WorkItem 的 `execution_policy` 声明了四层嵌套,全部被反射。

坑:`shape` 里的子字段不是类属性,没有 `__annotations__` 条目,**必须显式传 `annotation=`**。
漏了会静默退化成 `str`,一个 `list` 子键会在工具面上渲染成 `type: string`。没有任何检查拦这个。

### 活引用规则,以及它为什么只有一个使用者

```python
# 域内(Goal → Area,同域):活引用
area: Area = field(ref_where={"status": "active"})

# 跨域(Project → Area,异域):字符串 + @invariant
@invariant
def area_must_be_active(self):
    from goal.model import Area              # 延迟 import,在方法内部
    assert self.area in Area.keys(status="active")
```

规则写在 `project/model.py:148`:活引用会让 `project` 在模块加载时 import `goal`,
而「公民之间的 import 期耦合代价大于收益」。由于 `Goal`/`Area` 是**唯一**一对同域父子,
`schema.py` 称之为「价值所在」的这条规则,全系统只有一个使用者。

### context 是一个字段

按接收者投影的配置不是旁挂的表,而是带完整六键嵌套 shape 的公民字段(`domain/context.py:425`),
在三个公民上:

| 公民 | `context` | 怎么改 |
|---|---|---|
| Goal | 调用方可改 | `goal_context_update` —— 专门的 CAS 写 |
| Project | 调用方可改 | `project_context_update` |
| WorkItem | `server_managed=True` | manager 计算,无工具可设 |

结论值得直说:**渐进式披露的策略被版本化、校验、CAS 保护,并像任何业务字段一样被反射出去。**
它还被 `Goal.context_is_valid` 用 `ContextConfig.from_mapping` 重新解析一遍 ——
形状过了但违反宿主策略的配置会在写时被拒。

---

## 4. 建类期是主闸

这条线的定义性属性:**大多数契约违规是 import 期错误**。import `goal.manager` 本身**就是**那次检查,
这也是离线编译器敢直接 import 全部 8 个 Manager 的原因。

| kind | 要求的签名 | 建类期会拒 |
|---|---|---|
| `write` | `key_param ∪ patch_fields ∪ injected ∪ {cas 参数}` —— **集合恰好相等** | 未知字段 · **暴露 write-locked** · `injected ∩ fields` · 有 `idempotent_on` 无 `idempotency` · `key_source=derived` 却非 `mode=create` · CAS 字段不在公民上 |
| `transition` | `key ∪ sets ⊆ 参数`(允许额外证据参数) | state 字段不存在 · **state 字段不是 `transition_only`** · 目标/来源状态不在 `choices` · `sets` 里有非 `transition_only` · 出现 `patch_fields` |
| `append` | `key` + 恰好一个额外参数,或用 `entries=` 点名 | `into` 字段不存在 · 多个额外参数却没点名 |
| `amend` | `key ∪ {select_param} ⊆ 参数` | `into` 不存在 · `amend_keys` 越出元素 `shape` · **`amend_keys` 为空**(「那等于开放整条改写,正是 append-only 要防的」) |
| `document` | 只有 `patch_fields`,**无 key** | 未知字段 · 暴露 write-locked · **任何 precondition** |
| 通用 | —— | target 不在 `owns` · validator 非 `ValidatorSpec` · 读面声明 `exposure` · 未知 `exposure` 值 |

设计论点写在 `manager.py:293`:
> manifest、MCP schema 与写路径都来自同一个 `OperationSpec`,一旦签名与它不符,三者就开始讲不同的故事。

内核自己的一致性套件 `domain/ops/selftest_write_kinds.py` 在临时目录里造玩具公民,
钉住 **48 条断言**,覆盖五种写、上表每一条拒绝、两种文件后端、`BodyFile`、
`InjectedStore` 的 CAS 透传,以及绕过 `invoke` 的守卫。本机跑:**48 过 0 败**。

---

## 5. 全部 53 个操作

从类实时反射得到。`cas` = 乐观锁 · `inj` = 宿主注入参数 · `val` = 写后校验子进程数。

| Manager | 操作 | kind | target / 地址 | 契约 | exposure | 上 wire |
|---|---|---|---|---|---|---|
| **Goal**<br>Area·Goal·Focus | areas / goals / focus | read ×3 | `area://index` `goal://index` `goal://focus` | focus 是 **founder** | scoped | res |
| | area / goal | read ×2 | `area://{area}` `goal://{goal}` | 带 `listing=` | scoped | res |
| | goal_context / goal_session | read ×2 | `goal://{goal}/context` `/session` | ContextPack / SessionEnvelope | scoped | res |
| | goal_upsert | write | Goal · 5 字段 | cas · approval · val=2 | tool | ✅ |
| | area_upsert | write | Area · 4 字段 | cas · approval · val=2 | tool | ✅ |
| | focus_update | **document** | Focus · 3 字段 | approval · val=2 | tool | ✅ |
| | goal_context_update | write | Goal · context | cas · approval · val=2 | tool | ✅ |
| | review | compile | —— | **status=planned** | —— | ❌ |
| **Project**<br>Project | index / project | read ×2 | `project://index` `project://{project}` | `listing(visibility)` | scoped | res |
| | project_context / _session | read ×2 | `project://{p}/context` `/session` | ContextPack / SessionEnvelope | scoped | res |
| | project_document | read | `repo://{project}/{path}` | `{path}` 可跨斜杠 | scoped | res |
| | project_upsert | write | Project · 7 字段 | cas · approval · val=1 | tool | ✅ |
| | project_archive / _pause / _resume | transition ×3 | status → archived/paused/active | cas · approval | **hidden** | ❌ F5 |
| | project_components_update | write | Project · components | cas · approval | tool | ✅ |
| | project_context_update | write | Project · context | cas · approval | tool | ✅ |
| | review | compile | —— | **status=planned** | —— | ❌ |
| **WorkItem**<br>WorkItem | workitem | read | `workitem://{p}/{w}` | **status=planned** | scoped | ❌ |
| | workitem_context | read | `…/{w}/context` | ContextPack | scoped | res |
| | board_mine | read | `board://{project}/mine` | 经端口到 Backlog | scoped | res |
| | work_unit_resource | read | `work://{project}/{path}` | text/plain · audience 含 user | scoped | res |
| | artifact_resource | read | `artifact://{w}/{a}` | —— | scoped | res |
| | workitem_create | write | 10 字段 | **mode=create** · key=derived · inj=`created_by_ref` · 11 字段幂等 · approval | tool | ✅ |
| | workitem_update | write | 9 字段 | cas · approval | tool | ✅ |
| | ledger_append | **append** | into `ledger` | cas · identity 去重 · scope-approval | internal | ❌ |
| | ledger_ack | **amend** | into `ledger` | cas · 受限键 · scope-approval | internal | ❌ |
| | record_planner | write | **0 字段** | 只有 inj=`planner_ref` | internal | ❌ |
| | bind_runtime | write | **0 字段** | cas · inj=`binding_state,root_card_ref,last_error` | internal | ❌ |
| | workitem_accept | transition | status → accepted | cas · `sets=artifact_index_ref` · approval | tool | ✅ |
| | workitem_cancel | transition | status → canceled | cas · approval | **hidden** | ✅ F5 |
| **ProjectIntent** | project_intent_graph / _node | read ×2 | `project-intent://{p}` `/{node}` | —— | **founder** | res |
| | _get / _query / _validate / _ask_context | read ×4 | ——(查询工具) | `_query` 带图遍历深度 | tool | ✅ |
| | _dream | compile | —— | —— | tool | ✅ |
| | _create | write | 7 字段 | mode=create · key=derived · inj=`created_by_ref` | tool | ✅ |
| | _patch | write | 5 字段 | cas · approval | tool | ✅ |
| | _set_links | write | 5 个连边字段 | cas · approval | internal | ❌ |
| | _accept / _reject / _archive / _supersede | transition ×4 | state → … | cas · approval;`_supersede` 带 `replacement_ref` 证据 | tool | ✅ |
| **Team**<br>Role·Resource | roster / surface / surface_scoped / role / resources | read ×5 | `team://roster` `team://surface/{p}[/{scope}]` `team://roster/{role}` `team://resources/{p}/{hand}` | 全部经端口回调 brain-mcp | scoped | res |
| | role_upsert / resource_upsert | write ×2 | Role / Resource · 各 5 字段 | approval · val=1 · **无 CAS** | internal | ❌ |
| **Activity** | activity_beat | write | AgentNode · 12 字段 | **无 CAS** · authenticated-principal | tool | ✅ |
| | activity_scan | write | MachineActivity · 2 | 无 CAS | tool | ✅ |
| | activity_dismiss | **append** | into `dismissals` | 无 CAS | tool | ✅ |
| | activity_query | compile | —— | —— | tool | ✅ |
| **Architecture** | architecture_map / _locate / _impact | read ×3 | ——(查询工具) | 全域**零写口** | tool | ✅ |
| **Infra** | infra_query | compile | —— | **唯一的操作** —— 5 个公民、1 个动词、0 个写 | tool | ✅ |

清单本身暴露的模式:

- **CAS 不是普遍的。** Goal/Project/WorkItem/ProjectIntent 每个写都用;Team 一个都没有
  (文件后端,靠整文件锁 + 回滚);Activity **刻意**不要,它的 store 是遥测并且明说了。
- **`fields=()` + `injected=(...)` 是一个成型的惯用法**,`record_planner` 与 `bind_runtime` 都用:
  没有任何业务字段可改,值由宿主给、经 `server=` 落。注意这是 `injected` 的**第二种**含义 ——
  第一种是调用者身份(`created_by_ref`),而这里注入的名字甚至不是顶层字段,是嵌套 `runtime` shape 里的键。
- **三个 approval policy 各是一个只有 `name` 的类**,住在声明层,引用运行期闭集里的一个字符串:
  `HumanConfirmation`(`manager.py:36`)、`WriterHasWorkItemScope`(`workitem/manager.py:62`)、
  Activity 的 `authenticated-principal`(`activity/manager.py:48`)。三个都不构成闸 —— 见 F3。
- **读面三分**:带地址的读变 resource(23 个);不带地址的读变查询工具(7 个);
  `@compile` 也变工具,但语义是「给出判断的材料,不给结论」(`manager.py:256`),可带状态 `gate`。

---

## 6. 存储层

内核 6 种后端,brain-mcp 注入 4 种**实现**。接口是五个动词
—— `read · lock · snapshot · restore · write_entry` —— 而 `_writable()`(`citizen.py:230`)
检查的是有没有这些方法而不是是不是某个类,「因为类型白名单拒的是『不是我认识的那两个』,
这和『没有写口』是两件事」。

| 后端 | 形态 | 使用者 | 要点 |
|---|---|---|---|
| `YamlList` | 一个文件里一个顶层列表 | **10 个公民**(team ×2, infra ×5, architecture ×3) | 写是**文本手术**,不是 YAML 往返:`safe_load`+`safe_dump` 会吃掉承载设计推理的成百行注释。代价:被改的那一条的行内注释会丢。要求列表项零缩进,否则 upsert 静默变成新增 |
| `InjectedStore` | 只有契约,实现在组装根注入 | **7 个公民** | 判据:「truth 在仓里吗?在 → store 自带实现;不在 → 只声明契约、注入实现」。让 `domain/` 不必知道 sqlite 存在 |
| `InjectedDocumentStore` | 一行固定行,无 key | **Focus** | 额外提供 `patch(changes, order=)`,见 §8 |
| `BodyFile` | 侧车 `<dir>/<key>.md` 带 frontmatter | Role(roles/)、Resource(skills/) | 「不是 store,是 store 的伴生物」。判据:没有声明行它还能存在吗?不能 → 侧车,不给它自己的 Citizen。孤儿由 `orphans()` 报告而不在这里裁决 |
| `YamlDir` | 一实例一文件 | **无** | 139 行,只被内核一致性套件用到 |
| `YamlDoc` | 一文件一单例 | **无** | 77 行,同上 |

### 四个实现,三种 CAS 契约

| 实现 | 表 | CAS | 租户隔离 | 锁 |
|---|---|---|---|---|
| `ObjectRows`<br>`kernel/object_repository.py:44` | area · goal · focus · project · workitem | **严格** —— 新行必须 revision=1 且不带期望;更新必须给出当前 revision **且**恰好 +1 | **SQL 里没有** —— 在 brain-mcp 边界上做 | `lock()` 是 **no-op**,SQL 事务就是互斥 |
| `ProjectIntentRows` | project_intent_node · _link | 同上,刻意逐条抄 | SQL 里没有 | 同上 |
| `ActivityRows`<br>`kernel/activity_rows.py` | agent_node · machine_activity | **没有 —— last-writer-wins。** `expected` 被接收并明确忽略:「本域没有任何操作声明 CAS 前置,兑现它等于宣称一个这张表给不了的保证」 | **每次读写都在 SQL 里过滤 `owner_ref`**,按调用从 `principal_ctx` 解析,缺省 `founder` | 无;单条 `ON CONFLICT DO UPDATE` 就是互斥 |
| `WorkItemRows` | 桥到独立的 `workitem_store` | 委派 | 委派 | 委派 |

这张表让两件事显形:

**租户隔离住在两个不同的层,取决于是哪个公民。** 对 activity 是 store 里的 `WHERE owner_ref=?`;
对 goal/project/workitem 是 store 全量返回、隔离发生在上面的 `scope.py`/`viewer.py` 与逐工具 guard。
两种都站得住,但没有任何地方命名过这个切分。

**而且两层对「身份解析不出来时怎么办」给的答案相反。** `viewer.py` 的规则说得很硬 ——
「无法识别的身份意味着 anonymous,**永远不是 founder**」;`ActivityRows.owner_ref()`
回退到 `principal://founder`。实际请求路径上 `principal_ctx` 总是被设置,所以这是潜在不一致
而不是敞开的口子 —— 但它正是另一层指名禁止的那个回退。

### 行的形状

```
每张中心表 = 索引列 + doc TEXT(排序 JSON)[+ context_json]
  goal:     slug · owner_ref · area · status · revision · created_at · updated_at · context_json · doc
  workitem: ref · id UNIQUE · project · owner_ref · status · board_ref · root_card_ref
            · binding_state · revision · created_at · updated_at · context_json · doc
  FK goal.area → area.slug · FK workitem.project → project.slug
  project_member 是真正的联结表,带 ON DELETE CASCADE
  context_json 带 CHECK(json_valid(...)) —— 唯一的列级内容检查
SCHEMA_VERSION 3 · PRAGMA user_version · 版本高于代码则拒绝打开
```

---

## 7. 两个反射器

两者都读 `domain/schema.py`,互不调用。

| | A · 构建期 `domain/compiler/reflect.py` | B · 注册期 `citizen_reflect.py` |
|---|---|---|
| 运行环境 | 离线 CLI · 0.18 s · 无服务、无 DB、无 MCP SDK | Brain 进程启动时 |
| 对象 | **有** —— 完整持久化文档 schema,**含** write-locked 字段,外加容器包装 | **没有** —— 对象 schema 从不上 wire |
| approval 三元组 | 不加 | 声明了 approval 就加 |
| `status ≠ implemented` | 保留并记录 status | 整个跳过 |
| `exposure=internal` | `publication: internal` | 整个跳过 |
| `exposure=hidden` | `publication: hidden` | **照样注册** —— 「两个正交的问题」 |
| digest | 三个 digest 字段 | 由 manifest 导出器事后对 FastMCP schema 算 |
| 类型 | 纯 JSON Schema | JSON Schema → 真注解:`Literal[...]`、`Annotated[..., pydantic.Field(...)]` |
| result schema | 恒 `{}` | 130 个 wire 工具全部 `{}` |

### 反射器 B 的三处不显然机制

**地址模板是正则,不是路径切分**(`citizen_reflect.py:90`)。每个 `{占位符}` → `([^/]+)`,
**例外**:末位且字面名为 `path` 的占位符 → `(.+)`,所以 `work://{project}/{path}` 与
`repo://{project}/{path}` 能跨斜杠,而每个身份占位符仍恰好一段。用正则而非按 `/` 切,
是因为占位符不总落在段边界上。`_template_params()` 曾经只返回**第一个**占位符 ——
两个单占位符试点域从没触发,而 team 的双占位符地址随后让 134 个读点里的 36 个失败。

**签名必须是真的,否则 schema 是空的**(`:544`)。`_mcp_signature()` 去掉 self、
按 input schema 重建每个参数、追加 approval 三元组与 ctx,再赋 `__signature__`/`__annotations__`。
原注释:「框架靠 inspect 包装函数的真实签名来建 schema,所以包装函数必须带真签名 ——
`**kwargs` 会产出空 schema,这种静默失败要等真客户端连上来才会被发现。」

**三个横切钩子,由注册方逐域提供,永不来自公民**:`inject`(调用时求值,**无条件覆盖** wire 上的值)、
`guard`(公民判不了的租户不变式,如 WorkItem 的归属判断:改不是你的东西返回 not-found)、
`on_error`(WorkItem 的面返回结构化失败而从不抛)。`check_injection()` 在任何绑定**之前**跑
且不 import 可选依赖 —— 「在没装 MCP 包的机器上,契约错误否则会表现成 module-not-found,
一个真失败伪装成另一件事」。

### 读面的可见度

`@read(visibility="founder")` → `_visible(fn, visibility)`(`:243`)按注释只管**列举**
(「没被列出不等于不被允许」),但 `read_uri()` 在不可见时也抛 `ResourceNotFound`,所以它**同时**是读闸。
`_read_kwargs()`(`:253`)只给**声明了 `visibility` 参数**的读方法传这个参数 ——
「能力由声明决定,基类从不假设」。

---

## 8. 写入漏斗

| kind | 语义 | 幂等 | 值得记的保证 |
|---|---|---|---|
| `upsert` | 建或改已声明字段 | 无 | merge:给了→`coerce()`;locked→保留旧值(建时取默认);没给→旧值,再没有→默认。旧行里的未知键会保留,附在声明序之后 |
| `create` | 只建不改 | **有** —— `idempotent_on` 逐字段相等 ⇒ `deduped: True`;不等则 `ConflictError` | 「重放一个 request_id 是 no-op,不是第二件活」 |
| `transition` | 状态字段 + `sets` 证据,同一次 CAS 替换 | 无 | 证据字段必须 `transition_only`,于是 `@write` 永远碰不到;把状态与证据拆开会留下非法中间态 |
| `append` | 只增不改 | **有** —— 按 `identity` 元组去重 | 没有新条目 ⇒ **不落盘、不 bump revision**:「幂等是没有第二次效果,不是效果相同」—— bump 会打断所有并发 CAS 并把审计日志灌满空写 |
| `amend` | 选中元素的受限键 | 值相等 ⇒ `changed: 0`,不落盘 | `amend_keys` 查两遍:建类期对元素 `shape`,运行期对方法体。`guard(row)` 必须抛,不许静默跳过:「人会以为自己处理过了,而它其实还在队列里」 |
| `patch` | 单例 | 无 | merge 规则**刻意不同**:`None` 意思是「不碰」,不是「保留旧值」 |

### 写后闸的实测代价

`ValidatorSpec` 的校验器是**在写锁内**跑的真 `python3 <script>` 子进程,120 s 超时;
脚本不存在本身就是一次回滚。本机实测:

| 校验器 | 墙钟 | 挂在哪 |
|---|---|---|
| `team/team-ops/validate.py` | ~590 ms | `role_upsert`、`resource_upsert` 各一 |
| `architecture/architecture-ops/validate_model.py` | ~285 ms | 仅 CI(Architecture 无写口) |
| 裸 `python3 -c pass` 基线 | ~33 ms | —— |

Goal 的两个写各声明**两个**校验器(自己的 + Project 的跨表检查),所以一次被批准的 goal 编辑
会在持锁期间 fork 两个解释器。正确、可审计,也是写路径上最慢的一环,遥遥领先。

### 漏斗是密的

每个写入口都先读 `current_operation()`,除非当前 `OperationSpec` 是匹配 kind 的写、
且 `target` 正是这个类,否则拒绝。那个 ContextVar 只在一处被设置 —— `Manager.invoke`。
全仓 grep 找不到第二个 setter;`domain/` 之外除一个迁移脚本外没有任何代码对公民 store 调
`write_entry`/`put_row`。一致性套件钉住了这条:「绕过 invoke 直调 transition 应拒」。

---

## 9. Document —— 单例路径

一个类、一个实例、一种写。与 `Citizen` 分家的理由给了两次:不做成单条目 Citizen
(那会逼出一个假主键,并让 `focus://<某物>` 变得可以想象),也不做成 `singleton=True` 开关
(那会把 `if cls.__key__ is None` 撒进基类)。

```python
class Focus(Document, store=InjectedDocumentStore("focus")):
    main_thread: str       = nonempty(maxlen=200)
    week_top:    list[str] = field(factory=list, item=item(minlen=1, maxlen=200))
    not_doing:   list[str] = field(factory=list, item=item(minlen=1, maxlen=200))

    @classmethod
    def scheme(cls): return "goal"     # 类叫 Focus,域是 goal
```

两处声明与存储的分岔,见 F8 与下文:

**类声明 3 个字段,行有 8 列。** `InjectedDocumentStore.read()` 在把行交给类之前,
剥掉 `id · owner_ref · revision · created_at · updated_at`。于是 server-managed 信封
完全住在 store 里 —— 与每个 Citizen 都不同,那些地方这五个是声明出来的 `server_managed` 字段、
会出现在反射出的对象 schema 里。`Focus` 的 `ObjectSurface` 因此为一张八列的行只广告三个属性。

---

## 10. 一致性证明与迁移进度

| 套件 | 断言数 | 本机结果 | 证明什么 |
|---|---|---|---|
| `domain/ops/selftest_write_kinds.py` | 48 | ✅ 48/0 | 五种写、每一条建类期拒绝、两种文件后端、BodyFile、InjectedStore CAS 透传、绕行守卫 |
| `domain/ops/selftest_domain_kernel.py` | 59 | ✅ 59/0 | 无禁用依赖;每个公民有 store/key/key-field;每个公民被某 Manager 拥有;无 `...` 方法体;无 write-locked 泄漏;`KEY_RE` ≡ `ingress.SLUG_RE`;manager 只抛可翻译的异常族 |
| `project/project-ops/selftest_schema_coverage.py` | 41 | ✅ 41/0 | 类逐字段复现已退休的手写 schema,外加登记过的加严 |
| `project/workitem/…/selftest_model.py` | 121 | ✅ 121/0 | 类逐属性覆盖 `workitem.schema.json`,含 `required` |
| `team/team-ops/selftest_schema_coverage.py` | 11 | ✅ 11/0 | 两份 team schema 的条目级约束全部由类接住 |
| `brain-mcp/tests/selftest_goal_reflect.py` | ~60 | 🟡 本机部分 | 反射出的工具面 ≡ 迁移当天的冻结基线;读面 ≡ 13 个 URI 的录制输出。卡在本机缺席的 `pydantic` |
| `brain-mcp/tests/selftest_domain_manifests.py` | —— | ✅ | catalog 不陈旧 · 恰好 11 个域 · 恰好 `{desk, memory, notebook}` 保留 v1 `domain.yaml` |

### 每个公民迁到哪一步

| 公民 | 手写 schema | 状态 |
|---|---|---|
| Goal · Area · Focus | ✅ 已删 | 类是唯一来源;`goal/model.py:36` 这么说,而且是真的 |
| Project | ✅ 已删 | `project.schema.json` 不在了;校验器改用 `Project` 判形状,由套件断言 |
| ProjectIntent | ✅ 从来没有 | 类拥有 |
| AgentNode · MachineActivity | ✅ 从来没有 | 类拥有 |
| WorkItem | 🟡 保留 14.9 KB | 类已被证明 121/121 覆盖;schema 按 **ADR 0108** 留住 —— 它是 `public_read_boundary` 的来源,且带 3425 字类里放不下的成文推理 |
| Role · Resource | 🟡 保留 2 × ~6.8 KB | 条目级约束 11/11 已由类接住;schema 只为三个没有类的文档级顶层键(`team`/`defaults`/`bindings`)与 3156 字推理而留 —— 与 ADR 0108 同型 |
| 5 个 infra 公民 | 🔴 5 份 13 KB | `jsonschema` 仍是校验器(`infra/api.py` 把它列为**硬**依赖);类是附加的 |
| Axis · NodeKind · EdgeRel | 🔴 3.9 KB | `model.schema.json` 仍校验生成出来的系统模型 |

---

## 11. 发现

12 条,分两档。每条都在本机复现过,不是推的。

### 第一档 · 后果越出声明层

**F1 · 闭集 enum 在两份出厂产物里都是空的。**
`schema.py:19` 把 Citizen 子类这条规则称作「价值所在」:模型应该连语法上都说不出不存在的领域。
两份产物里 `goal_upsert.input_schema.area` 只有 pattern。机制:`Area` 用 `InjectedStore`,
没绑实现时 `keys()` 抛,而 `of_annotation`/`of_field` 都用 `except Exception: choices = []` 吞掉。
反射器 A 从不绑 store;manifest 导出器绑的是**空**临时库。二者都产出无 enum 的 schema 且不报警。
测试为什么抓不到:`selftest_goal_reflect.py:313` 断言的正是这个 enum 并且通过 ——
因为它先在 `:169` 灌了一个有数据的 fixture 库。测试证明了机制,没有任何东西证明产物。
影响面比看上去窄:活服务在启动时库里有行就会带 enum,且三层运行期检查仍拒绝坏值
(manager 体内的闭集检查、`coerce_args` 经 `Area.get()` 解析、`Field.violations` 的 `ref_where`)。
丢的是**广告** —— 而 Distribution 与 disclosure catalog 读的这两份产物,现在与服务实际发的不一致。

**F2 · 有一个 team 校验器在依赖缺失时降级成「通过」,而它守着一条写路径。**
`team/team-ops/validate.py` 是**两个** team 写声明的 `ROSTER_VALIDATOR`。
没装 `jsonschema` 时它打印警告、跳过 schema 校验,然后 **exit 0 并宣布 `✓ PASS:schema · …`**。
`_run_validators` 把「脚本不存在」当回滚,但「脚本因为错误的原因返回 0」与成功无法区分 ——
写就提交了,闸比声明的弱。六个写路径校验器全查过:**只有这一个**带软 `except ImportError`。
对照鲜明 —— `infra/api.py:75` 把同一个依赖做成硬依赖,注释写着「hard dependency」。

**F3 · 三个 approval policy 都是审计标注,不是闸。**
声明 approval 做三件事:在 catalog 里置一个字段、给工具 schema 加三个可选参数、
让这些值出现在审计行里。它不拦任何东西。三个参数都 `default=None`;
`optional_approval_context` 在缺席时是空操作;`MUTATION.require` 校验的是**声明**格式良好
(存在、implemented、写了 writes/approval/implemented_by/validators),从不校验回执;
全仓搜不到任何一处读回 `approval_ref` 并验证它 —— `approval_prepare` 造出
`records://approval:…` 带 draft hash,没有消费者。
⚠️ **这与 `docs/design/2-citizens/citizens.md` 的表述冲突**:那里把
`explicit-human-confirmation` 写成「必须由人明确确认」,适用于「所有 upsert / accept / cancel / archive」。
实现里它活在客户端。审计记录了哪些调用带了回执 —— 是检测,不是预防。

**F4 · bus applier 触达同一批公民,但没有契约预检、没有审计。**
```
MCP  → citizen_reflect.call_write → MUTATION.execute → Manager.invoke   ✅ 预检 ✅ 审计
bus  → usecases/appliers.py       →              Manager().invoke      ❌      ❌
```
`appliers.py` 直接调 `ProjectManager().invoke`(`:193`)、`TeamManager().invoke`(`:295`)与 Goal 的 manager,
全文件不 import `mutation_contract`。所有结构性保证仍在(ContextVar、merge、不变量、CAS、校验器、回滚),
因为它们住在基类。丢的是 `mutations.jsonl` 里那一行。
公网面板发起的声明写是最该留痕的一批,而它们恰好不留痕。

**F5 · `exposure="hidden"` 在两个调用点是两个意思。**
```
persona.py:333  DECLARE = mutation_tools(domains={…}, command_exposure="l3")
                → hidden 被过滤 → project_archive/_pause/_resume 从不注册
persona.py:110  WORKITEM_MUTATIONS = mutation_tools(domains={"workitem"})
                → 不过滤 → workitem_cancel(同样 hidden)照常注册
```
声明说 hidden 是「注册但不广告」——「两个正交的问题」(`citizen_reflect.py:144`)。
对 manifest 核对过:`workitem_cancel` 在;三个已实现、有契约、有 CAS、有 approval 的
Project 状态迁移,任何 agent 都够不着。

### 第二档 · 代码与它自己的自述漂移

**F6 · `docs/design/2-citizens/citizens.md` 少算了两个公民。**
该文标题写「九个公民」并列出 9 个,同时给出判据「**它向外发布了一份 DomainSurface**」,
并指向 `domain/compiler/discover.py:9` 作为发布名单。那一行列的是 **11 个**;
`.gen/domain-surfaces.v2.json` 里也是 11 个域。缺的是 **`activity` 与 `architecture`** ——
两者都有 typed Manager、都有 operator、都发布 DomainSurface,按该文自己的判据就是公民。
同一节的「typed Manager(六个公民用)」也少了这两个(实际 8 个)。
这一条与其余不同:它要改的是 `docs/design/` —— 按 [`../design/README.md`](../design/README.md),
那是系统现状的唯一真相源。

**F7 · `domain/core/` 存在,装着 11 KB 没人读的 schema,并推翻本模块声明的不变式。**
`domain/__init__.py:14` 给了一条结构判据:「`domain/` 不是公民:它没有 `core/`、没有声明数据。
判据『有 `core/` ⟺ 有 as-code 声明源 ⟺ 是公民』在目录形状上肉眼可见。」
`domain/core/` 就在那儿,装着 `domain-manifest.schema.json`(10 KB)与
`domain-surface.schema.json`(1 KB)。没有任何 Python、CI workflow 或 shell 脚本读它们。

**F8 · 三份 v1 `domain.yaml` 从不被校验,尽管正好有一份 schema 描述这个格式。**
`discover.py:58` 用 `yaml.safe_load` 读进来,只查一件事:`document["domain"] == name`。
`reflect.py` 的 else 分支随后用 `.get()` 默认值读 `mutations`、`resources.read`、`exposure`。
F7 里那份没人读的 `domain-manifest.schema.json` 描述的正是这个格式,带 12 个必填顶层键。
一个 v1 声明里写错的 `approval` 会流进 catalog、流进 persona 派生的工具集,
只在调用时被 `APPROVAL_POLICIES` 成员检查拦下 —— 构建期的事实,请求期才发现。
覆盖 desk/memory/notebook 的全部 11 个 wire 工具。

**F9 · `@document` 禁 CAS 的理由今天不成立。**
`operation.py:184` 拒绝 document 写带 precondition,理由是「单例没有 revision 字段的先例,
要加就先给目标文档长一个 server_managed 计数器」。focus 行自搬进 object DB 起就有 revision 计数器,
而 `InjectedDocumentStore.patch()`(`store.py:563`)已经在用它做 CAS 并 bump。
方向是安全的,前提是假的;竞争失败的一方会拿到一个「声明说不会发生」的 `ConflictError`。

**F10 · `team/model.py` 的 docstring 描述的覆盖缺口,代码早已补上。**
该 docstring 写:「十一条实测约束里类接住六条、漏五条,每一处漏都是嵌套载荷形状 ——
基座的字段系统表达不了嵌套对象的内部结构。」基座后来长出了 `shape=`;
跑它自己指向的那个 selftest,现在打印 **「类接住 11 / 漏 0」**。
两份 schema 确实还留着,但换了理由(三个没有类的文档级顶层键 + 成文推理),
与 **ADR 0108** 同型。照着 docstring 读的人会得出「字段系统比实际更弱」的结论 ——
而 ADR 0108 正是为防止这类误读而写的。

**F11 · `__addressable__` 只被写、从不被读,它点名的那道闸不存在。**
五个公民声明 `addressable=False`,注释仔细解释了「`selftest_ref_schemes` 那道
all-five-or-nowhere 的闸」。`grep` 找不到该属性的任何读者;`find` 找不到那个测试文件。
与此同时 `AgentNode` 与 `MachineActivity` 带着 `addressable=True` 却根本没有地址,
默认 `scheme()` 给 17 个公民中的 8 个发了在任何产物里都不出现的 URI scheme
(`agentnode://`、`machineactivity://`、`edgerel://` …)。
`citizen.py:38` 恰好写着它违反的那条原则:「声明了却没有效果的契约点,比没有更糟。」

**F12 · `listing=` 枚举出的实例从不抵达客户端;工具 schema 是启动快照而读是实时的。**
四个公民声明了 `listing=` 回调,`resource_list()` 也认真实现了它(包括把 `visibility`
穿下去,免得把私有项目列给非 founder)。但服务路径从不调用它:`register_resources`
只调 `mcp.resource(address)(handler)`,FastMCP 用这些建自己的列表;
真正调 `resource_list()` 的那几个包装只被 selftest 调用。manifest 佐证:
**29 个 resource = 23 模板 + 6 静态,零实例条目**。
于是 agent 只有已经知道 slug 才读得了 `area://{area}`,要多花一次
`area://index` 往返 —— 而实例列举本是为省掉这一跳而设计的。
另一半:`tool_specs()` 在 `register_tools` 里只跑一次,FastMCP 在装饰时冻结签名,
所以任何由数据算出来的 schema 片段(今天是 `ref_to` 的 enum)都是**启动那一刻的快照**;
新建一个 active Area 不会改变已广告的 enum,要重启。读则相反,`read_uri` 每请求分派。
同一个公民,数据新鲜、契约陈旧,没有任何信号。

### 另记

`ActivityRows` 对无法解析的身份回退到 `principal://founder`,正是 `viewer.py` 指名禁止的回退(§6)·
`injected=` 承载两种不相干的含义:调用者身份与宿主提供的 server 值(§5)·
`YamlDir`/`YamlDoc` 无生产使用者,靠内核一致性套件维持绿色(§6)·
布局闸 `check_domain_layout.py:19` 列了 7 个公民、漏掉 `activity`,而它和别人一样有 `activity-ops/`。

---

## 12. 这条线靠什么立住

剥掉细节,它建立在三条属性上,也是任何抽取都必须保住的三条:

1. **一份 frozen `OperationSpec` 喂四个消费者** —— 建类期闸、构建期 catalog、运行期 MCP schema、写路径。
   任意两者不一致是 import 错误。
2. **形状与判断分离** —— `Field` 只判形状,`@invariant` 判其余。
   这是「不执行业务逻辑就能生成 schema」的前提,因而也是「schema ≡ 运行期检查」能被**证明**的前提。
3. **只有一个入口。** 一个 ContextVar,在一个方法里设置,被每个写入口检查。
   CAS、幂等、回滚、审计因此可以加在这一个咽喉上,而不是每个调用点。

三条都不依赖任何 OC 特有的东西。**不会**跟着走的是:`YamlList` 的文本手术与它的注释保全契约;
`KEY_RE` 与另一个包里的安全正则逐字节绑定;`_run_validators` 外壳调用仓内脚本;
`@read` 把 MCP resource 注解字段(`priority`/`audience`/`mime`)挂在声明上;
`context.py` 的那几个闭集;以及 `discover.py` 里硬编码的域名表。

## 13. 未决问题

只列代码、测试、产物与入口点回答不了的。

1. **F1 是已知并接受的吗?** 让编译产物带上 enum,意味着要先定义「对着活数据编译出来的 schema」
   是什么 —— 那样每建一个 Area,digest 就会变。代码里看不出这个权衡被考虑过。
2. **三个 hidden 的 Project 迁移是有意够不着吗(F5)?** archive 被记为无回头路的单向出口门,
   它该不该是一个 agent 动词,是产品判断。
3. **客户端 HITL 是终态设计吗(F3)?** 回执机制完整建好却不作为闸使用,读起来像一个决定 ——
   但没有任何地方写下来,而设计文档写的是相反的保证。
4. **那 10 个只能批量查的公民要地址吗?** 7 个公民有 URI 空间与逐实例读;
   10 个(infra ×5、architecture ×3、activity ×2)在 catalog 里有完整对象 schema、
   **零** resource,只能经一个批量查询工具触达。基座是按第一种形状设计的,
   过半实例活成了第二种,而没有任何地方命名这个分型。
5. **三个 v1 域会迁吗(F8)?** 它们带着 `manager: {status: none}`,产出
   `schema_status: legacy-untyped` 的操作。有一道闸断言它们恰好是三个 ——
   读起来像天花板,不像期限。
