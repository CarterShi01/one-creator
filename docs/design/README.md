---
doc: design-index
title: "OC 设计文档体系 — 当前状态单一真相源 + ADR↔章节 provenance 机制"
adrs: ["0022", "0023", "0026", "0027", "0028", "0030"]
last_reconciled: "2026-06-18"
---

# OC 设计文档(`docs/design/`)

> **这里是 OC 当前状态的单一真相源。** 想知道"系统现在怎么设计的" → 读这里,**不用读 21 篇 ADR**。
> 由 ADR-0022 确立(机制见下)。
>
> **OC 是什么(一句话)**:一人公司的 AI 操作系统 —— 一层薄 glue,把**可移植的脑**(Hermes:记忆/super-team/看板/自进化)、**可换的兵团之手**(CC·Codex·浏览器·电脑用,跨机)、和它们之间的**原生 kanban 管道**缝成一个能复利放大、永不锁死的系统;**能借就借、只缝不造**。完整定义见 [`system-model.md`](system-model.md)。

## 四层真相(别混)

| 工件 | 是什么 | 生命周期 | 回答 | 类比 |
|---|---|---|---|---|
| **代码** | 行为的地面真相 | 持续 | 系统**实际**怎么跑 | 运行态 |
| **设计文档**(本目录) | 当前状态的**精选整合** | 持续编辑、永远最新 | 系统**现在**怎么设计的(+为什么) | `git` 工作树 HEAD |
| **ADR**(`docs/adr/`) | 一次决策的**不可变增量** | append-only,定稿不改(只 supersede) | **当时**为什么这么决定 | `git log` |
| **调研档**(`docs/research/`) | 深度背景:调研快照 + 设计深挖 | 归档、加 banner、**无权威性** | **怎么调研出来的 / 更深论证** | 旧分支/草稿 |

**ADR 是 diff,设计文档是积分(HEAD)。** ADR 喂设计文档、**不生成**它——一堆决策增量(含被 supersede 的)拼不出连贯的当前状态,所以设计文档**人工精选维护**,机制只保证"纪律 + 一致性",不是生成器。

**第四层 = 调研档(ADR-0027)。** 一次性调研/设计快照既非现状也非决策,若散在 `docs/` 顶层会**锚定**思考。纪律:它们住 [`../research/`](../research/) + 顶部 banner + **不当 live 约束**;现状只在本目录。区别于"活参考"(仍在 shop 的菜单 / 仍成立的机制规范,留 `docs/` 顶层带「活参考」头,如 `team-references` / `hermes-orchestration-mechanics`)—— 活参考是工具,调研档是历史。

> **机器守(ADR-0028)**:调研档的去锚定不再靠人记得——`validate-adr.py` + CI 强制每篇调研档正文首部带去锚定 banner(`⚠️ 历史调研档` / `📐 设计深挖`),漏贴即红;调研档是 `adr/` 记录标准的**第三个被校验的工件类型**(present 时才校验,不预铺空目录)。三类工件(design 现状 / ADR 决策 / research 调研)现在一致由同一道 validator + CI 守同一条铁律:**现状只在 `docs/design/`**。

## 章节(chapters)

