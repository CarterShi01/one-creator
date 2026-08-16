# design 文档树化重构 — 实施计划(已完成)

<!-- markdownlint-disable MD024 -->

> **状态:已实施完成。** 本文保留为该次重构的计划与判据记录;
> **系统现状见 [`../design/README.md`](../design/README.md)**,不要从本文推理现状。
>
> **落地结果**
>
> | | 之前 | 之后 |
> |---|---|---|
> | `docs/design/` | 78 篇 / 16,260 行,平铺 | **16 篇 / 1,648 行,七枝干树** |
> | 一次读取实际成本 | 无从下手 | **README 73 行 + 一枝 ≤400 行** |
> | 死代码锚点 | 约 25% | **0**(CI 守,每篇 ≥3 个活锚点) |
> | `docs/adr/` 浏览面 | 127 篇 | **95 篇**(22 篇进 `archive/`,编号仍可解析) |
> | `proposed` ADR | 10 篇(其一被 33 篇 design 引用) | **0** |
> | 正文 ADR 编号 | 281 处 | **0**(G9 守) |
> | 闸 | canon 唯一性空转 | **G1/G2/G4/G5/G6/G9 全部 error 级 + G8 新人验收** |
>
> 本轮另有一处非计划内的结果:`info-interaction`(4 篇)、`content-intel`、`dify-integration`
> 六篇被 G4 判定为**零到一个活锚点**,核实后确认其描述的入站信息子系统只有 README 与一份
> compose,已按"不是现状的东西住 briefs"搬走。**闸决定了这件事,不是判断决定的。**

---


## 0. 终态

```text
docs/design/
├── README.md              L0 · ≤80 行 · 七问地图 · agent 的第一落点
├── glossary.md            OC 专有名词的唯一定义处(G6 的靶子;各篇首次用词链到这里)
├── 1-citizens/            有哪些一级公民、各自是什么(一公民一篇,含其执行细节)
│   ├── citizens.md        ★canon:citizens — 公民协议、三判据、DomainSurface
│   ├── workitem.md · project.md · goal.md · team.md · memory.md ...
├── 2-interfaces/          语义怎么编译成可调用面与身份
│   └── interfaces.md      ★canon:interfaces — brain-mcp/ agent-profile/ 同源平级编译
├── 3-surfaces/            三类接收者怎么触达
│   └── surfaces.md        ★canon:surfaces — hand agent · cockpit · runner agent
├── 4-distribution/        怎么装到各 Hand 生态
│   └── distribution.md    ★canon:distribution — distribution/ external/
├── 5-storage/             真相住在哪
│   └── storage.md         ★canon:storage — storage/ Catalog custody recovery
├── 6-infra/               系统跑在什么之上
│   └── infra.md           ★canon:infra — machines/components/expectations/procedures
└── 7-selfcheck/           怎么知道自己没坏、谁来管
    └── selfcheck.md       ★canon:selfcheck — e2e/ 各 *-ops/ tools/ 治理
```

**读法(这是树化的全部目的):** agent 读 `README.md` → 认一根枝 → 读该枝 canon → 需要才下钻。
常驻成本 **O(7)** 而非 O(78)。与 `hand-oc-contact-surface.md` 的渐进披露同构。

### 0.1 第一原则:验收者是一个不懂 OC 的人

**读 L0 + 任意一枝,应当能说出:这一枝解决什么问题 · 由哪些代码实现 · 一次真实请求怎么从入口流到落盘。**

这条不是文风偏好,是**真相源的定义**。一份只有作者读得懂的现状描述,无法被任何第三方
证伪 —— 它会一路漂到 25% 锚点全死都没人发现(正是本仓已发生的事)。**可被外人验收 =
可被证伪 = 才配叫真相源。**

它同时是给 agent 的:一只手第一次接触某一枝时,和"不懂 OC 的人"处境完全相同。
**为人写清楚和为 agent 写保真,在这里是同一件事** —— 两种分辨率的差别在**篇幅**
(L0 压到一眼可决 / L1 展开到意图保真),不在**是否假设隐藏上下文**。任何一篇都不许假设。

**四条可执行的推论(→ G4/G6/G8/G9):**

