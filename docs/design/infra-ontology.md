---
doc: design
title: "Infra 的 ontology 化 — 节点不动 · 边全派生 · 断言与规程各升一等 · agent 面只有一个 query"
status: current
summary: "infra 曾是三张平表,用 layer×area×category×domain 四根重叠分类轴替类型系统干活(实测 category 89% 取同一个值、19% 的组件没有真检查、9 份重复的恢复散文)。现落地的设计不是切更多类型——45 个对象上那是纯成本——而是把关系和断言从属性里拿出来:三张节点表一个字节不动,六种边由 api.edges() 全部派生(其中 backed_by 与 checked_via 此前完全不可见),断言升为 Expectation 公民(一个节点终于能挂多条检查),规程升为 Procedure 公民(produces − 现状 = 你还差什么,exemplar 差集恒为空是它的自校验),agent 面按 ADR 0114 只有一个 infra_query。零写口(ADR 0104)不变"
canon: infra-ontology
domains: [infra]
adrs: ["0114", "0104", "0103", "0058", "0068", "0091", "0044", "0079"]
last_reconciled: "2026-08-11"
---

# Infra 的 ontology 化

> **本章 = 系统某一面的当前状态(单一真相源)。** ✅ 四步已落地(§0.1);
> "infra **现在**由什么组成、怎么恢复"看 [`system-topology.md`](system-topology.md)
> (五层异构模型 + Machine/Hand/Component 协议),**本章讲类型与边**。
> 调研出处:[`../research/palantir-ontology-and-oc-citizen-model.md`](../research/palantir-ontology-and-oc-citizen-model.md)。

## 0. 一句话与判据

> **不是给 infra 更多的类型,是给它一张断言表、一张规程表,和一个从既有字段算出来的边投影。**
> 把 **enum 降解成 type** 是错的方向(45 个对象上是纯成本);
> 对的方向是**把字符串升格成 link、把字段升格成一等物**。

**判据:条件字段 = 缺失类型的签名。** 一个字段只在部分行有意义,说明那些行本该是别的东西
——但"别的东西"未必是一个新的节点类型,更常见的是**一条边**或**一条断言**。

### 0.1 落地实况(2026-08-11,四步全绿)

| 步 | 产出 | selftest |
|---|---|---|
| 0 | `components.yaml` 六个缺口 + 一条烧了 6 天的假红(§1.3) | 41/41 合 schema |
| 1 | `api.edges()` / `graph_findings()` —— **104 条边,零新声明** | 19 项 |
| 2 | `Expectation` 公民 —— 一个节点终于能挂多条检查 | 20 项 |
| 3 | `Procedure` 公民 —— `produces − 现状` = 你还差什么 | 15 项 |
| 4 | `infra_query` —— 这个域**唯一**的 agent 面(ADR 0114) | 28 项 |

**三张节点表(`machines`/`hands`/`components`)自始至终一个字节没动。**
`domain/` 基座零改动;ADR 0104 的零写口未重开(`mutations` 仍恒为空)。

---

## 1. 证据(实测)

### 1.1 四根重叠的分类轴压在一张平表上

| 轴 | 取值数 | 实际分布 |
|---|---|---|
| `category` | 3 | **mechanism 32 / account 3 / hardware 1** —— 89% 取同一个值,**它没有在分类** |
| `layer` | 5 | host / compose / in-container / remote-node / data-store |
| `area` | 16 | 自由文本 |
| `domain` | 5 | **"仅 category=mechanism 填"**,条件性写死在注释里 |

真正在分类的从来不是 `category`,是 **`external/` 的六个功能区**(A 线入站 / B 线出站 / 叶子,ADR-0044 背书)——而它住在 markdown 表格里。

### 1.2 条件字段与重复

| 观察 | 数字 |
|---|---|
| 三张表**共有字段** | 7:`name area critical declared_in doctor presence recovery` |
| Component 的条件字段 | `presence` 3/36 · `surfaces` 1/36 · `depends_on_refs` 1/36 |
| Component 缺 `title`/`description` | machine/hand 有,component **完全没有** |
| `recovery.how = "infra/deploy/up.sh"` | **重复 9 次** |
| `doctor.check: declared` | **14 个节点**(全表) |
| probe 的"类型" | 7 种前缀按字符串分发;`components.yaml:10–17` **那段注释就是类型定义** |
| `depends_on_refs` 值域 | 只能指 Component(`api.py` 剥 `infra://` 后只查组件名)——**实现意外** |

