# Context —— 生命周期与协议归位(定稿)+ 实施计划

> **状态**:设计定稿,待创始人过目后开 ADR。**尚未动一行代码。**
>
> **本文负责什么**:`context/` 模块的重新定位与落法。架构不变量在 P0 落地后由重写的
> [`docs/design/2-interfaces/context.md`](../design/context-plane.md)(`canon: context`)持有。**冲突时 canonical 优先。**
>
> **一条纪律贯穿全文**:OC 自己那半**必须保持小**。凡 A2A 或 MCP 已有的,一律不自造。

---

## 0. 一句话

`context/` 此前是一张「上下文住哪」的仓储台账。它真正的本体是:
**一个 WorkItem 从开到关的生命周期,加上每一步「什么必须写下来、关单时什么该留下来」的规则。**
其余全是 A2A(怎么传)和 MCP(怎么读)的活。

---

## 1. 三层归属(这是全部)

```
A2A  ─ agent 之间协作     WorkItem(contextId) · Card(Task) · 交付物(Artifact) · 进行中交接(Message)
MCP  ─ agent 访问资源     跨边界读:别的项目文档 · memory · runlog · 运行态
OC   ─ 自己那半           ★ 溢出即写下来  +  关单即汇总留长期
```

**`contextId` 就是 WorkItem id,二者是一回事。** 一个 context 描述的就是一个 WorkItem 内的所有事情。
A2A 的 context 边界与 OC 的业务边界天然重合,**不需要适配层**。

---

## 2. 边界:四方各管什么

### 2.1 Hermes 管卡内,且它是自足的

现行契约见 `docs/design/20-modules/work.md`：卡间交接由 WorkPlan/Execution 的显式边与事件承载 ——
parent 完成写 `handoff_summary` → 落 `task_runs` → 子卡 `build_worker_context` 第 4 段自动注入。
Hermes 的原话说明这是刻意的:*"Each child task body is what a fresh worker will read with **no other context**."*

**结论:卡间不需要文档协助。** 但它有四条边界:

| 边界 | 带不动什么 |
|---|---|
| 只沿 **DAG 边** | 兄弟卡之间不传 |
| 只带 **done parent** | 未完成的旁支不传 |
| **有界**(近 5 条 role history / 近 30 条评论) | 长链上早期的决定被挤掉 |
| **一个 board**(单机 SQLite) | 跨 board / 跨机 / 跨 engine 全不可见 |

### 2.2 这四条边界的补集,就是「必须写下来」

**文档不是一个平行分类,是上下文在 Hermes 承载能力之外的溢出。**

```
一个 WorkItem = 一个 context
  ├─ 卡内 / 沿 DAG 边 ──────▶ Hermes 自足        零文档
  └─ 溢出 ─────────────────▶ 写下来
       溢出「边」  兄弟卡要共享的取舍
       溢出「界」  超出有界窗口的早期决定
       溢出「人机」要人审的
       溢出「机」  跨 board / engine / 机器      → 接手包(投影,连产物都不是)
```

> 这一刀顺带解释了 `genres.yaml` 里 `divisions`/`external`/`dir` 为什么全是死字段:
> 它们是从 spec-kit / BMAD **抄**来的,不是从溢出推导来的。从溢出推,一个都推不出来。

### 2.3 A2A 为什么装不下「长期知识」

不是没定义,是**明写的非目标**(A2A spec 实查):

- 设计原则 **Opaque Execution** —— 协作 "without needing to share their internal thoughts, plans, or tool implementations"
- 明确目标 —— 交换信息 "without needing access to each other's internal state, **memory**, or tools"
- `contextId` **可被清理** —— 规范允许 agent "implement context expiration or cleanup policies"
- **Artifact 无独立身份** —— 11 个 operation 里没有一个是 artifact-scoped;无 fetch、无版本;`ListTasks` 默认 `includeArtifacts: false`
- Message 明确不可靠 —— "MUST NOT be considered a reliable delivery mechanism for critical information"