| # | 推论 | 闸 |
|---|---|---|
| 1 | **没有无定义的黑话。** OC 专有名词在每篇首次出现必须链到 `glossary.md`;glossary 是唯一定义处,各篇不重复定义 | G6 |
| 2 | **有实现,不只有设计。** 每篇挂活代码锚点,把断言钉到地面真相上 | G4 |
| 3 | **由目标接收者验收,不由作者自评。** 零上下文 agent 只喂 L0 + 该枝,答不出固定问题即红 | G8 |
| 4 | **只写终态。** 不写决策史、不写退役叙述、不写 ADR 编号 | G9 |

**每篇 canon 的开篇固定一节 `## 这一枝解决什么问题`(≤10 行),全节不得使用任何 OC 专有名词** ——
写不出这十行,说明这一枝的边界自己就没想清楚。

### 0.2 只写终态:长和读不懂是同一个病因,不是权衡

**第一原则不需要更多的字。** "外人读不懂"与"篇幅失控"看似要互相让步,其实同源 ——
现存 78 篇是**穿着积分外衣的 ADR diff 堆**。剥掉 diff 残渣,同时变短**和**变得外人可读。

`execution-model.md` 开头 16 行没有一句终态描述,全是迁移史,并且自己警告读者:

> 「本文里凡提『Hermes 板 / dispatcher / bridge』的地方,除非明确标着『已退役』,
> 都是**历史机械**,不是现状。」

**一份真相源在告诉读者"我正文里有些东西是死的,你自己分辨"。** 不懂 OC 的人读到这里就废了;
agent 读到这里会把死机械当约束。这不是文风问题,是真相源失效。

**规模:**design 正文含 **281 处 ADR 编号,分布在 36/78 篇**;frontmatter `adrs:` 另有 **642 个**。

**这条规矩本仓已经有了,只是从没用到 design 上。**`code-comment-convention.md` 对**代码注释**
早已立下并由 CI 守:「注释只记终态,不记历史:**ADR 号与日期戳不进源码**(它们在 `docs/adr/`
与 git blame 里已有家),约束改写成**祈使句现在时**」,连诊断措辞都一样 ——「问题不是量,是形状」。
**P1 把同一条规矩扩到 `docs/design/`(→ G9)。**

**判据(逐句问):这句话描述的是系统现在是什么,还是它怎么变成这样的?** 后者一律删。

| 删 | 留 |
|---|---|
| 「X 已退役 / 已删除 / 不再是回滚路径」 | 直接不写 X —— 终态里它不存在 |
| 「ADR 0110 → 0112 边界」「决策史见 ADR 0009/0010」 | 无(需要考古的人自己去 `docs/adr/`) |
| 「2026-08-12 收口完成:…」 | 无(git blame 已有家) |
| 「原本 A,后改成 B」 | 「B」+ 一句 why(**只在取舍今天仍在影响改动时**才留) |
| 选项 / 取舍 / 论证过程 | 结论 + 一句为什么不是显然的另一种做法 |

> **终态描述 = 当作它一直就是这样写。** 唯一例外:一个反直觉的设计,不说为什么会被后人"修好",
> 这一句 why 必须留 —— 但它是**当下仍成立的约束**,不是历史叙述。

**结论:预算不放宽,维持 ≤20 篇 / ≤4,000 行。** 剥掉 diff 残渣腾出的空间,正好换成
外人读得懂所需的开篇节、端到端路径与术语链接。真正要压的是**单次读取成本**:

| | 现状 | 终态 |
|---|---|---|
| 总量 | 16,260 行 / 78 篇 | ≤4,000 行 / ≤20 篇 |
| **一次读取实际成本** | 无从下手(或全量 16,260) | **L0 80 + 一枝 ≤400 ≈ 480 行** |

单篇上限是硬的:**L0 ≤80 · canon ≤400 · 附属 ≤250**。

### 枝干由问题定义,不由抽象名词定义

这是从即将删除的 `architecture/core/axes.yaml` 借来的**唯一**设计(`question:` 字段)。
`xx-plane` / `xx-model` / `xx-layer` 这类命名让归属不可判定,是 78 篇的根因
(78 篇里 32 篇以抽象名词结尾:plane 10 · model 5 · layer 4 · architecture 3 ...)。

**判据:一个事实归哪一枝,问"它回答这七个问题里的哪一个"。** 答两个 → 说明该事实
被切碎了,回去看代码归属。

### 为什么不照抄 `axes.yaml` 的六轴

`axes.yaml` 是几次大迁移之前画的,已核实失真:

| 六轴断言 | 核实结果 |
|---|---|
| 十个一级公民 | ✅ 与 `.gen/domain-surfaces.v2.json` 的 10 个 `domain://` ref 完全一致 |
| ② context 上下文面 | ❌ `context/` 顶层目录现在**零 git 跟踪文件**(内容已迁入 `workitem/`) |
| 公民三判据含 `*-ops/` | ❌ `memory` / `notebook` / `desk` 有 manager 但无 `*-ops/` |
| 模块覆盖 | ❌ 六轴覆盖 1,040 文件,**未覆盖 1,067 文件** —— `e2e/`(603) 与 `cockpit/`(323) 这两个全仓最大模块**零条目** |

`architecture/` 由**另一 session 删除**,本计划不碰它;只在 P3-1 把 `system-model.md`
里"六根功能轴"的散文副本一并重写掉。

---

## 1. 为什么现在的机制守不住(P1 要修的正是这些)

### 1.1 `canon` 唯一性闸在空转

`validate-adr.py:315` 已经在守「每个 canon 域恰好一篇 status:current」。但
`design-doc.schema.json` 里 `canon` 的类型是 `"pattern": "^[a-z0-9-]+$"` —— **自由字符串**。
于是每篇把自己的文件名填进去当域名:

```
45 篇声明 canon → 45 个域 → 每域正好 1 篇 → ✅ 全绿
17 篇声明 canon_ref
16 篇两者皆无(游离)
```

**唯一性靠把域名空间开成无限大来通过。**「每域一篇真相源」实际执行成了
「每篇都是自己的真相源」。**改成 7 值 enum,这条已有的闸立刻从空转变成真约束。**

### 1.2 `last_reconciled` 的信号已饱和

78 篇的 `last_reconciled` 全部落在 2026-08-08 ~ 08-16 区间内。这个字段现在不再区分
「真的对过代码」与「批量刷了个日期」。人工纪律在本仓迭代速度下已被证伪一次。
→ **换成机器可测的死锚点校验。**

### 1.3 25% 的代码锚点已死

`docs/design/*.md` 中形如 `` `path/to/file.py` `` 的引用共 340 处,用 `git ls-files`
的全部路径后缀集解析,**~85 处无法解析(25%)**。重灾区:

| 文档 | 锚点 | 死 | 例 |
|---|---|---|---|
| `team-memory-bus-sync.md` | 19 | 15 | `dumper/_bootstrap.py` · `dumper/adapters/memory.py` |
| `agent-interface-compilation.md` | 17 | 13 | `distribution/bundle/build_bundle.py` · `codex-plugin/plugin.json` |
| `brain-mcp-architecture.md` | 20 | 8 | `app/surface.py` · `intent/control/declare_api.py` |
| `opc-cockpit.md` | 8 | 6 | `domain/registry.py` · `cockpit/pending.json` |

副产品:**一篇挂不住 3 个活锚点的章节 = 一篇没有地面真相的章节,它自己举手说该删。**

### 1.4 ⚠️ 42% 的"现状真相"建立在未被 accept 的决策上

| ADR | status | 被多少篇 design 引用 |
|---|---|---|
| **0110** backlog-markdown-carrier-ocdb-sequencing | **proposed** | **33 / 78** |
| 0094 runner-acp-first-kanban-glue | proposed | 10 |
| 0069 project-declaration-layer-three-tier | proposed | 8 |
| 0039 per-project-assets-centralized-brain-slug-anchor | proposed | 7 |
| 0093 command-surface-v2-do-next-two-faces | proposed | 5 |

`proposed` 的 ADR 长得和 accepted 一样,agent 会当既成约束读。**这是比平铺更急的问题**
—— 平铺只是读不完,这个是读了会信错。P0 必须清账。

---

## 2. 执行计划

### P0 — 冻结与机械搬运(无判断,一趟做完)

| # | 动作 | 量 | 门 |
|---|---|---|---|
| P0.1 | 8 篇 `status: draft` 移出 `docs/design/` → `docs/briefs/` | 3,418 行 | `docs/design/` 中 draft 数 = 0 |
| P0.2 | 19 篇 `status: superseded` ADR → `docs/adr/archive/` | 2,615 行 | 编号与文件永久保留;移出 `gen-adr-index.py` 主表 |
| P0.3 | 10 篇 `proposed` ADR 逐一清账 | — | `docs/adr/` 顶层 `proposed` 数 = 0 |
| P0.4 | `adr-template.md` / `product-doc-template.md` 移出 ADR 扫描范围 | 2 | 它们不是 ADR,当前污染 status 统计 |

