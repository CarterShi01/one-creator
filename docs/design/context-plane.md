---
doc: design
title: "Context — 一个 WorkItem 的生命周期 · 溢出即写下来 · 关单即汇总留长期;传归 A2A、读归 MCP"
status: current
summary: "Context 的本体是 WorkItem 从开到关的生命周期;A2A 管 agent 间传递,MCP 管跨边界读,Execution 管 Backlog Card/DAG 与 run,Storage 托管单期 work.unit 与长期 Memory。"
canon: context
adrs: ["0113", "0112", "0110", "0100", "0096", "0095", "0086", "0085", "0081", "0080", "0069", "0062", "0061", "0057", "0049"]
last_reconciled: "2026-08-11"
---

# Context(context)

> **本章 = OC 上下文体系的单一真相源。** 决策增量在 [ADR 0085](../adr/0085-context-three-layer-attribution-a2a-mcp-lifecycle.md)
> (三层归位)与 [ADR 0080](../adr/0080-context-plane-first-class-carriers-registry.md)(立为一级模块);
> 怎么落在 [`../briefs/context-lifecycle-spec-and-plan.md`](../briefs/context-lifecycle-spec-and-plan.md)。
>
> **一条纪律贯穿全章:OC 自己那半必须保持小。凡 A2A 或 MCP 已有的,一律不自造。**

> ⚠️ **分层那一半已移交(2026-08-08)** —— [`context-layers.md`](context-layers.md)
> (canon `context-layers`)**取代**本章 **§2.3(溢出)· §2.4(持久度三档)· §3(六步生命周期)**。
>
> 那一章自己也改过两版,现状是**第二版**:第一版(ADR 0100)把组织轴换成「主体 subject 四层」
> 并引入根/枝索引树与 budget;**2026-08-08 简化时把索引树整套删了** ——
> 它守的是声明自洽而非机制通畅。今天的模型只有两个概念:**Source**(真实存在、有地址的东西)
> + **`exposure`**(它怎么到 LLM 手里:injected / documented / flowed / none),
> `subject` 与 `medium` 降为属性,`tier` 是派生的历史编号。
>
> **本章 §1(A2A/MCP/OC 三层归属)· §4(本地文件 vs MCP Resource 的读法)· §5(协议映射不自造清单)
> 继续有效且与之正交,未被取代。** 章节号一律不动:它们被旧 `context-registry.yaml` 头注、
> `memory-plane.md`、`storage-plane.md` 与若干 **append-only 的 ADR** 按号引用,搬动 = 成批锚点失效
> (同 §7 对 `idp-standards-layer.md` 的处置:**物理不动,逻辑归属由新章声明**)。

## 0. 一句话

**Context 的本体不是「上下文住哪」,是「一个 WorkItem 从开到关的生命周期,加上每一步什么必须写下来」。**
其余分属既有面:**A2A 管怎么传,MCP 管怎么读,Execution 管卡与 run,
Storage Catalog 管它们的物理托管地址。**

## 1. 三层归属

### 1.1 谁管什么

```
A2A  ─ agent 之间协作     WorkItem(contextId) · Card(Task) · 正式交付物(Artifact) · 进行中交接(Message)
MCP  ─ agent 访问资源     跨边界读:别的项目文档 · memory · runlog · 运行态(Resource)
OC   ─ 自己那半           ★ 溢出即写下来  +  关单即汇总留长期
```

**精确的线**:*这一单进行中的来回* → A2A;*可寻址、长期、被反复读的* → MCP。
官方分工的原话是 *"A2A is about agents **partnering** on tasks, while MCP is more about agents
**using** capabilities"*,推荐组合是嵌套的 —— agent 之间用 A2A,每个 agent 内部用 MCP 取资源。

### 1.2 `contextId` 就是 WorkItem id

**二者是同一个东西。** 一个 context 描述的就是一个 WorkItem 内的所有事情。
A2A 的 context 边界与 OC 的业务边界天然重合,**不建适配层**。

与 ADR 0081 一致:Context 的最小持久粒度就是 Project × WorkItem。

### 1.3 A2A 为什么装不下长期知识(不是缺口,是明写的非目标)