| 文件 | 内容 | 主 ADR |
|---|---|---|
| [`system-model.md`](system-model.md) | **总览**:一页心智模型 + 章节地图 | 0009 · 0016 |
| [`capability-map.md`](capability-map.md) | **能力镜头**:能力面(★感知/★组队)· 能力→落点 · 复利/灵活/成本三轴 · 成熟度快照 | 0009 · 0016 · 0021 · 0034 · 0044 · 0050 |
| [`execution-model.md`](execution-model.md) | 两运行模式 · 2.a 内部 worker · 2.b bridge · source-agnostic 后端 · 取消 | 0009 · 0010 |
| [`card-sources.md`](card-sources.md) | 卡 4 源头 · ②借 CC 大脑拆卡 · ①↔②等价性 · profile/project 两维对齐 | 0020(superseded) · 0019 · 0004 |
| [`control-plane.md`](control-plane.md) | persona 两实例 · plan_commit 单写者 · 五条铁律 · 已移除的 HITL/think_tools | 0011 · 0008 · 0009 · 0020(superseded) |
| [`learning-loop.md`](learning-loop.md) | reflux v2 · 记忆/skill 分层 · 诚实边界 | 0021 · 0005 |
| [`workflow.md`](workflow.md) | 声明式确定性卡源 · FK roster · 骑 kanban · cron 触发 · webui 即 UI · 选型(不上 n8n) | 0019 · 0031 |
| [`interaction-alignment.md`](interaction-alignment.md) | 手↔Hermes 三处一致 · /team /work /learn 假肢 · OC=文件夹属性 · brain-mcp 薄复用不变量 · **含待落地清单** | 0011 · 0013 · 0020 · 0021 · 0004 |
| [`platform-projection.md`](platform-projection.md) | 多手平台投影**机制** · L2 引擎抽象 open-closed · 加一只手的代价 · 命令/hook 物化 adapter · brain-mcp 零改动红线 | 0007 · 0011 · 0013 · 0016 · 0029 |
| [`l2-platforms.md`](l2-platforms.md) | L2 平台**特性/约束**(独立 LLM loop · profile×project 两轴 · 可移植性矩阵)—— 与 platform-projection 互补(它讲机制,本章讲平台本身) | 0024 · 0009 |
| [`team-paradigm.md`](team-paradigm.md) | **team 精简范式**:5 正交轴(provider=属性非轴)· 资源标准件/个性化 · 物化↔反向投射同表 · labels/axes/kind 三轴系(kind 非 label · 硬轴显式不继承)· slash=糖实质=MCP+skill · does→description · 决议清单 | 0034 · 0036 · 0024 · 0044 |
| [`team-paradigm-execution-plan.md`](team-paradigm-execution-plan.md) | **精简范式落地计划**:P1-P8 分阶段(依赖有序·可独立验收/回滚)· 排序三原则 · 全局反杂质红线 · 明确不做清单 · 分支/PR 编排 · 拟出 ADR 0045/0046 | 0034 · 0036 · 0024 |
| [`resource-model.md`](resource-model.md) | **资源模型(单一真相源)**:底座/资源/profile 三层 · 资源两族(内容件含·服务件指针)· profile=自包含分发单元 · gateway per-profile 工具收窄 · 两使用模式(A严/B松)· squad↔roster 边界 · P6 上匝道 | 0047 · 0048 · 0044 |
| [`team-layout.md`](team-layout.md) | **team/ 顶层目录设计**:一源(core)+ 确定性编译器(materialize:resolve→check→assemble→render→install)+ team-builder 治理工具箱(team-ops)+ 验证(eval)· team↔brain-mcp 边界 · 完整文件映射 · 高层迁移波次 | 0016 · 0034 · 0036 · 0047 · 0048 · 0021 · 0039 |
| [`team-layout-execution-plan.md`](team-layout-execution-plan.md) | **team/ 重组执行落地计划**:per-file 迁移 + 引用依赖图(什么会断)+ 共享库 shim 三步 + 9 波逐步(文件/改行/CI/验收/回滚)· 基线 master f1d8a41 | 0016 · 0034 · 0036 · 0021 · 0039 |
| [`resource-model-execution-plan.md`](resource-model-execution-plan.md) | **资源模型落地计划**:E1-E6(routing 守门/squad 语义/gateway 收窄/Mode-A 供给/不变式/base profile)· 反杂质红线 · 明确不做 | 0047 · 0048 |
| [`resource-kind-convergence-execution-plan.md`](resource-kind-convergence-execution-plan.md) | **资源 kind 收敛落地**:删 toolset(引擎默认全开)· OC 系统能力=mcp+tags:system · 拆卡是实例级(profile 零配)· per-file + 空 toolsets 省略 key 陷阱 | 0047 · 0048 · 0036 · 0034 |
| [`capability-materialization.md`](capability-materialization.md) | **能力 kind 与物化诊断**:三类资源(可投影/手特化/peer)· cc-plugin 正名 · (kind×hand) 物化器现状缺口与根因 | 0024 · 0036 · 0038 · 0039 |
| [`onboarding.md`](onboarding.md) | **接入/初始化**:oc-init 两动词(接入 + --refresh)· 锚驱动隔离(没锚=硬静默零污染)· 机器前置惰性确保 · 当前软隔离的差距(目标态设计) | 0039 · 0038 · 0007 |
| [`info-interaction.md`](info-interaction.md) | **外部信息交互·总览**:A/B双线 · 种类×方向 · L1/L2/L3 + N×M→N+M · 三角色目录 · 章节地图 | 0044 |
| [`info-interaction-inbound.md`](info-interaction-inbound.md) | **A线入站**:原生 adapter(整环原生)· per-profile 网关 · 总线单写者 · 连接器(原生/LangBot/RSSHub)· 白名单 · 回原群 | 0044 |
| [`info-interaction-gateway.md`](info-interaction-gateway.md) | **B线工具枢纽**:三客户端共指一端点 · L1不变/L2可逆 · agentgateway选型(vs ContextForge)· 扁平+前缀 · 全链路测试 | 0044 |
| [`info-interaction-officer.md`](info-interaction-officer.md) | **信息交互官**:charter · 四步职责 · 门(对外经脑/7硬门)· 物化 + active profile 绑定 | 0044 |
| [`content-intel.md`](content-intel.md) | **内容情报流水线**:原始case · extract.py(VLM/文章/抖音/转写)· oc-content-intel · 三入口 · 视频走@元宝豆包粘贴 | 0044 |
| [`idp-standards-layer.md`](idp-standards-layer.md) | **IDP 标准层**:装 vs 跑分层(IDP⊊OS)· `adr/`→`records/` 正名 · 记录四类(product 根/design/adr/research)· skill/契约/review 三分 · 分发(vendor→reference)· **含决策清单 D1–D7 + 分阶段实施计划** | 0049 |