**P0.3 的判据(逐篇二选一):**
- 描述的形态**已在代码里跑着** → 改 `accepted`,补 `date`(尤其 0110:33 篇引用它)
- 没跑 / 已被别的做法取代 → `rejected` 或搬 `docs/briefs/`,并从引用它的 design 篇里摘掉

> 纪律:P0.3 **必须核实代码**再定状态,不得按文档里的描述推定。

**P0 交付物:**一次 commit;`docs/design/` 少 3,418 行,`docs/adr/` 浏览路径少 2,615 行。

---

### P1 — 建闸(机制改造;跑完预期**全红**,红本身就是交付物)

| 文件 | 改动 |
|---|---|
| `project/documents/schemas/design-doc.schema.json` | `canon` / `canon_ref` 由自由 pattern 改为 **7 值 enum**:`citizens` `interfaces` `surfaces` `distribution` `storage` `infra` `selfcheck`。**枚举硬编码在 schema 自身**,不从 `architecture/core/axes.yaml` 取(该模块要删)。**删除 `adrs` 字段**;**新增 `acceptance_questions`**(canon 篇必填,恰好 5 条,G8 的输入) |
| `project/documents/ops/validate-adr.py` | 加下表五条闸;删 design 侧 `adrs` 的双向校验(**保留** ADR → `design_refs` 单向,那条不变量有价值) |
| `project/documents/ops/gen-design-index.py` | 平表 → 按目录嵌套;分类来自**目录层级**,不引入第二份分类声明 |
| `project/documents/ops/selftest_doc_lifecycle.py` | 补新闸的红绿例 |

**五条闸:**

| id | 规则 | P1 级别 | P4 级别 |
|---|---|---|---|
| G1 | 每枝恰好一篇 `status:current` 持 `canon`,且值 == 目录名 | warning | **error** |
| G2 | 同枝其余篇必须 `canon_ref` = 本枝;不得跨枝;不得游离 | warning | **error** |
| G3 | `docs/design/` 中 `status: draft` 篇数恒为 **0** | **error** | error |
| G4 | 每篇 ≥3 个 `path:line` 锚点,全部经 `git ls-files` 解析;**死锚点即红** | warning | **error** |
| G5 | 预算棘轮:篇数与总行数**不得高于上一次绿灯值** | **error** | 收紧为 ≤20 篇 / ≤4,000 行 + 单篇上限(L0 80 / canon 400 / 附属 250) |
| **G6** | **术语闸**:`glossary.md` 外的每篇,OC 专有名词首次出现必须是链到 glossary 的链接;词表缺项即红。词表来源 = `.gen/domain-surfaces.v2.json` 的公民名 + 手写补充清单 | warning | **error** |
| **G8** | **新人验收闸**:零上下文 agent 只喂 `README.md` + 该枝,回答该枝 `README` frontmatter 里登记的 5 个 `acceptance_questions`;任一答不出即红 | 人工触发 | **PR 级(只跑被改动的枝)** |
| **G9** | **禁史闸**:`docs/design/` 正文不得出现 ADR 编号、日期戳,或 `退役` `已删除` `已废` `不再` `曾经` `此前` `原本` `迁移` `遗留` `legacy` 等历史叙述词。**复用 `code-comment-convention.md` 已有的同款规则与词表**,只换扫描范围 | warning | **error** |

> **G8 怎么落地(不新建工具):**问题登记在各枝 canon 的 frontmatter
> `acceptance_questions: [...]`(5 条,写篇时一并写);判定复用仓里已有的 agent 调用方式,
> 在 CI 里以**该枝全部正文为唯一输入**跑一次,输出「答得出/答不出 + 缺什么」。
> 它同时是**本仓自己的 dogfood** —— OC 声称自己是上下文编译器,这就是拿目标接收者验收编译产物。
> 成本控制:只在该枝文件有 diff 的 PR 上跑。

> **为什么 G1/G2/G4/G6/G9 先 warning:**P1 落地时现状必然全红,若直接 error 则 CI 长红、
> 无法分枝推进。沿用本仓已有的 flip 模式(`design-doc.schema.json` 里 `status` 字段
> 就写着「required(P3 已 flip)」)。**G3 和 G5 从第一天就是 error** —— 它们只防倒退,不要求现状达标。
>
> **G6 的词表先建、闸后开:**P1 只建 `glossary.md` 骨架与词表来源,不校验;P3 每写一枝
> 补该枝用到的词条。词表本身不许长成第 79 篇散文 —— **一词一行、只答"是什么",展开一律
> 链到对应枝**。