`layer` 还有一处**一半派生一半手填**:Hand 不声明它(`api.py` 从 Machine 抄),Component 手填。

### 1.3 缺口与假红(步骤 0 已修)

对根 `docker-compose.yml` 的 14 个服务逐条核对:

| 对象 | 问题 | 处理 |
|---|---|---|
| `brain-mcp` | 已随 **ADR 0091** 于 2026-08-05 退役,声明仍在且 `critical: true`;`doctor.py` 的 `check_container` 用 `name in out.split()`(**精确 token**,不误中 `-orchestrator`)⇒ **每天红一次并告警** | **删** |
| `brain-mcp-cockpit-bot` | :8933 公网 Panel Function surface(ADR 0079),常驻,未声明 | 补 |
| `bridge-socat-{browser,win,cu}` | 是 `catalog.yaml` 里**全仓仅有的三条 `substrate: true`**(a-browser/a-win/a-cu)在 infra 侧的落点 | 补 |
| `hermes-studio` · `n8n` | 带 `profiles:`,`up.sh` 不起它们 ⇒ 写 `container:` 探针就是新假红 | 补,探针给 `declared` |

> ⚠️ **不该补而看起来像缺口的**:`rsshub`(🔴 未上栈,L6 门)· `langbot`(未上栈)·
> `oauth-haiku-shim`(已退役)· `inbound`(README **陈旧**,描述的文件仓里不存在)。
> **它们缺席是对的。** 真正的病不是"漏登记",是 infra 没有地方表达"建好了但没上栈"。

---

## 2. 为什么 infra 必须和另外六个公民不一样

| 性质 | infra | goal / workitem |
|---|---|---|
| **价值在哪** | ~100% 在**边**上("core-host 挂了炸什么"是多跳遍历) | 单个对象 |
| **类型增长** | 节点三类 + 断言 + 规程 + 17 个功能槽,还在长 | 稳定 2–3 |
| **有没有写口** | **零**(ADR 0104,不是没做完) | 有,且是主戏 |

第三条最关键:现行反射机制最大的价值是**写路径的强类型保障**;infra 一个 mutation 都没有,这份价值对它**等于零**,而代价(常驻面随类型数增长)照付。⇒ [ADR-0114](../adr/0114-reflection-mode-per-domain.md)。

---

## 3. 边:六种,**全部派生,零新声明**

`infra/api.py::edges()` → `{src, rel, dst, via}` 三元组,当前 **104 条**。

| 边 | 从哪派生 | 此前的可见性 |
|---|---|---|
| `runs_on` | `hands.machine_ref` · `components.layer`(非 remote-node → 唯一 host 机) | 部分 |
| `depends_on` | `components.depends_on_refs` | 有 |
| `exposes` | `components.surfaces` | 有 |
| `declared_by` | `declared_in` → `file://<path>` | 字符串 |
| **`checked_via`** | 断言里 `backup-age` 探针的第一个 arg | ❌ **完全不可见** |
| **`backed_by`** | catalog 的 `transport: http` 端点 → infra 对象 | ❌ **完全不可见** |

**每条边带 `via`(出处)**,因为并非每条边同样硬:`machine_ref` 是显式声明,而"components.layer 非 remote-node ⇒ 跑在唯一那台 host 机上"是**推断**。混成一样会让下游以为推断的边和声明的边一样可信。

### 3.1 `backed_by` 的判据是 `transport` 本身

实测 catalog 122 条:

| transport | 条数 | 结论 |
|---|---|---|
| `stdio` | 14 | 用时起用完走 → **无期望态,本就不该有 infra 对象** |
| **`http`** | **8** | 常驻端点 → **必然有一个 infra 对象**,可穷举闭集 |
| 无 mcp | 98 | 内容件,不涉及 |

8 条全部可解析:`lark→lark-mcp`、`playwright→playwright-mcp`(主机名);`a-browser/win/cu→bridge-socat-*`(端口 8931/8951/8971);`dify-canary`、`idea-factory-top3` 落不到 → **报成缺口**;`context7` 是公网 SaaS → **正确地没有对象,不报**。