| 规范事实 | 含义 |
|---|---|
| 指导原则 **Opaque Execution** —— 协作 *"without needing to share their internal thoughts, plans, or tool implementations"* | 长期知识本就不该跨 agent 暴露 |
| 目标明写 *"without needing access to each other's internal state, **memory**, or tools"* | memory 是显式非目标 |
| `contextId` **允许被清理** —— *"implement context expiration or cleanup policies"* | 挂在它下面的东西没有存活保证 |
| **Artifact 无独立身份** —— 全部 operation 中零个 artifact-scoped;无 fetch、无版本 | 无法被独立寻址 |
| Message *"MUST NOT be considered a reliable delivery mechanism for critical information"* | 不能当持久通道 |

→ **把长期知识挂在 `Artifact` 上是误用,不是复用。** 它属于 MCP Resource。

> ⚠️ 待补证(ADR 0085 后果节):所查 spec 页在 Artifact 字段表处截断。上述结论依据的是
> **独立证据**(零个 artifact-scoped operation),不依赖那一节;P2 开工前应补齐核对一次。

## 2. 执行面的边界 —— 为什么还需要 OC 这一层

> **2026-08-11 现状校正:**本节下方对 Hermes DAG 的描述是 ADR 0112 之前的决策证据,
> 不是当前 authority。现在 Card/DAG 在 Storage `work.unit` 中的 Backlog Markdown,
> lease/run event 在 principal-scoped `work.runtime-db`;Hermes 只是可被派工的常驻 Provider Agent。
> “沿 DAG 边的有界交接会溢出为 Context”这个业务结论保留,但承载者已更换。

### 2.1 卡内自足,且是刻意的

Hermes 卡间交接机制完整:parent 完成写 `handoff_summary` → 落 `task_runs` →
子卡 `build_worker_context` 自动注入每个 done parent 的 summary。
Hermes 的原话说明这是设计选择而非能力不足:
*"Each child task body is what a fresh worker will read with **no other context**."*

**结论:卡内不需要文档协助。** 机制细节见 [`../hermes-orchestration-mechanics.md`](../hermes-orchestration-mechanics.md) §3。

### 2.2 四条边界

| 边界 | 带不动什么 |
|---|---|
| 只沿 **DAG 边** | 兄弟卡之间不传 |
| 只带 **done parent** | 未完成的旁支不传 |
| **有界窗口**(近 5 条 role history / 近 30 条评论) | 长链上早期的决定被挤掉 |
| **单 board**(单机 SQLite) | 跨 board / 跨机 / 跨 engine 全不可见 |

### 2.3 补集 = 溢出 = 文档

**文档不是一套平行的分类体系,是上下文在 Hermes 承载能力之外的溢出。**

```
一个 WorkItem = 一个 context
  ├─ 卡内 / 沿 DAG 边 ──────▶ Hermes 自足           零文档
  └─ 溢出 ─────────────────▶ 写下来
       溢出「边」  兄弟卡要共享的取舍
       溢出「界」  超出有界窗口的早期决定
       溢出「人机」要人审的
       溢出「机」  跨 board / engine / 机器  → 投影出一份接手包,连产物都不是
```

> 这一刀解释了为什么 `genres.yaml` 的 `divisions` / `external` / `dir` 是死字段:
> 它们源自 spec-kit / BMAD 的**文档标准本体论**,不是从溢出推导来的。从溢出推,一个都推不出来。

### 2.4 持久度三档(ADR 0086)

**溢出去哪、活多久,是同一个问题。** §2.3 说清了文档为什么存在(卡内装不下的补集),
本节说清它落在哪一档 —— 这曾是 Context 注册表的组织轴。

> ⚠️ **本节已被 ADR 0100 取代**:组织轴从**持久度 tier** 换成**主体 subject**,`tier` 降为
> `(subject, medium)` 的派生值;~~context/core/context-registry.yaml~~(已删) 本身已随 M6 **删除**,
> 声明源改为各域 `domain.yaml` 的 `carriers[]`。下表作为**兼容视图**仍逐条为真
> (迁移期有 13/13 逐条对账门证过),但要改分层请去 [`context-layers.md`](context-layers.md)。

| 档 | 生命 | 归属 | `archive`(全收 · 不可变) | `curated`(精选 · integral) |
|---|---|---|---|---|
| **卡内** | 一条 DAG 链 | **Hermes** | — | — (**零文档**) |
| **单期** `tier 1` | WorkItem 存续期,关单即退役 | OC · **溢出** | `artifact` | `spec` `plan` `report` |
| **长期** `tier 2` | 系统存续(住项目 repo) | OC · **汇总** | `adr` `research` | `design` `product` `runbook` `reference` `semantic` |
| **长期** `tier 3` | 跨任务累积(住脑侧机器) | OC · **汇总** | `runlog` | `memory` |