**把长期知识挂在 Artifact 上 = 挂在一个规范允许被清理、且无法独立寻址的对象上。** 那是误用,不是复用。

> 标注:所查 spec 页在 §4.1.7(Artifact 字段表)、§4.4、§4.6、附录 B 处截断。
> Artifact 完整字段表未取到;但"零个 artifact-scoped operation"是独立证据,不依赖那几节。

### 2.4 官方分工:agent(A2A) vs 工具与资源(MCP)

> "A2A is about agents **partnering** on tasks, while MCP is more about agents **using** capabilities."
> 推荐组合是嵌套的:"...primarily use A2A to communicate with other agents... Each individual agent
> internally uses MCP to interact with its specific tools and **resources**."

精确的线:**这一单进行中的来回** → A2A;**可寻址、长期、被反复读的** → MCP。

### 2.5 但不是所有资源都走 MCP —— 判准是「在不在这只手本地」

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
| 不在任何项目里 | `hermes-home/` 的 memory、runlog(住脑侧机器) |

**手正在干活的那个项目**的知识面与工作文档:**直接读文件,不走 MCP。跨机也不走 —— git pull 就有。**
`repo://` 的真实用户是**座舱 / Bot / 跨项目的手**。

---

## 3. OC 那半:两个动词

### 3.1 写下来(溢出) —— 对现有机制的补充,不是新协议

触发 = §2.2 的四种。动作 = 在 WorkItem context 目录写一份文档。
**默认全是单期产物。溢出当时不问"这该不该进 ADR"。**

需要的东西**全部已有**:`docs/work/<workitem-id>-<slug>/` 布局 + work-doc frontmatter + 模板。
唯一要补的是**让它真的被物化**。~~`create-workitem-context.py` 现在零 Python 调用方~~
→ **2026-08-06 已补**:调用方是**手**,挂在 `/do` 第 9 步(见 §7 ① 的更正)。

### 3.2 留下来(收单) —— 一次汇总,不是门

关单时产出**一份汇总**:这单产生了什么 + 哪些留长期。逐条问一个问题:

> **这条结论在这个 WorkItem 之外还成立、还会被引用吗?**

- **是** → 留长期:决策→`docs/adr/` · 现状→`docs/design/` · 跨项目事实→`memory` · 存档无权威→`docs/research/`
- **否** → 随单子退役,git 留史

**刻意不做成硬门。** ADR 0062 的立场是判断权在人;硬门实际是在逼 agent 替人判断,还会逼出敷衍的 `none`。

> **两阶段的好处**:写的时候不用想永久性,只管溢出就写;**判永久性是关单时的一次统一动作**,
> 不是写作时的每次决策。这卸掉的是真实的心智负担。

### 3.3 于是 `docs/work/` 空是对的

单期产物收割完就退役 —— 它**本来就该空**。
git 确认两个单元 2026-07-04 同日建同日退,commit 写明"退役(integrated→删除,历史在 git)"。
**那不是没人用,是生命周期跑完了一整圈。**(诚实:跑通一次 ≠ 在用,此后无新单元。)

### 3.4 完整生命周期

```
① 开    意图 ─▶ spec                          写下来(人审)
② 分解  spec ─▶ root card body ─▶ 子卡         进 Hermes
③ 跑    卡间沿 DAG 交接                        Hermes 自足,零文档
          └ 撞到四条边界之一 ─▶ 写下来(单期)
④ 收    acceptance + artifact-index            写下来(人审)
⑤ 收单  汇总 ─▶ 留长期 / 退役                  ★ 唯一产生永久物的地方
⑥ 关    context 关闭
```

这条线与 ADR 0061 的 `draft→approved→in-progress→done→integrated` + 积分边收割**完全重合**。
已有的生命周期是对的 —— 只是从来没人说清它**为什么**是这样。现在说清了:**它跟着 Hermes 的承载边界走。**

**补一条边界写进正典**:A2A 定义了 **Task** 的生命周期,**没有定义 context 的生命周期**
(`contextId` 在 A2A 里只是分组 id)。**context 生命周期是 OC 自己的那半** —— 也就是上面这条线。