> 这治的是:**一个 `transport: http` 的能力指向一个不存在/挂掉的组件,系统此前一个字都不会说。**
> lark 那条链唯一的连接是一个 URL 主机名子串。

### 3.2 `graph_findings()` 与 `validation_errors()` 分开

前者是**图合不合理**(边指得到吗 · 有期望态的东西有没有人看着),后者是**声明合不合法**(schema + 跨表外键)。后者需要 `jsonschema`,前者不需要 —— **分开才能在没装校验器的机器上跑**。

当前 4 条,全是真问题:`notebook` 的 `declared_in` 既不存在也没被 gitignore · `dify-canary`/`idea-factory-top3` 是 http 但落不到对象 · `hermes-cron-run-records` 的 `declared_in` 装了 2 条路径(字段语义被撑破)。

---

## 4. 断言:`Expectation` 升为一等

`doctor` 此前是节点上的**一个字段**,于是**一个节点只能有一条检查**。两个后果:

① 想加第二条断言,就得**伪造一个组件**(`records-substrate-drift` 那类条目的全部内容就是 `doctor` + `recovery`);
② 想表达"这个对象没人看着",只能写 `doctor: {check: declared}` —— 一个 null-object,**14 个节点**这么写。

反向证据同样硬:`memory-space` 的探针是 `backup-age:hermes-home:1` —— 它**借了别的对象的检查**,因为它住在那里面。那是一条**没被建模的包含关系**,靠探针字符串偷偷表达。

### 4.1 过渡期:零改动三张现有表

`api.expectations()` = **声明的** + 从节点 `doctor:` 字段**派生的**,每条带 `source`。

- 派生**逐字节忠实**(selftest 逐节点验 `render(parse(check)) == check`)⇒ doctor 行为不变;
- `check: declared` 派生出**零条** ⇒ **"没人看着"从此在数据形状上直接可见**;
- ⇒ 新能力(一个节点多条断言)立刻可用,而三张表一个字节不用改。

### 4.2 `severity` 为什么在断言上

`critical` 回答的是"**这条红了要不要叫醒人**" —— 那是**断言**的属性。同一个节点可以有一条必须叫醒人的断言和一条只记账的。

> **显示与告警刻意分开**:`doctor` 的星号仍看节点 `critical`(显示语义零变化),
> **要不要叫醒人**改看断言 `severity`。跟着 severity 走会让 `kanban-db` 这类
> 「节点关键、但现有断言只够 warn」的对象在列表里失去重要度标记。

### 4.3 落地的两条声明断言

| 断言 | 意义 |
|---|---|
| `kanban-db-present` | **0 → 1**:它是 critical 却零检查(`graph_findings` 报的那条) |
| `cli-proxy-api-serving` | **1 → 2** ★ 节点已有的 `container:` 只证明容器在,不证明**它在服务**,而所有模型调用都经这一层 —— 旧模型里这条断言**无处安放** |

两条都先给 `severity: warn`:探针未在 core-host 上实证过,而本轮刚删掉一条烧了 6 天的假红。

### 4.4 `doctor` 的改动边界

`results` 仍按**节点名**键控 —— `brain-mcp/app/adapters/health.py:89` 按节点名读,且 `:142` 断言"未覆盖的组件不得默认算健康"。所以按 `asserts` 分组、**对象状态 = 全部断言里最坏的那条**;七个探针函数一行未动(probe 渲染回旧字符串复用)。

---

## 5. 规程:`Procedure` 升为一等 —— 「我要做 X,现在差什么」

「怎么做」此前散在 **8 份 runbook** + `external/*/README.md` 的接入路线图里,**而散文会烂**:`external/mcp/inbound/README.md` 自称 "✅ LIVE",它描述的 `server.py` / `docker-compose.inbound.yml` 在仓里根本不存在。

规程**不写步骤,写终态**:

| 字段 | 作用 |
|---|---|
| `produces` | 跑完之后图上**该有什么** ⇒ `produces − 现状` = 你还差什么 |
| `exemplars` | 这条路径的**已完成实例** ⇒ agent 直接展开它们的当前子图当模板 |
| `gates` / `refs` | **不可验证**的步骤归这里 |