**两个动词就是两次跃迁**,与 §3.1 的两阶段逐字对应:

```
卡内 ──溢出──▶ tier 1 ──汇总──▶ tier 2 / tier 3
   撞 §2.2 四条边界        关单时一次统一判断(实现 = harvest)
```

**每档内部那一对不是新发明**:`adr`(决策 diff,append-only)↔ `design`(现状 integral)
与 `runlog`(无门槛全收)↔ `memory`(promote-gate 精选)是**同一个模式在两档重复**,
此前用两套词写在两个文件里。`kind` 把它们收成一个词。

**tier 0(瞬时/消息)刻意不入注册表** —— 它是向上投影、真相在别处,
[`concept-hierarchy.md`](concept-hierarchy.md) §2 已经拥有它。方向轴上它在,注册表里它不在。

> ⚠️ **本节不是 `direction` 的恢复。** 旧的 `upward/downward/sideways/inward` 四值是**持久度的
> 错名** —— 它真正在问的是「活多久、给谁编译」;而「给谁」那半已归 `annotations.audience`
> (§5),剩下那半就是本节。字段已删,概念归位。
>
> ★ **两面一协议可从 tier+form 无损复原**:`plane == "work"` ≡ `tier == 1 ∧ form == "doc"`,
> `plane == "knowledge"` ≡ `tier == 2 ∧ form == "doc"`。这是 ADR 0061 规则零改动的机器证明
> (`context/api.py::doc_ids(tier=…)`,`context/ops/validate_registry.py --selftest`
> 常驻断言),不是承诺。注册表删了之后这条仍成立 —— `doc_ids` 今天从 `carriers[]` 派生,
> 断言本身没变。

## 3. 生命周期 —— OC 那半的本体

### 3.1 两阶段(承重)

```
溢出发生 ──▶ 写下来,默认单期产物           ← 不问「这该不该进 ADR」
                     │
单子关闭 ──▶ 汇总:逐条问「这条在 WorkItem 之外还成立、还会被引用吗?」
                     ├─ 是 ─▶ 留长期
                     └─ 否 ─▶ 随单子退役,git 留史
```

**溢出当时不判永久性。** 判永久性是关单时的**一次**统一动作 —— 这卸掉的是真实的心智负担。

留长期的四个去向:决策 → `docs/adr/` · 现状 → `docs/design/` ·
跨项目事实 → memory · 存档无权威 → `docs/research/`。

### 3.2 六步

```
① 开    意图 ─▶ ask(原话/前提/反例)          写下来(人审)
② 分解  spec ─▶ root card body ─▶ 子卡         进 Hermes
③ 跑    卡间沿 DAG 交接                        Hermes 自足,零文档
          └ 撞到 §2.2 四条边界之一 ─▶ 写下来(单期)
④ 收    acceptance + artifact-index            写下来(人审)
⑤ 收单  汇总 ─▶ 留长期 / 退役                  ★ 唯一产生永久物的地方
⑥ 关    context 关闭
```

这条线与 ADR 0061 的 `draft→approved→in-progress→done→integrated` + 积分边收割**完全重合**。
本章只补上它此前缺失的解释:**它跟着 Hermes 的承载边界走。**