> 待建章节:deploy/触达(ADR 0018)。

## 机制:ADR 怎么指导设计文档更新(ADR-0022)

**双向 provenance 链路 + 一条 CI 不变量:**

1. **ADR frontmatter** 加 `design_refs: [<章节文件名 stem>]` —— 这篇 ADR 改了哪些设计章节(如 `design_refs: ["system-model"]`)。
2. **设计章节 frontmatter** 加 `adrs: [<adr-id>]` —— 这章由哪些 ADR 塑造(如 `adrs: ["0020", "0021"]`)。
3. **CI 双向校验**(`validate-adr.py`,复用 supersede 链同款不变式范式):
   - 正向:每篇 **`accepted`** ADR 的 `design_refs` 指向的章节**必须存在**,且该章节 `adrs` **必须回指这篇 ADR**。→ accept 一篇 ADR 却没更新对应章节 = **CI 红**(这就是"ADR 强制驱动设计文档更新")。
   - 反向:每个章节 `adrs` 里的 id **必须是真 ADR**(防 provenance 笔误)。

**纪律(写进 ADR-0022)**:一篇 ADR 进 `accepted` 的那个 PR,**必须同时更新它 `design_refs` 的章节**;`design_refs` 对存量 ADR 可选(不强制回填 21 篇),对新 accepted ADR 是约定。

### 设计文档 = 记录标准的第一类半边(ADR-0026)

设计文档不只是 ADR provenance 的"另一端",它和 ADR 是**一对、同一标准管**(`adr/`:决策 diff + 设计 integral):

- **schema**:章节 frontmatter 合 `idp-standards/records/schema/design-doc.schema.json`(`doc` ∈ {design, design-index}、`title`、`adrs`、`last_reconciled`);`validate-adr.py` 强制(CI 守)。`design-index` 仅本 README 用,普通章节用 `design`。
- **install**:`install-records.sh <project>` **同时 scaffold** `docs/design/`(本体系索引种子 + `design-chapter-template.md` 章节模板)和 `docs/adr/`——装一次两半齐备。
- **不生成**:设计索引/章节**人工精选维护**(integral 拼不出);机制只保证 schema + 双向 provenance + 漂移纪律(`last_reconciled`)。ADR 索引/横幅才由 `gen-adr-index.py` 生成。

## 不要混:决策 / 当前状态 / 学习 / 记忆(四工件定位)

OC 里几个东西都碰"项目知识",看似重叠,定位其实正交。判据靠**两条轴:受众(人 vs 大脑)+ 内容性质(审慎决策 vs 涌现学习)**。