### 5.1 硬约束:`produces` 只写**可验证**的

每条都必须能对着 `api` 的读面判真假。不可验证的步骤(如 agentgateway 的 per-profile 路由收窄)进 `gates`/`refs`,**不许进 `produces`** —— 混进去会让已完成的 exemplar 也报差,那份差集就再没人信。

> **这条由 selftest 强制:每个 exemplar 的差集恒为空。**
> 实测 `playwright` / `lark` 各 5/5 满足、0 缺。这也是"规程写对了没有"的唯一客观判据。

### 5.2 它是漂移体检机的第三根轴

```
records-substrate-drift    【声明 ↔ 现实】
project-declaration-drift  【物化 ↔ 声明】
procedure_diff             【规程 ↔ 声明】   ← 新
```

`produces` 因此**不是新发明**:它是 [`system-topology.md`](system-topology.md) §0 那条「声明 → 公用读边界 → 生成/校验」模式的**第四次应用**,只是对象从"组件"换成"规程"。

### 5.3 命名约定由 exemplar 教

`onboard-http-mcp` 的 `{subject}` 展开成能力 `<subject>` 与组件 `<subject>-mcp` —— **这条约定不是拍脑袋定的,是 playwright/lark 两个实例教的**,并由 selftest ⑥ 钉住。

---

## 6. Agent 面:一个 `infra_query`(ADR 0114)

```
不给参数            → 类型图 + 边清单 + 规程清单 + 现存问题(域的自描述)
start [+direction]  → 遍历。impact = 我挂了炸什么(默认)/ needs = 我要什么在
goal + subject      → 「我要做这件事,现在差什么」
```

**加一个节点类型,常驻 +0。** L1 从"方法清单"换成"类型图与边" —— 机制一个字没改(它本来就是**一个 function 的返回值**,带内披露、零协议依赖)。

### 6.1 ⚠️ 方向必须显式,不许混

初版是双向遍历。实测:`lark-mcp` 走 2 跳会经 `runs_on` 撞进 `core-host` 这个 **hub**,再反弹到**全部 43 个对象** —— 答案变成"整个系统",等于没答。**方向一混,任何两点都在 2 跳内连通。**

改单向后:`lark-mcp` 的 impact = `['capability://lark']`;三条 socat 桥各自精确落到 `a-browser`/`a-win`/`a-cu`。

### 6.2 闭集进 schema

`goal: Procedure` ⇒ 基座按 `domain/schema.py:44–51` 生成 `enum: Procedure.keys()`,并在调用前把字符串强制成对象。
`direction` 的闭集**今天进不了 schema**(注解是 `str`,基座只对 Citizen 子类生成 enum)⇒ **运行时响亮拒绝**,不静默走默认分支。

### 6.3 manifest 不许撒谎

`@compile` 不改 truth ⇒ 进不了反射出的 `mutations[]`,但它**确实在手面上**。故 `extra_l3_tools: [infra_query]`(同 workitem 的 `workitem_get/list`),否则 manifest 会说"infra 有零个工具"。

---

## 7. 关键不变量 / 边界

1. **零写口不变。** `mutations` 恒为空(ADR 0104);selftest 断言这个 Manager 一个写方法都没有。
2. **边全派生。** 没有 `edges.yaml` —— 真相仍在各自字段里,边是投影。
3. **派生 ≠ 声明。** 边带 `via`、断言带 `source`;推断出来的不许冒充声明的。
4. **不许再有 null-object 探针。** 没有断言就是没有,不用 `declared` 冒充。
5. **`produces` 只写可验证的**,判据是 exemplar 差集恒为空。
6. **遍历方向不许混**(§6.1)。
7. **假红与假绿同罪。** 探针指向不存在的对象 ⇒ 结构错误(§1.3 那条被违反了 6 天)。
8. **联邦引用不吞并**(承接 [`system-topology.md`](system-topology.md) §0):`declared_by` 是指针,各层原生机制仍是权威;typed link 只给指针加类型,不搬家。
9. **`graph_findings()` 不依赖 `jsonschema`** —— 校验器缺席的机器上仍要能看图。