> **步①的落点(ADR 0095,2026-08-06 补)**:此前这一步**在本章写着、在 `/do` 里不存在** ——
> WorkItem 元数据只有系统的「理解」(title/objective/success_criteria),人的**原话从未落盘**,
> 于是意图成了系统里唯一一份「被抄了第二遍却连第一份都没有」的真相,漂了也不会有任何东西报错。
> 现在它落 `workitem.ask{verbatim, premises, not_this}`,由 `/ask` 产出、`/do` 落卡时写。
>
> **为什么落 store 而不是 `docs/work/<unit>/spec.md`**:本章说"写下来",没说必须是文件。
> 大脑对项目 repo **只读**(`/workspace:ro`,见 `workitem_service.context_state` 的注释),
> 落文件就得由手侧另跑一次物化,且立刻产生两份可漂移的真相。**落 store = 一份。**
>
> **2026-08-07 再修订(ADR 0098):落点改中心 Memory 空间。**
> 下面这段 0096 的描述里,**`work://` 作为身份**仍然成立;但落点从"手侧
> `~/.oc/work/<user>/…`"改成**中心** `<center>/memory/<project>/<unit>/`,
> 且 `oc-work-bus`、`locations`、`shared_at`/`shared_revision`、"跨机才推"那套
> **整体退役** —— 位置是常量,不是状态。现状见 [`memory-plane.md`](memory-plane.md)。
>
> **2026-08-06 原修订(ADR 0096):过程文件整体迁出项目 repo。** 判据变了 ——
> `spec`/`plan`/`acceptance` 装的是**这件活自身的基本定义**(要做什么/怎么做/什么算做完),
> 建 WorkItem 那一刻已是已知信息,**不是溢出**;真正由溢出驱动的只有 `reports/`。
> 落点改为手侧 `~/.oc/work/<user>/<project>/<wi_id>-<slug>/`,寻址用新 scheme
> **`work://<project>/<wi_id>-<slug>`**;存量 `repo://` 仍合法(106 件一件不迁)。
> 归属理由:WorkItem 是**运行期、归人**,而项目 repo 不按用户切 —— 元数据切、正文不切是自相矛盾。
> 跨机由 **git 当总线**(`oc-work-bus`),**跨机才推、不跨机一个字节都不出本地**,
> 判据从 `execution_policy` × `hands.yaml` **算出来**。索引 `index.yaml` 与 `.gitignore`
> 都是**派生物**,且每条钉住推送当时的 `workitem_revision` —— 跨机最危险的失败是
> 「找到了但是旧的」,没有这个数就会**沉默地**用旧上下文干完一整轮。
>
> 另:**意图是 t=0 的溢出**。§2.3 的溢出是从 §2.2 四条边界反推的(跑起来撞到边界才溢出),
> 因而漏掉了它 —— 意图在任何卡存在之前就已经在 Hermes 承载能力之外,它是第一个溢出物。
> 按「溢出即写下来」它本来就该被写下来,是推导路径让它被漏掉的。

**`docs/work/` 空是设计稳态,不是缺陷** —— 单期产物收割完就退役,它本来就该空。

### 3.3 关单是汇总,不是门

**刻意不做成硬门。** ADR 0062 的立场是判断权在人;硬门实际是在逼 agent 替人判断,
且必然逼出敷衍的 `none`。汇总产出一份清单,人来判。

**汇总的输入源(ADR 0095)**:此前第⑤步没有输入,模型只能重读全部卡。现在读
`workitem.ledger[]` 的 `shifted` 与 `new` 两档 —— 前者是"做到了但代价变了",
后者是"干活中才冒出来的关注点",**恰好就是最可能值得留长期的那两类**。
`met` 不必问(如期发生的事没有增量),`broken` 已经在执行期被 `/next` 处理过了。

### 3.4 A2A 不定义 context 生命周期

A2A 定义了 **Task** 的生命周期(`submitted / working / input-required / completed / failed / …`),
**没有定义 context 的生命周期** —— `contextId` 在 A2A 里只是一个分组 id。

> **§3 这条线是 OC 在 A2A 之上必须自己有的那一半,也是本 canon 的全部本体。**

## 4. 读法:本地文件 vs MCP Resource

```
资源在这只手本地吗?
 ├─ 在  → 直接读文件。git 已经把它送到了,MCP 是多余的一跳
 └─ 不在 → MCP Resource
```

**git 解决「复制到本地」,MCP 解决「不该或不能复制到本地」。** 四种不该复制的:

| | 例子 |
|---|---|
| 权限要收窄 | partner 只能看 public project —— 文件系统只有全有或全无 |
| 快变,复制即过期 | board / card / run 状态 |
| 不属于这只手 | 别的项目的文档(手根本没 checkout) |
| 不在任何项目里 | Storage `memory.global`、principal Desk 与受控 runlog(住核心机) |

**手正在干活那个项目**的知识面与工作文档:**直接读文件,跨机也不走 MCP**(git pull 就有)。
跨边界读的真实用户是**座舱 / Bot / 跨项目的手**。

**fail-closed 不变**(ADR 0078):未声明的 scheme · 声明了但未实现的 · 调用方看不见的对象,
三者返回**同一个** `not_found`,不泄漏存在性。
⚠️ 但**读门本身取不到 ≠ 对象不存在** —— 那是部署故障,必须响亮报错,不得退化成「全都 not_found」。

## 5. 协议映射(不自造的清单)