---

## 4. 协议映射:不造轮子的证据

| OC 需要的 | 现成的 | 结论 |
|---|---|---|
| WorkItem | A2A **`contextId`** | 一回事 |
| Hermes Card | A2A **`Task`** | 直接映射 |
| 正式交付物 | A2A **`Artifact`** | 名字都一样 |
| 进行中的交接 | A2A **`Message` + `parts`** | |
| 跨边界读正文 | MCP **`Resource`** + `resources/read` | |
| `repo://` `memory://` `runlog://` | MCP **custom URI scheme** | 规范原话"free to use additional, custom URI schemes" —— **不是自造** |
| 文种(9 类) | MCP **Resource Template**(`uriTemplate`, RFC6570) | 9 个文种 = 9 个 template |
| **人 vs agent 两个接收者** | MCP **`annotations.audience: ["user"\|"assistant"]`** | **原生字段** |
| 跨时间判新鲜度 | MCP **`annotations.lastModified`** | **原生字段** |
| 重要性提示(不中央排序) | MCP **`annotations.priority` 0.0–1.0** | 原生,且**排序权在接收方** —— 比自造方案更贴 ADR 0062 |
| 可发现性 / 订阅 / 缓存 | `resources/list` · `notifications/resources/updated` · `ttlMs`/`cacheScope` | 白送 |

---

## 5. 具体要改什么

### 5.1 ★ `context_read` 从 MCP **Tool** 改成 MCP **Resources**

**这是整轮 review 最值钱的一条:不是缺功能,是用错原语,所以功能得自己造。**

用 tool 干资源读取,白丢了:`resources/list` 的可发现性、三个 `annotations`、Resource Template、
订阅通知、client 侧缓存协商。而 brain-mcp **本来就是一个 MCP server** —— 实现
`resources/list` + `resources/read` 不需要新组件。

⚠️ **唯一有真实运行时风险的一期**:Resources 的授权模型与 tool allowlist 不是一回事,
`gate/persona.py` 的门要重新对。单独隔一期,不与别的改动混提交。

### 5.2 手补上「跨边界读」

自我纠正:v1 说的"装反了"有一半错。`context_read` 给座舱是**对的** —— 座舱不在任何项目本地,
必须远程读一切。真正的缺口窄得多:**手拿不到跨边界读**(读别的项目、读脑侧 memory)。
不是"手没有编译器"(卡内 Hermes 已给),也不是"手读不到文档"(本地文件就能读)。

### 5.3 激活三条已有骨架(全是"骨架在、肉没有")

| 骨架 | 现状 | 激活成 |
|---|---|---|
| `harvest`(work-doc.schema.json:56-61) | done/integrated 时**必填**,但**只查存在不查值**(`validate-adr.py:469`) | 关单汇总的载体;词表 `adr\|design\|memory\|research\|none` 变闭集 |
| `report_kind`(work-doc.schema.json:52-55) | 自由字符串、**全仓零消费** | 加 enum。否则"验收结论"与 qa/review/handoff **同型,机器分不开** |
| `dir`(genres.yaml:74,82,90) | **零读者**,且三个工作面文种**全部错一级**(声明 `docs/work/<unit>`,实际写 `<unit>/context/`) | 它其实是 **uriTemplate 的一半**,该活过来 |

### 5.4 文种 → label

复用 `workitem/core/labels.yaml` **已被消费**的 dimension 机制(`closed` + `values` + `max_items`),
把 9 个文种降为一个 closed dimension。**零新机制。**

连带:`owner` 从文种上拿掉 —— 方向是反的。溢出是**在某一步、由某个 role 产生的**,写的人就是产生溢出的人。
`divisions` / `external` 直接消失(分类不再负责物化)。

> ⚠️ 这会动到 `team/materialize/model/validate_roster.py:311-320` 那条"owner 必须绑 write-* skill"
> 的跨注册表检查。**保留其精神**(角色要有对应写作能力),改为按 role 而非按文种绑。