---

## 8. 明确不做(含**已被否决**的中途方案)

- ❌ **不切九类实体。** 中途设想过按 Service/Job/StateAsset/Credential/Device/… 切九个类型,**已废**:45 个对象上是纯成本(九个 store + 九个 owns + 一次迁移),异构性没消失、只是被摊开。真正该抄 Palantir 的只有两条——**关系一等、断言一等**——它俩不要求增加类型数。
- ❌ **不建 `edges.yaml`。** 逐条检查后两条"派生不出来"的边都不需要它:`substrate_for` 是组件自己的属性;`occupies`(哪个 profile 占哪个席位)**是运行态不是声明**,写进 YAML 立刻会漂,该走探针。砍掉它顺带解决了方向问题(若声明在 infra,就是 infra 在陈述 team 的事实)。
- ❌ **不引入 Palantir 的数据集成层**(Funnel / 索引 / 物化)。infra 的"异构"是**类型异构**不是**来源异构**。
- ❌ **不做微服务拆分**(OMS/OSS/Actions Service)。硬约束仍是 stdlib + PyYAML。
- ❌ **不加第五根分类轴。** 正确动作是**减轴**。
- ❌ **不把 §6 的 query 模式推广到别的公民。** goal/workitem 高频 + 有写路径,typed 工具在那里是对的(ADR 0114 明确不推广)。
- ❌ **不把 `Expectation` 做成通用规则引擎。** 一条 probe + 一条 `asserts`,七种 kind 是闭集。

---

## 9. 未决

| # | 事 | 卡在哪 |
|---|---|---|
| 1 | **七个共有字段仍抄三遍**(`name area critical declared_in doctor presence recovery`) | 需要 interface。基座两道闸挡着:`selftest_domain_kernel.py:51` 要求每个 Citizen 有 store,`:63` 要求被某 Manager 拥有 ⇒ 中间类过不去;而普通 mixin 的字段**被忽略**(`citizen.py:99–101` 只认 `base.__fields__` 与子类自己的 `__annotations__`)。**实测字段继承本身是通的**,卡住的只有那两道闸。该改动影响全部七个公民,**不在 infra 范围** |
| 2 | `Slot` / `Implementation` 三段(17 个功能槽 + "建好了但没上栈") | 需要 #1,或接受再加一张平表 |
| 3 | `layer` 改派生 · `category`/`domain` 退役 | 要动创始人手写的三张表 |
| 4 | 跨公民 link(`backed_by` 已派生;`substrate_for`/`occupies` 未做) | `infra/model.py:35–42` 有一条**明确的既有裁定**:跨表引用刻意留在 `api.py`、不搞公民互相 import。`backed_by` 走派生**不违反**它(边是 `api.py` 的投影、存字符串);要把它升成声明式 typed link,得先翻那条裁定 |
| 5 | 三张表的 `schema_version` ↔ `YamlList` 顶层键契约对不上 | 既存缺陷,非本轮引入,三张老表与两张新表同款 |
| 6 | `infra/README.md` 的全景表已陈旧 | `gen-system-view.py` 需 `jsonschema`,本机无 pip |

---

## 10. 相邻章节

| 想知道 | 去哪 |
|---|---|
| infra **现在**由什么组成、怎么恢复 | [`system-topology.md`](system-topology.md) |
| 底座/资源/profile 三层与 catalog 语义 | [`resource-model.md`](resource-model.md) |
| 反射模式怎么按域选 | [ADR-0114](../adr/0114-reflection-mode-per-domain.md) |
| infra 为什么零写口 | [ADR-0104](../adr/0104-infra-write-model-profile-direct-edit-without-contract.md) |
| 一级公民的类/反射机制本身 | [`citizen-object-model.md`](citizen-object-model.md) |
| 四层披露的判据与降级 | [`disclosure-plane.md`](disclosure-plane.md) |
| 这些结论怎么调研出来的(Palantir 对照) | [`../research/palantir-ontology-and-oc-citizen-model.md`](../research/palantir-ontology-and-oc-citizen-model.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。
§9 的 #1 一旦解决,§8 第一条(不切九类实体)仍然成立 —— interface 解决的是**字段重复**,
不是类型数;两件事别混。*