| 工件 | 受众 | 内容 | 生命周期 | 住哪 |
|---|---|---|---|---|
| **ADR**(`docs/adr/`) | **人** | **审慎的架构决策**(有选项+取舍+论证) | 不可变、append-only(supersede) | 项目 repo(随代码) |
| **设计文档**(本目录) | **人** | **当前状态**(系统现在怎么设计的) | 可变、永远最新(HEAD) | 项目 repo |
| **项目记忆**(`hermes-home/.../projects/<slug>/memory.md`,reflux 落点) | **大脑(LLM)** | 该回忆的**事实/学习**(给脑推理用) | 累积 | hermes-home(脑) |
| **全局记忆**(MEMORY.md/USER.md) | **大脑** | 跨项目高层事实 + 用户画像 + **指针** | 精选、有界 | hermes-home(脑) |

> **reflux** 不是存储,是把"手执行学到的东西"回流进上面两层记忆 + skill 的**管道**(嘴搬到手后续大脑学习闭环命脉)。

**判据**:有"选项+取舍+论证"→ **ADR**;只是个该记住的事实/教训 → **记忆**(经 reflux)。**联邦原则**(CLAUDE.md):project 级关键决策 → repo(随代码,不进大脑);大脑记忆只放高层事实 + **指针,引用而不吞并**——大脑记忆 POINT 到 ADR,不复制它。
**重叠红线**:reflux 别去收"审慎决策"(那是 ADR 的活);ADR 别去装"当前状态参考"(那是设计文档的活,否则 ADR 会过期说谎)。

### ⚠️ 去锚定:ADR 是档案,不是推理上下文(ADR-0023)

**推理 OC 的现状/下一步,从 `docs/design/`(本目录,当前状态)出发,不从 ADR 堆出发。** ADR 是**按需查的决策档案**——只在你明确问"当年为什么这么定"时才翻。把 22 篇 ADR 当 live 约束喂给 LLM = **锚定**:过期决策会拽着你/LLM 捍卫旧架构、压住更好的新想法(ADR 当时对、今天未必)。所以:① ADR 不进默认上下文;② 过期 ADR 自动加大字"历史·不代表现行"banner;③ 退役一篇 ADR 是廉价的(`status: superseded` + 一行 `superseded_note`,不必写整篇 superseding ADR)。ADR 机制本身已**轻量化**(ADR-0023:必填只剩 id/title/status/date + 一句话 decision/why,去掉总误报的 supersede 双向 CI)。

**另:handbook**(`docs/handbook*`,未建)= "怎么用 / 怎么操作"(How-to);设计文档**不装**操作手册、**不装**决策辩论。

### README ↔ 设计文档:局部操作面 vs 系统解释(ADR-0030)

散落各目录的 **README** 和本目录(design)不是"留哪个"的竞品——它们在**两条正交轴**上:README 由**位置**定义(进某目录第一眼读的),design 由**内容类型+受众**定义(系统架构当前状态)。分工:

| | README(每目录) | 设计文档(本目录) |
|---|---|---|
| 是什么 | 该目录/组件的**局部操作面** | 系统级**架构解释**(唯一真相源) |
| 答 | 这是什么 · 怎么跑/开发 · 里面有啥 | 系统怎么设计 / 为什么(by concern) |
| Diátaxis | reference + how-to | explanation |
| 架构真相 | **不复述,持指针** | **拥有** |

**铁律(单一真相,DRY-for-docs)**:一个事实只活一处。README 涉及架构真相时**不复述、改持指针**——顶部一行 `🧭 架构/现状见 docs/design/<chapter>` + 机读标记 `<!-- design-ref: <stem> -->`;design 章节**不写** how-to(那是 README 的活)。`validate-adr.py` 校验带标记的 README 其指向章节存在(指针不悬空,opt-in)。**判据**:一句话"不管从哪个目录进来都成立、讲系统怎么塑造"→ design;"怎么操作/开发**这个**目录、有啥"→ README。

## 命根子:别让真相源变质

- **代码锚点(file:line)**:每章引代码位置,让"当前状态"可追到地面真相。
- **`last_reconciled`**:每章标上次和代码对齐的日期;旧结论过时**就地更新并标日期**。
- 漂移的设计文档比没有更糟(假信心)——这两条焊死。

---
*维护:每理清一条新功能/设计取舍 → 更新对应章节;每 accept 一篇带 `design_refs` 的 ADR → 更新它指向的章节(CI 守)。*