### 5.5 ref 语法收进声明侧

现全仓**三套 ref 语法权威**在漂:`workitem/api.py:21-22`(正式,有 builder+parser)·
`context_reader.py:30-33`(私有正则)· `records_tools.py:22`(宽松)。
且 `context_reader.py:31` 与 `workitem/api.py:21` 是**同一正则的两份拷贝**。

改 Resource Template 后这个问题自然消解 —— template 就是声明侧的语法。
**完成判准(可执行)**:`grep -rn "://" brain-mcp/native/context/` 除调 `context_api()` 外不应再出现 scheme 字面量。

### 5.6 正典

- 重写 `docs/design/2-interfaces/context.md`(canon 值 `context` 不变,内容换成三层归属 + 生命周期)

> **本轮刻意不解决的两件事**(诊断过程中查实,但不属于本 ADR 的决定范围):
>
> 1. **使命无人拥有** —— 「两个接收者、两种分辨率」只活在 `CLAUDE.md:15-31`,而
>    `concept-hierarchy.md:42` 明文把使命排除在声明层外(*"使命在 CLAUDE.md,**不在本仓声明层里**"*),
>    所以没有任何 canon 拥有它。**新的 context 正典也不认领** —— 它管生命周期与溢出,
>    而「两种分辨率」在新设计里落到 MCP `annotations.audience`,不是本域本体。
>    这需要单独一次归属决定(候选:`concept-hierarchy`,或新开一个)。
> 2. **「编译器」一词全仓零消歧** —— 两个完全无关的意思(上下文编译器 / 物化编译器)在 6+ 个 canon 里混用。
>    新设计已弃用这个词,故不再是 context 域的问题;但它仍是全仓的术语债。

---

## 6. 明确不做

- **不做**中央 salience / 打分 / 排序(ADR 0062:判断权在人)。MCP `annotations.priority` 只给提示,排序权在接收方
- **不做**收割硬门(§3.2)
- **不做**新命令(ADR 0084:`/brain` 是最后一个)、不做第六域、不做座舱第六频道
- **不动** records 文档标准的规则(schema/validator/CI/模板);只改分类的**表达形式**(→label)与**死字段**
- **不动**项目侧 runtime 路径与文件名(ADR 0049 D1)
- **不改** ADR 正文(append-only);术语迁移表写进新 ADR
- **不建**第二类(跨 authority 的真 A2A 委派)—— ADR 0081 说等真需求
- **不碰** Semantic Catalog 权限模型(`docs/TODO.md:29-42` 立场令:不凭直觉降级安全边界)

---

## 7. 分期与实施记录

| 期 | 做什么 | 状态 |
|---|---|---|
| **P0** | 正典重写 + 新 ADR 0085(含逐条处置 0080) | ✅ |
| **P1** | 激活三条骨架(`harvest` 闭集 / `report_kind` enum / `dir` 修正)+ 文种降 label | ✅ |
| **P2** | `context_read` → MCP Resources(模板 · annotations · 注册壳) | ✅ 代码落地;⚠️ 见下 |
| **P3** | WorkItem 共享 Context 物化检测 | ✅ **改了做法**,见下 |
| **P4** | 关单汇总(软) | ✅ |

### 实施中被现实推翻的两处(记在这里,别再按原计划推理)

**① P3 原计划「`create-workitem-context.py` 接上真调用方」—— ~~结构上做不到~~。**

> ⚠️ **2026-08-06 更正(ADR 0095 后续):这条结论的范围推过头了,现已推翻。**
> 下面的论据只证明了 **brain-mcp 不能在 Python 里调本脚本**,没有证明**没有调用方** ——
> 漏掉的那个显然的调用方是**手**:`/do` 就跑在手上,手有 Bash、对 repo 有完整写权。
> (旁证:`team/core/skills/write-spec.md` 第 2 步逐字就是这条命令 —— 手侧调用方一直存在,
> 只是被写进了一个没人触发的 skill,而不是 `/do` 的流程里。)
> **现在**:`/do` 落卡后直接跑它,并用 `workitem_get` 的 JSON 生成 `OC:GEN` 块;
> `context_state()` 保留,它从"唯一的补偿措施"降为"物化失败时的可见性兜底"。
> 见 `team/core/commands/do.md` 第 9 步与 `context/context-ops/create-workitem-context.py` 头注。

