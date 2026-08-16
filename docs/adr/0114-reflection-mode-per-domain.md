---
id: "0114"
title: "反射模式按域选:有写口的域反射成 typed 工具,零写口 + 图结构 + 类型多的域反射成一个 query + 可查询的 ontology 元数据"
status: accepted
date: 2026-08-11
deciders: [founder, architect]
tags: [citizen, reflection, disclosure, infra, ontology, mcp, tool-surface, context-compiler]
decision: "把『一个域怎么反射进手的上下文』从**一条全仓规则**改成**按域二选一的判据**,并让 infra 成为第二种模式的第一个域。①【判据】有 `@write`(typed mutation)⇒ **模式 A:反射成 N 个 typed 工具**,方法名即工具名,签名即闸;零写口 **且** 价值主要在对象之间的边 **且** 类型数还在增长 ⇒ **模式 B:反射成 1 个 `<domain>_query` 工具 + 一份可被查询的 ontology 元数据**。三条 B 条件是**合取**,少一条就回 A。②【为什么判据是写口】模式 A 最大的价值是写路径的强类型保障——`founder_only` 字段在 schema 里根本不生成参数、外键在 enum 闭集上传不错、`mutation_contract` preflight 查得到。这份价值对一个 `mutations` 恒为空的域**等于零**;而它的代价(常驻面随类型数线性增长)照付。③【L0/L3 不变,只换 L1/L2 的内容】L0 仍是每域一行 `Manager` docstring 首行;L3 仍是 `@read(address=)` 的 resource;变的是 **L1 从『方法清单』换成『类型图 + 边清单』,L2 从『N 个方法签名』换成『一个 query 工具的签名』**。L1 的机制一个字不改——它本来就是**一个 function 的返回值**(带内披露、零协议依赖,`citizen-object-model.md` §5),这里只是把返回内容从动词换成名词。④【query 的形状】`<domain>_query(type=, where=, follow=, fields=)`:`type` 的 enum 来自既有的 `Citizen.keys()` 闭集机制;`follow` 的 enum 来自 link type 注册表;`fields` 是属性投影(按受众裁上下文,与 `@read(audience=)` 同轴);`where` **恒为 JSON 可序列化的字典 DSL**(`{field: {\"$op\": value}}`),**不引 Python 运算符重载**——通道恒为 MCP,function call 边界上表达不了运算符。⑤【显式记账的代价】模式 B **动了『工具名 = 方法名,无映射表』这条性质的适用范围**:`<domain>_query` 本身仍是方法名,但 `type=` 的值不再是任何方法名的一部分。这是一次真实的取舍,不是无损重构,故写进本 ADR 而不是藏在实现里;补偿是 `type=`/`follow=` 都取自闭集,拼错在 schema 层就被挡。⑥【首个适用域 = infra】它三条全中:`mutations` 恒为空(ADR 0104 裁定,不是没做完)· 价值~100% 在边上(『core-host 挂了炸什么』是四跳遍历,不可能为每种问题预写一个 `@compile`)· 类型数在长(九类实体 + 六功能区 + 17 个 mcp 槽)。⑦【明确不推广】goal / workitem / project / team / context / architecture / project-intent **一律留在模式 A**;它们高频、有写路径,typed 工具在那里是对的。本 ADR 不是『全仓换反射器』,是『反射器长出第二个后端,按判据分流』。⑧【不做】不为模式 B 引入通用查询语言(SQL/GraphQL/Cypher):`where` 只做字段级过滤,跨类型的 join 由 `follow` 一跳一跳走;要更强的,先证明有第二个域需要它。"
why: "第一,**现行的一条全仓规则在 infra 上会直接撞破一条既有不变量**。`citizen-object-model.md` §10.10 立了『常驻成本 = O(域数),不随方法数增长』;而 infra 一个域内部的类型数(实测:三张表 41 + 5 + 4 = 50 个对象,推出的目标类型 9 类,外加 `external/` 六功能区与 17 个 mcp 槽)会让 L1 在域内部退化成 O(类型数)。不换模式,要么 infra 的面挤爆 L1,要么 infra 永远只能有零个面——今天选的是后者(`infra/manager.py` 一个操作都没有),代价是这个域对手完全不可见。第二,**判据必须是『写口』而不是『大小』或『复杂度』**,因为写口是唯一能把『强类型保障值不值这份常驻成本』这个权衡量化的东西:有写口时 schema 挡的是**不可逆的错**(改坏声明要回滚整文件),零写口时 schema 挡的是**一次白跑的查询**。用『复杂度』当判据会立刻变成主观争论;用『有没有 @write』当判据,`domain/ops/` 的结构闸一行就能判。第三,**这不是引进 Palantir,是承认 OC 已经走到了同一个岔口的另一侧**。Palantir AIP 给 agent 的工具是恒定闭集(object query / action / function / update-variable / command / request-clarification),加一个 object type **工具数 +0**;它的官方理由写在 object query 的文档里——『specify accessible properties to make queries more token-efficient』。同一个发现,它当性能优化,OC 的使命句当第一性原理(把上下文裁到接收者的吸收上限)。差别只在:Palantir 全平台一种模式,OC 按域选——因为 OC 有 Palantir 没有的东西,就是七个域各自不同的写口密度。第四,**L1 早就是这套机制的胚胎**,所以迁移代价比看起来小得多:`disclosure-plane.md` §5 已裁定不押注 `notifications/tools/list_changed`(CC 按 server name 缓存 · Codex 拒绝实现),L1 因此被设计成『一个 function 的返回值』。带内披露天然能返回任何东西——今天返回方法清单,换成返回类型图不需要任何协议支持。第五,**代价要显式记账而不是粉饰**。『工具名 = 方法名,无映射表』(§10.8)是 OC 赢过 Palantir 的地方之一(OSDK 的 camelCase↔snake_case 自动映射层制造了『一件事两个名字』);模式 B 在一个受控的位置让出了它的一部分。让出的边界必须写清楚:让出的是『类型名进不进工具名』,**没有**让出的是『同一件事有两个名字』——`type=` 的值就是类的 `scheme()`,仍然只有一份。第六,**风险与它的缓解**:模式 B 的模型要多几轮往返才拿到答案(Palantir 的 prompted tool calling 一次只能调一个工具,native 才能并行),对高频写路径不可接受、对低频诊断型查询可接受——而这恰好与判据①的分流一致,不是巧合:有写口的域天然高频。第七,**为什么现在做而不是等 infra 的 ontology 全落地**:反射模式决定 `infra/manager.py` 长什么样,而 §11 的基座阻塞(interface 需要 `domain/` 支持非存储型基类)会让类型切分先卡一阵;判据先立住,可以避免这段时间里有人按模式 A 给 infra 加一批 `@read`——那批工具将来要全删。"
design_refs: ["infra-ontology", "citizen-object-model", "disclosure-plane", "system-topology"]
project: "one-creator"
supersedes: null
---