**P1 交付物:**跑一次闸,输出漂移清单 —— 哪些 `canon` 是假的、哪些篇锚点已死、
哪些篇游离。**P3 的重写顺序由这份清单定,不由人的判断定。**

---

### P2 — 立骨架

1. 建 7 个目录,各放一篇 canon 空壳(frontmatter + 固定节骨架 + `status: draft`… **不行**,
   G3 禁 draft) → 空壳直接以 `status: current` 落地,但**内容必须真**:第一版只写
   「本枝管什么 / 对应哪些代码模块 / 3 个活锚点」,宁可短,不可假。
2. 重写 `docs/design/README.md` 为 L0 七问地图,≤80 行。
3. 建 `glossary.md` 骨架:词表来源 = `.gen/domain-surfaces.v2.json` 公民名 + 手写补充清单,先只登记词条不写定义(P3 逐枝补)。
4. 旧的 70 篇**原地不动**(仍在 `docs/design/` 根),由 G2 报 warning,P3 逐枝消化。

**门:**7 篇 canon 齐备,G1 转绿。

---

### P3 — 按枝重写(7 轮,一轮一枝,一轮一 commit)

**每轮固定七步,不得跳步:**

1. **读代码** —— 列出该枝对应的真实模块与关键文件(不读旧文档)
2. **列锚点** —— 每篇 ≥3 个 `path:line`,先用 `git ls-files` 验一遍
3. **写开篇节** —— `## 这一枝解决什么问题`,≤10 行,**全节不用任何 OC 专有名词**。
   写不出来就回第 1 步,别硬写
4. **写正文** —— canon 篇(+ 必要的 `canon_ref` 附属篇),**只写终态**:
   当作系统一直就是这样。不写 ADR 编号、不写日期、不写"X 已退役"
5. **补词条** —— 本篇首次出现的 OC 专有名词补进 `glossary.md` 并链上
6. **删** —— 同一 commit 内删掉被本篇取代的旧篇(git 就是档案,不留 `_old/`)
7. **跑闸** —— G1~G6 · G8 · G9 全过才提交(G8 本地跑一次:把该枝正文喂给零上下文 agent 回答 5 问)

**建议顺序(由收益与依赖定):**

| 轮 | 枝 | 消化的旧篇(示例) | 收益 |
|---|---|---|---|
| 1 | `1-citizens/` | `concept-hierarchy` `citizen-object-model` `declaration-modules` `domain-resource-protocol` `project-declaration-layer` `goal-attention-layer` `project-intent` `workitem-execution` `execution-model` `task-plane` `automation-runner` `cron-runner-placement` `card-sources` | **最大**:执行 5 篇(1,566 行)坍缩成 workitem 一篇的生命周期节;骨架有现成机读来源 |
| 2 | `5-storage/` | `storage-plane` `runtime-storage-plane` `brain-home` `per-project-home` `repo-topology` `tenancy` | 被其余枝引用最多,先定 |
| 3 | `2-interfaces/` | `brain-mcp-architecture` `control-plane` `agent-interface-compilation` `agent-interface-release-lifecycle` `top-level-module-architecture` `citizen-object-model`(残) `disclosure-plane` | 纠正六轴把 brain-mcp/agent-profile 劈两处的错 |
| 4 | `3-surfaces/` | `opc-cockpit` `cockpit-bot` `cockpit-layout` `cockpit-operations-hermes-backend` `semantic-handbook` `agent-relay` `action-plane` `hand-oc-contact-surface` `command-surface` `ask-command` `result-command` `interaction-alignment` | 篇数最多(12+),但 `runner/` 部分小 |
| 5 | `4-distribution/` | `install-architecture` `platform-projection` `resource-model` `external-layout` `l2-platforms` `onboarding` | — |
| 6 | `6-infra/` | `infra-ontology` `system-topology` `founder-ambient` | `infra/core/*.yaml` 五张表是现成骨架 |
| 7 | `7-selfcheck/` | `verification-plane` `code-comment-convention` `idp-standards-layer` `usage-telemetry` `team-*`(治理部分) `project-governance-loop` | `e2e/`(603 文件)首次进入设计文档 |