原论据(对 brain 侧成立,保留):
`docker-compose.yml` 把手的工作区以 **`/workspace:ro`** 挂进 brain-mcp:**大脑对项目 repo 只读**。
所以那个脚本不是「忘了接调用方」,是物化只能发生在有写权的一侧(手)。把挂载改成 RW = 大脑能改
任何项目的代码,为省一次脚本调用换这个不划算。
→ 实际做的是 **`WorkItemService.context_state()`**:解引用 `context.root_ref`(**此前从未被任何代码
解引用**)、按 `genres.yaml` 的 `dir`(P1 修正后才可用)判断 spec/plan/acceptance 齐不齐,把缺口**变可见**。
派生读模型,不存储、不回写,与 `execution()` 同构。

**② P3 原计划「手补跨边界读」—— 未做,需要自己的 ADR。**
ADR 0085 ⑥ 决定的是**读往哪走**(本地文件 vs MCP),不是**给手发新工具**。给 `HAND_SURFACE` 加能力
是安全边界决定(ADR 0011 失明 / 0048 严格度随自治度),ADR 0084 已立下规矩:**要有原则性判据,
且不变式必须被替换而不是删掉**。判据已想清可直接用 —— 沿 **ADR 0041 先例(只读咨询不在执行路径上)**,
给手一个收窄的 Resources 面(`repo://` + `artifact://`,**不含 `memory://global`**),
并保留 `_visibility` 的 fail-closed 收窄(非授权 principal → partner → 只见 public 项目)。
**不在实施单里顺手改安全边界。**

### P2 的未验证面(部署前必做)

`mcp` 包不在 Windows 开发机上,`brain-mcp/intent/serve/context_resources_api.py` 是全流程
**唯一无法本地验证**的一层。故:逻辑全在 `native/context/context_resources.py`(纯 Python,已全测),
注册壳薄到出错即 import/attribute 级响亮失败,且 `register()` 做能力探测 ——
FastMCP 若无 `.resource` 原语则**响亮抛**,只留一个**显式** opt-out(`OC_MCP_ALLOW_NO_RESOURCES=1`),
缺席永远是刻意动作而不是沉默。

**核心机部署前必须冒烟一次**:起 brain-mcp → `resources/templates/list` 应见 5 个模板 →
`resources/read` 取一份 `repo://` 文档 → 确认 `context://index` 可读。

`context_read`(Tool)**保留一个过渡期**,因为它的签名是 Panel 的契约;部署顺序恒为 core 先、
Cockpit 后,Panel 迁完再删。

---

## 8. v1 作废了什么,为什么(存档,防止重犯)

| v1 提出的 | 作废原因 |
|---|---|
| `receivers.yaml` + `must_carry` + `budget.unit/ceiling` | **自造协议**。MCP `annotations` 的 audience/priority/lastModified 全都有 |
| 「给手造编译器」整期 | **边界划错**。卡内 Hermes 已给(`build_worker_context`) |
| 「装反了」的诊断 | **一半错**。`context_read` 给座舱是对的;真缺口只是"手拿不到跨边界读" |
| 把 `docs/handoff/` 当交接协议蓝本 | 那是 CC↔Codex 特定跨机线的运维约定,**最多一个 devops skill** |
| 「地板/天花板」机制 | 降级为设计原则。`annotations.priority` 已给出更轻且排序权在接收方的形态 |

**共同根因:从注册表往上推,而不是从需求往下切;自造词汇,而不是先查协议有没有。**

---

*维护:设计取舍有变 → 改 P0 落地的 `docs/design/2-interfaces/context.md`,不改本文;本文只就地勾进度。*