# ADR-0114 反射模式按域选

## 上下文

七个一级公民今天共用**一条**反射规则(ADR 0103):`manager.py` 的每个 `@read`/`@write`/`@compile`
方法反射成一个 MCP 工具或 resource,**工具名 = 方法名,无映射表**。这条规则是为
goal 打样的,而 goal 的形状是:2–3 个 Citizen、关系浅、写路径是主戏。

infra 的形状与它相反:

| | goal / workitem | infra |
|---|---|---|
| `mutations` | 有,是主戏 | **恒为空**(ADR 0104) |
| 价值在哪 | 单个对象 | **对象之间的边** |
| 类型数 | 稳定 2–3 | 九类实体 + 六功能区 + 17 槽,**在长** |

结果是 infra 今天在手面上的分量**恰好是零**——`infra/manager.py` 一个操作都没有。
那是一次自洽的选择(与其挤爆 L1,不如不出现),但它的代价是:**整个系统的环境信息,
agent 完全够不到**。

## 决策

见 frontmatter `decision`。一句话:

> **有写口 → 模式 A(N 个 typed 工具),强类型保障值钱。
> 零写口 + 图结构 + 类型多 → 模式 B(1 个 query + ontology 元数据),常驻成本值钱。**

判据三条 B 条件是**合取**;少一条回 A。

## 后果

**好的**
- infra 第一次能被 agent 查询,而 L1 常驻只多一行;
- 「常驻 = O(域数)」在 infra 内部继续成立,不退化成 O(类型数);
- 属性投影(`fields=`)让上下文编译器在这个域上从"整对象 or 不给"变成连续可调。

**要付的**
- `type=` / `goal=` 的值不再是方法名的一部分(见 `decision` ⑤);
- 模型多几轮往返才拿到答案。

> 📌 **2026-08-11 落地更正:第三条代价不存在。**
> 本 ADR 初稿写着"反射器多一个后端要维护(`domain/` 侧的改动范围待定)"——**实测是错的**。
> 模式 B 用**一个 `@compile` 方法**就完整实现了,`domain/` 与
> `brain-mcp/kernel/boundary/citizen_reflect.py` **一行未改**:
> ① `@compile` 无地址本来就反射成 MCP tool(`citizen_reflect.py:118`);
> ② 参数注解是 Citizen 子类时,基座本来就生成 `enum: Cls.keys()` 并在调用前强制成对象
> (`domain/schema.py:44–51` · `citizen_reflect.py:326`)—— 于是 `goal: Procedure`
> 直接拿到闭集 enum。
> **⇒ 模式 B 不是"反射器的第二个后端",是既有机械件的一种组合用法。**
> 这条更正把本 ADR 的实施成本从"要动基座"降到"域内一个方法",也消掉了
> "它是一条 domain 级裁决穿着 infra 的衣服"这个疑虑。
>
> 一个**仍然存在**的小缺口:`direction` 这类**非 Citizen 的闭集进不了 schema**
> (基座只对 Citizen 子类生成 enum),只能在运行时响亮拒绝。要么将来给基座补
> `Literal` 支持,要么把这类参数也建成公民 —— 两条都不在本 ADR 裁定。

**明确不变**
- ADR 0104 的零写口裁定不重开;`mutations` 仍恒为空。
- 另外六个公民一律留在模式 A。
- L0 与 L3 的机制不变。

## 重开本裁决的条件

1. **infra 长出了第一个 `@write`** —— 那时模式 A 的价值回来了,判据①自动把它切回去;
2. **第二个域需要模式 B** —— 若届时两个域对 `where`/`follow` 的需求分叉,再讨论要不要引入统一查询语言(`decision` ⑧当前明确不做);
3. **实测证明往返成本不可接受** —— 例如诊断一次爆炸半径要 5 轮以上,那说明 `follow` 的粒度切错了,该先改粒度而不是回退模式。

## 落地

设计章:[`../design/infra-ontology.md`](../design/infra-ontology.md) §10(agent 面)与 §2(为什么是 infra)。
⚠️ §11 的基座阻塞(interface 需要 `domain/` 支持非存储型基类)是类型切分的前置条件,
**但不是本 ADR 的前置条件** —— 判据现在就该立住,防止这段时间里有人按模式 A 给 infra
加一批将来要全删的 `@read`。