**`1-citizens/` 每篇的固定骨架 —— 来自代码,不会漂:**

`.gen/domain-surfaces.v2.json` 已为每个公民编译出 `truth` / `objects` / `operations` /
`resources` / `operator`。每篇固定五节直接对应:

> **住哪**(truth) → **事实模型**(objects) → **能做什么**(operations) → **读面**(resources)
> → **谁管**(operator) → **生命周期**(该公民特有,散文)

| 公民 | ops | objects | res | truth 介质 |
|---|---|---|---|---|
| workitem | 8 | 1 | 5 | sqlite-store |
| project-intent | 12 | 1 | 2 | adapter-external |
| project | 6 | 1 | 5 | sqlite-store |
| goal | 5 | 3 | 7 | sqlite-store |
| memory | 5 | 0 | 2 | file-tree |
| desk | 5 | 0 | 1 | file-tree |
| team | 2 | 2 | 5 | declaration-yaml |
| notebook | 1 | 0 | 1 | external-system |

散文只补「**为什么**这么设计」;「**是什么**」全部来自机读面。
`architecture` 从公民表去掉(模块要删),`infra` 拆去 `6-infra/` —— 公民 10 → 8。

---

### P4 — flip 硬闸 + 上棘轮

1. G1 / G2 / G4 / G6 / G9 由 warning flip 成 **error**。
2. G5 由「不得倒退」收紧成 **≤20 篇 / ≤4,000 行 + 单篇上限(L0 80 · canon 400 · 附属 250)**。
3. 纪律入 `docs/design/README.md`:**新增一篇必须合并或删除一篇**。

> 没有棘轮,6 周后原样长回来 —— 本仓 `docs/design/` 从 0 长到 78 篇只用了约 10 周。

---

### P5 — 收尾

- `docs/design/` 根目录残留平铺文件清零(全部已进枝或已删)。
- `system-model.md` 里"六根功能轴"散文副本随 P3-1 消失;确认 `architecture/` 删除后
  无悬空指针(**该删除由另一 session 执行,本计划只做指针清理**)。
- 全仓 `<!-- design-ref: <stem> -->` 标记批量改指新路径(`validate-adr.py` 已在校验其不悬空)。

---

## 3. 风险与对策

| 风险 | 对策 |
|---|---|
| **拼接旧文,把 25% 失真搬进新树** —— 唯一会静默失败的一步,没有闸能发现 | 写作纪律写死:旧文只找线索。G4 要求活锚点、G9 禁史 —— 拼来的段落既挂不上活锚点,又带着"已退役/ADR 00xx"的胎记,两道闸各拦一半 |
| **"外人可读"退化成加解释性废话**,篇幅回涨 | 预算不放宽(≤20 篇 / ≤4,000 行)+ 单篇硬上限;G9 先砍掉的是历史噪音,腾出的空间才给解释。**先删够,再解释** |
| G8 的 agent 判定不稳定(同一篇时绿时红) | 5 个 `acceptance_questions` 与篇一起写、随篇入库,问题固定则输入固定;判定只输出「答得出/答不出 + 缺什么」,不做文风评分。抖动时以**人读一遍**裁决,并把该问题改得更具体 |
| P1 落地后 CI 长红,阻塞其他工作 | G1/G2/G4 先 warning,P4 才 flip;G3/G5 从第一天 error 但只防倒退 |
| 与另一 session 删 `architecture/` 撞车 | 本计划**不碰** `architecture/`;P3-1 只重写 `system-model.md` 的散文副本;P5 才清指针 |
| P0.3 把 0110 误判成 accepted | 判据是"代码里跑着没有",必须核实代码;33 篇引用它,判错影响面最大 |
| 一枝重写到一半中断 | 每轮一 commit,旧篇在同 commit 内删 —— 中断点永远是一致状态,可回滚 |

## 4. 完成判据

```
docs/design/  ≤20 篇 · ≤4,000 行 · 7 枝各恰好一篇 canon
单篇 L0≤80 · canon≤400 · 附属≤250
死锚点 0 · draft 0 · 游离篇 0 · 正文 ADR 编号 0 · 历史叙述 0
每篇有「解决什么问题」开篇节
G1~G6 · G9 全部 error 级且全绿(G8 为 PR 级)
docs/adr/ 顶层 proposed 0 · superseded 全部在 archive/
```