| OC 需要的 | 现成的 |
|---|---|
| WorkItem | A2A `contextId` |
| Backlog Card | A2A `Task` |
| 正式交付物 | A2A `Artifact` |
| 进行中的交接 | A2A `Message` + `parts` |
| 跨边界读正文 | MCP `Resource` + `resources/read` |
| `repo://` `memory://` `runlog://` | MCP **custom URI scheme**(规范明确允许 —— **不是自造**) |
| 文种定位 | MCP **Resource Template**(`uriTemplate`, RFC 6570) |
| **人 vs agent 两个接收者** | MCP `annotations.audience: ["user" \| "assistant"]` |
| 跨时间判新鲜度 | MCP `annotations.lastModified` |
| 重要性提示(**不中央排序**) | MCP `annotations.priority` —— 排序权在接收方,贴合 ADR 0062 |
| 可发现性 / 订阅 / 缓存 | `resources/list` · `notifications/resources/updated` · `ttlMs`/`cacheScope` |
| **上下文活多久(持久度档)** | ❗**OC 自有** —— A2A 与 MCP 都不管。A2A `contextId` 明写*允许被清理*(§1.3),MCP Resource 没有生命周期概念。这是本表里**唯一**正当留在 OC 侧的新词汇(§2.4) |

> **本表是本章最承重的一节。** 任何「给 context 加一个新字段」的提案,先回到这张表确认它不在其中。

## 6. 三层分离(ADR 0069,不变)

| 层 | 内容 | 住哪 |
|---|---|---|
| **声明** 人写、可 review、单向下行 | 文种 label · schema · 模板 · CI 模板 · validator | `context/` |
| **运行态** 机器写、实时 | MCP Resources 服务端 · WorkItem Store · Card/DAG/Run | `brain-mcp/` + Storage `work.unit` / `work.runtime-db` |
| **物化** 每项目一份、可弃、可重建 | 各项目 `docs/{design,adr,work,product,research}/` · 手侧 context cache | 项目 repo 或手侧本地位 |

**`context/` 里一份实例文档都不装。**

## 7. 与 `idp-standards-layer.md` 的边界(两个 canon,别读串)

| 你想知道 | 读哪一章 | canon |
|---|---|---|
| context 的**生命周期**、什么时候必须写下来、关单怎么收、传/读归谁 | **本章** | `context` |
| **records 内部**:文种规则、生命周期状态机、canon 仲裁、单写者、分发与 install 机制 | [`idp-standards-layer.md`](idp-standards-layer.md) §3 / §10 / §11 | `doc-standard` |

**冲突时**:凡涉及「生命周期 / 溢出 / 收单 / 协议归属」以**本章**为准;
凡涉及「records 文种规则 / 分发机制」以 `idp-standards-layer.md` 为准。两章都不得声称拥有对方那一半。

> 那些 §3/§10/§11 的章节号被 schema 描述、6 个 `write-*` skill 与若干 **append-only 的 ADR 正文**引用着 ——
> 搬 = 成批锚点失效,而 ADR 那部分**改不了**。故取:**物理不动,逻辑归属由本章声明。**

## 关键不变量 / 边界

- **OC 那半只有两个动词**:溢出即写下来、关单即汇总留长期。**凡 A2A 或 MCP 已有的,一律不自造**(§5)。
- **`contextId` = WorkItem id**;不建适配层。
- **文档 = Hermes 承载能力之外的溢出**,不是平行的文档治理分类。
- **持久度三档是唯一组织轴**(§2.4):卡内 / 单期 / 长期,每档分 archive 与 curated;
  `direction`(方向)是它的错名,已删 —— 「给谁」那半归 `annotations.audience`。
- **tier 0 刻意不入注册表**;加它必须先改 schema(出生控制)。
- **溢出时默认单期,不判永久性**;永久物只在关单汇总时产生。
- **关单是汇总不是门**(ADR 0062:判断权在人;无中央 salience / 打分 / 排序)。
- **不是所有资源都走 MCP**:判准是「在不在这只手本地」。
- **Context 是横切面不是海拔**:不新增第六域,不新增 Cockpit 第六频道(ADR 0080 ①,不变)。
- **`context/` 只装声明**,实例留项目、运行态留 brain-mcp(ADR 0069)。
- **records 的规则零改动**;分类只改表达形式(→label),不改任何规则(ADR 0080 ③)。
- **项目侧 runtime 路径与文件名不改名**(ADR 0049 D1)。
- **fail-closed 不变**(ADR 0078);读门取不到必须响亮报错。

---
*维护:Context 有新取舍就**就地更新本章 + 刷 `last_reconciled`**;实施进度在 brief 就地勾。*
