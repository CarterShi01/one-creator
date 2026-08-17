# 设计文档重构 —— 规格与实施计划

> **状态:** draft-for-review
>
> **现状真相层:** [`docs/design/README.md`](../design/README.md)(现七枝索引)
>
> **本计划包含:** `docs/design/` 的组织原则、目录树、每篇骨架、机器约束改动、分阶段落地。
>
> **本计划明确不包含:** 各篇正文的实际重写(那是落地时逐篇做的事)、ADR 目录、briefs 目录、
> product/research/handoff 目录的任何改动。

---

## 1. 现状诊断

17 篇 / 1930 行,分七根枝干。数据摆出来看,问题有四个。

### 1.1 文档量与代码量严重脱钩

| 枝干 | 覆盖的代码 | 代码行 | 文档篇 | 行/千行代码 |
|---|---|---|---|---|
| 1-citizens | domain workitem project project-intent goal team memory notebook desk | 23 550 | 5 | 23 |
| 2-interfaces | brain-mcp agent-profile | 51 901 | 3 | **6** |
| 3-surfaces | cockpit runner distribution/entrypoints | 38 189 | 3 | **11** |
| 4-distribution | distribution external | 6 085 | 1 | 20 |
| 5-storage | storage | 7 994 | 2 | 25 |
| 6-infra | infra founder-ambient | 2 661 | 1 | 45 |
| 7-selfcheck | e2e tools | 17 655 | 2 | 13 |

`brain-mcp/` 一个目录 51 152 行,分摊到 3 篇里的一部分;`cockpit/` 34 792 行(其中 `web/` 22 506、
`panel/` 7 954、`contract/` 3 313),在 `surfaces.md` 里只是三分之一篇。系统最重的两块,文档密度最低。

### 1.2 文档树与代码树不同构,读者无法 doc→code

章节按**抽象概念**命名:`bodies.md`、`boundaries.md`、`context.md`、`progressive-disclosure.md`。
一个不懂 OC 的工程师拿到 `brain-mcp/` 这个目录,无法反查它对应哪篇;拿到 `bodies.md`,也说不出
该去读哪个目录。七枝的归属判据是「这个事实回答哪个问题」—— 主观,每次都要重新判断。

### 1.3 有覆盖洞

`architecture/`(969 行,发布 `architecture_map` / `architecture_locate` / `architecture_impact`
三个 MCP 工具)**不在 `design-branches.yaml` 任何一根枝的 `modules` 列表里**。它的 README 还指向
一个不存在的 canon id:

- `architecture/README.md:4` 写 `canon system-axes`
- `architecture/core/axes.yaml:11` 同样写 `canon: system-axes`
- 而 `design-branches.yaml` 的合法 id 只有 `citizens interfaces surfaces distribution storage infra selfcheck`

### 1.4 编号与数据流方向相反

现在是 `3-surfaces` 在 `4-distribution` 之前。但数据流是:业务面先被**分发安装**到某个 agent 生态,
才在那个生态里成为**触达面**。编号读起来是反的。

### 1.5 预算三处顶格

`docs/design-budget.json` 与实际:

| 维度 | 上限 | 实际 | 余量 |
|---|---|---|---|
| 篇数 | 17 | 17 | **0** |
| 总行数 | 1930 | 1930 | **0** |
| 单篇附属上限 | 250 | 250(`brain-command.md`) | **0** |

**现在往设计树加任何一行都会红。** 重构必然要动预算 —— 见 §5。

---

## 2. 组织原则

不设计枝干。枝干是系统功能自己长出来的形状,文档只是把它照下来。三条原则:

### 原则一 —— 文档树 = 代码树

**一个一级目录 = 一篇设计文档,文档名 = 目录名。**

归属因此是**可判定的**,不再需要「这个事实回答七个问题里的哪一个」这种主观判断:一个事实属于
哪篇,取决于实现它的代码住在哪个目录。系统长出一个新的一级目录,就长出一篇;目录合并,文档合并。
枝干不用维护,它跟着代码走。

这也是读者能 doc↔code 双向跳转的唯一办法。

### 原则二 —— 按数据流分层,自下而上

层不是分类学,是**数据实际流过的顺序**。自下而上:

```
        ┌─────────────────────────────────────────────┐
  L5    │  触达面   cockpit · hand agent · runner      │  人与 agent 从这进来
        └─────────────────────────────────────────────┘
                          ▲
        ┌─────────────────────────────────────────────┐
  L4    │  分发     distribution · external            │  面被装进各 agent 生态
        └─────────────────────────────────────────────┘
                          ▲
        ┌─────────────────────────────────────────────┐
  L3    │  控制     brain-mcp · agent-profile          │  语义→可调用面 + agent 身份
        │           architecture                       │
        └─────────────────────────────────────────────┘
                          ▲
        ┌─────────────────────────────────────────────┐
  L2    │  公民     domain · workitem · project · goal │  谁拥有业务事实
        │           project-intent · team · memory     │
        │           notebook · desk                    │
        └─────────────────────────────────────────────┘
                          ▲
        ┌─────────────────────────────────────────────┐
  L1    │  存储     storage                            │  真相住在哪
        └─────────────────────────────────────────────┘
                          ▲
        ┌─────────────────────────────────────────────┐
  L0    │  源头     founder-ambient                    │  创始人物理世界的声明,系统读它
        └─────────────────────────────────────────────┘

  横切: infra(跑在什么之上) · selfcheck(怎么知道自己没坏)
```

新增一个子系统 = 在它所在的层里加一篇。层本身极少变;真的出现一个新的数据流阶段时才加层,
而那时候加层是在**描述已经发生的事**,不是提前设计分类。

### 原则三 —— 说明书体例

读者设定:**一个会写软件、但完全不懂 OC 的工程师**。他要能靠这套文档接手系统。
所以每篇同一副骨架(§4),不是自由散文。

---

## 3. 目录树

```
docs/design/
├── README.md                       系统总览 + 数据流图 + 全篇索引(生成)
├── glossary.md                     词表
│
├── 0-founder/                      L0 · 创始人物理世界的声明式记录(系统的输入)
│   └── founder-ambient.md            founder-ambient/    纯声明,见 §6.2
│
├── 1-storage/                      L1 · 真相住在哪
│   ├── storage.md                    storage/            7 994 行
│   └── repos-and-homes.md            四种物理落点
│
├── 2-citizens/                     L2 · 谁拥有业务事实
│   ├── citizens.md                   公民协议总览(domain/citizen.py · manager.py)
│   ├── domain-surface.md             domain/compiler/    语义→DomainSurface 编译
│   ├── context.md                    ContextProtocol → ContextPack
│   ├── workitem.md                   workitem/           3 866 行
│   ├── project.md                    project/            4 281 行
│   ├── project-intent.md             project-intent/     1 080 行
│   ├── goal.md                       goal/                 890 行
│   ├── team.md                       team/               6 999 行
│   ├── memory.md                     memory/ + brain-mcp/domains/memory
│   ├── notebook.md                   notebook/ + brain-mcp/domains/notebook
│   └── desk.md                       desk/ + brain-mcp/domains
│
├── 3-control/                      L3 · 语义怎么变成可调用面与身份
│   ├── brain-mcp.md                  brain-mcp/         51 152 行(kernel/domains/usecases)
│   ├── boundaries.md                 七道横切闸
│   ├── agent-profile.md              agent-profile/        749 行
│   └── architecture.md               architecture/         969 行  ← 补覆盖洞
│
├── 4-distribution/                 L4 · 装进各 agent 生态
│   ├── distribution.md               distribution/       3 962 行(六段流水线)
│   └── external.md                   external/           2 123 行
│
├── 5-surfaces/                     L5 · 人与 agent 怎么进来
│   ├── cockpit.md                    cockpit/           34 792 行
│   ├── hand-agent.md                 distribution/entrypoints + 渐进披露
│   ├── runner.md                     runner/             3 397 行
│   └── brain-command.md              /brain 导航手
│
├── 6-infra/                        横切 · 跑在什么之上
│   └── infra.md                      infra/              2 661 行
│
└── 7-selfcheck/                    横切 · 怎么知道自己没坏
    ├── selfcheck.md                  五档验证主线
    ├── e2e.md                        e2e/               10 162 行
    ├── tools.md                      tools/              7 493 行(契约见 §6.1)
    └── learning.md                   回流与用量
```

**29 篇**(现 17)。一级目录覆盖检查 —— **21 个目录 21 处归属,无遗漏**:

| 一级目录 | 归属篇 | | 一级目录 | 归属篇 |
|---|---|---|---|---|
| storage | 1-storage/storage.md | | brain-mcp | 3-control/brain-mcp.md |
| domain | 2-citizens/citizens.md + domain-surface.md | | agent-profile | 3-control/agent-profile.md |
| workitem | 2-citizens/workitem.md | | architecture | 3-control/architecture.md |
| project | 2-citizens/project.md | | distribution | 4-distribution/distribution.md |
| project-intent | 2-citizens/project-intent.md | | external | 4-distribution/external.md |
| goal | 2-citizens/goal.md | | cockpit | 5-surfaces/cockpit.md |
| team | 2-citizens/team.md | | runner | 5-surfaces/runner.md |
| memory | 2-citizens/memory.md | | infra | 6-infra/infra.md |
| notebook | 2-citizens/notebook.md | | e2e | 7-selfcheck/e2e.md |
| desk | 2-citizens/desk.md | | tools | 7-selfcheck/tools.md |
| | | | founder-ambient | 0-founder/founder-ambient.md |

---

## 4. 每篇的骨架

「缺乏结构」的正面解法。每篇按同一顺序写,读者第三篇起就知道去哪找什么:

```markdown
---
doc: design
title: "<模块名> — <一句话它解决什么>"
status: current
owns: [<它拥有的代码路径>]          # 取代 canon/canon_ref,见 §5
summary: "<一句话,进索引>"
last_reconciled: "YYYY-MM-DD"
---

## 它是什么            一段话。不懂 OC 的人读完能复述。
## 在数据流里的位置    上游谁调它 / 下游它调谁 / 一张小图
## 它拥有什么          authority:哪些事实以它为准;明确写出它**不**拥有什么
## 对外接口            进:被谁以什么形式调用   出:它产出什么
## 关键不变量          违反了系统就错的规则(CI 守哪条、谁守)
## 失败模式            坏了会怎样、怎么发现、怎么恢复
## 代码地图            ≥3 个仓根相对 path:line —— 从这读起
```

这副骨架对齐业界做法(§7)。「它**不**拥有什么」和「失败模式」两段是经验上最省接手成本的,
现有 17 篇基本没写。

---

## 5. 机器约束要改什么

设计树由代码守着。**不先改机器,任何重构第一步就红。** 全量清单:

| 文件 | 现在 | 要改成 |
|---|---|---|
| `docs/adr/design-branches.yaml`<br>`project/documents/design-branches.yaml` | 七枝,`modules:` 列表 | 七层重编号(L1..L5 + 2 横切),`modules` 补 `architecture` |
| `docs/adr/design-doc.schema.json` | `canon`/`canon_ref` enum | 换成 `owns:`(见下) |
| `docs/design-budget.json`<br>`project/documents/design-budget.json` | 17 篇 / 1930 行 | **必须显式抬** —— 见 §5.1 |
| `project/documents/ops/validate-adr.py:437-480` | G1/G2 canon 唯一性闸 | 换成模块归属闸 |
| `docs/adr/scripts/gen-design-index.py` | 生成嵌套索引 | 跟随新层级(逻辑不变) |
| `CLAUDE.md` 七枝表 | 七个问题 | 五层数据流 + 两横切 |
| 各一级目录 `README.md` 的 `<!-- design-ref: -->` | 12 处指向旧枝 | 指向新篇 |

> 注:`docs/adr/` 与 `project/documents/` 下的 `design-branches.yaml`、`validate-adr.py`、
> `selftest_doc_lifecycle.py` 是 **md5 完全相同的两份副本**,改动必须同步两边,否则
> `owner-resource-validate` 与 `adr-validate` 两条 workflow 会给出不同结论。

### 5.1 预算 ratchet —— 需要你亲自破例

`design-budget.json` 自己写着:

> 唯一允许上调的情形:合并进别人写的新章节(继承内容),此时显式上调一次并在提交里写明;
> **自己写的新内容一律靠精简等量支付,不动天花板。**

这次是自己写的新内容,按上面这条规矩本来不允许抬。**已裁决:破例上调一次**,值为:

```json
{ "max_files": 32, "max_lines": 3900, "max_lines_canon": 400, "max_lines_attached": 300 }
```

29 篇留 3 篇余量;3900 行按每篇均值 130 行估。`max_lines_attached` 从 250 抬到 300 是因为
`brain-mcp.md`(51k 行代码)和 `cockpit.md`(34.8k 行代码)在 250 行里写不完上面那副骨架。

**破例的代价要写进 `_comment`**,否则下一次「就再抬一点」没有阻力。建议把 `_comment` 改成:
天花板只在**结构重构**时随一份 brief 显式上调,且必须在同一个 PR 里落地新结构;
日常增补一律等量支付。ratchet 的意义在于让「加一篇」有成本,不在于永远不动。

### 5.2 用 `owns:` 取代 `canon:`/`canon_ref:`

现在的 canon 机制解决的是「一根枝里不能有两篇争当真相源」。当文档树 = 代码树之后,
有更强也更好查的判据:

```yaml
owns: [brain-mcp/kernel, brain-mcp/domains, brain-mcp/usecases]
```

闸变成两条,都是机械可判的:
1. **不重叠** —— 任何代码路径不能被两篇同时 `owns`(取代 canon 唯一性);
2. **无遗漏** —— 每个一级目录必须被恰好一篇 `owns`,新增目录没人认领就红(取代覆盖洞靠人发现)。

比 canon 强的地方:`architecture/` 那种洞会**在加进仓库的那一天**就红,而不是靠人某天数一遍
`modules` 列表才发现。

---

## 6. 已裁决的三处

### 6.1 `tools/` 单独一篇 —— 内容契约

**裁决:写。** 但它不能写成一篇没有不变量的目录清单,所以先定死它写什么。

`tools/` 7 493 行是异质的,里面其实有**三类生命周期完全不同**的东西:

| 类 | 例子 | 生命周期 | 进不进设计文档 |
|---|---|---|---|
| **闸** —— CI 依赖它判红绿 | `check_comment_hygiene.py` `assert_comment_only.py` `verification/check_agent_interface_dependencies.py` | 与被守的规则同寿 | **主体**:守什么规则、谁调、失败长什么样 |
| **发布** —— 把制品送出去 | `gen-cockpit-artifacts.py` `publish-cockpit.sh` `release-cockpit.sh` `oc-cockpit-release.beijing-root.sh` | 与目标环境同寿 | **写**:产物是什么、送到哪、幂等吗、失败怎么回滚 |
| **一次性迁移** | `migrate_memory_space.py` `migrate_workitems_to_db.py` `import_goal_project_objects.py` | 迁完即死 | **只写退休规则**,不逐个描述 |

所以 `7-selfcheck/tools.md` 的真正主题不是「有哪些脚本」,而是
**「一段自动化凭什么留在仓里」** —— 三类各自的准入与退休判据。这就是它的不变量:
*一次性迁移脚本在其迁移完成后必须删除*,而这条现在**没有任何机器守着**,是这篇能贡献的
真东西(第三类现在有 4 个,`migrate_workitems_to_db.py` 的迁移在 `oc.db` 落地后已完成)。

按这个写法它有对外接口(CI workflow 调它)、有不变量、有失败模式,不是空壳。

### 6.2 `founder-ambient/` 独立成枝

**裁决:不归属任何层,单独保留。** 落成自己的枝干 `0-founder/`。

编号取 `0` 而不是 `8`:ambient 是**创始人物理世界的声明式记录**,是系统读的输入而非系统产出的东西,
在数据流里位于所有层之下。放 `0` 表达「这是源头」,放 `8` 会读成「附录」。

它 0 行代码,所以这篇的锚点只能落在自己的 md 与三个消费者
(`e2e/cases/ambient.sh`、`team/core/roster.yaml` 的 ambient-officer 角色、
`cockpit/web/src/fixture.team.ts`)。**这需要 §5.2 的 `owns` 闸对纯声明目录开一个显式口子**:
允许 `owns` 指向不含可执行代码的目录,但要求锚点里至少有一个**消费者**,证明这些声明真的被读。
否则一份没人读的声明文件和一份过期文档没有区别。

### 6.3 `brain-mcp/` 暂不再拆(可回退)

51 152 行(`domains/` 15 673、`tests/` 16 807、`app/` 7 387、`kernel/` 6 501)。一篇 300 行讲得完
kernel + 15 个 domain + usecases + surface_registry 吗?**先一篇**,Phase 4 写完看溢出多少再决定拆成
`brain-mcp.md` + `brain-mcp-domains.md`。先拆容易按错误的缝拆开。

---

## 7. 业界对标

你要求「和开源系统的设计文档标准类似,是系统终态的放映」。对标结论:

| 来源 | 借哪一条 | OC 现状 |
|---|---|---|
| **C4 model** | 分层级下钻(System → Container → Component),每层一张图 | ✗ 现在无图,层级靠文字 |
| **arc42** §5 Building Block View | 每个构件同一副骨架:职责 / 接口 / 依赖 | ✗ 现在自由散文 → §4 补 |
| **Diátaxis** | design docs 是 *explanation + reference*,不混 tutorial/how-to | ✓ 已对(how-to 在各 README) |
| **Envoy / Ceph / ClickHouse** architecture docs | **一子系统一页,页名 = 子系统名** | ✗ 现在按抽象概念命名 → §3 补 |
| **CockroachDB `docs/tech-notes/`** | 每页开头「从哪个文件读起」 | ✗ 现在锚点散在正文 → §4「代码地图」段 |
| **Kubernetes**(design-proposals → KEP 迁移后) | `design/` 只留现状,提案走另一条通道 | ✓ 已对(提案在 `docs/briefs/`) |

一句话:OC 现有的**分工**(design=积分 / ADR=微分 / briefs=提案)已经和业界最好的实践一致,
问题不在分工,在**粒度和骨架**——太粗、且每篇形状不一样。

---

## 8. 分阶段落地

每阶段结束 CI 全绿再进下一阶段。

**Phase 0 · 机器先行**(不动任何正文)
抬预算 → 改 `design-branches.yaml` ×2 → schema 换 `owns` → 改 `validate-adr.py` 两条闸 →
补 `selftest_doc_lifecycle.py` 的红绿例。验收:现有 17 篇原地不动、CI 绿。

**Phase 1 · 重编号与搬家**(纯 `git mv`,正文一个字不改)
`5-storage→1-storage`、`1-citizens→2-citizens`、`2-interfaces→3-control`、`3-surfaces→5-surfaces`,
`4-distribution` 不变。改各篇 frontmatter 的 `owns`,刷索引,修 12 处 `design-ref` 反链。
验收:CI 绿、`gen-design-index.py --check` 无 diff。

**Phase 2 · 按模块拆分**
`bodies.md` → `memory.md` + `notebook.md` + `desk.md`;
`project-goal-intent.md` → `project.md` + `goal.md` + `project-intent.md`;
`interfaces.md` → `brain-mcp.md` + `agent-profile.md`;
`surfaces.md` → `cockpit.md` + `runner.md` + `hand-agent.md`。

**Phase 3 · 补空白篇**(6 篇全新)
`architecture.md`(补洞)、`external.md`、`e2e.md`、`domain-surface.md`、
`tools.md`(按 §6.1 的三类契约写)、`founder-ambient.md`(新枝 `0-founder/`)。
顺手修 `architecture/README.md:4` 与 `architecture/core/axes.yaml:11` 的 `system-axes` 死引用。

**Phase 4 · 统一骨架**
29 篇逐篇按 §4 重写,补齐「不拥有什么」「失败模式」「代码地图」三段,刷 `last_reconciled`。
README 补一张数据流图。

---

## 9. 风险

| 风险 | 说明 | 缓解 |
|---|---|---|
| **漂移面翻倍** | 17→29 篇,维护成本随之涨;漂了的设计文档比没有更糟 | `owns` 路径不存在即红;`last_reconciled` 老于 N 天告警 |
| **小目录挂不满锚点** | `desk` 94 行、`memory` 256 行、`notebook` 290 行、`agent-profile` 749 行 —— 真实实现在 `brain-mcp/domains/*`(memory 1 600、team 1 835、work 4 447) | 允许跨目录锚点,但要求「声明侧 + 实现侧」成对出现,不许三个锚点全指同一个文件 |
| **CLAUDE.md 的 O(7) 说法失真** | 29 篇后常驻成本仍是 O(层数)=8,但树更深 | 改 CLAUDE.md 措辞为「认一层 → 读一篇」,并说明层是数据流不是分类 |
| **Phase 2/3 期间双份真相** | 拆分中途旧篇与新篇同时存在 | 每个 Phase 单独一个 PR,拆完即删旧篇,`owns` 不重叠闸会强制这一点 |

---

## 10. 状态

三处裁决已收:预算破例上调(§5.1)、`tools/` 单独一篇并定死内容契约(§6.1)、
`founder-ambient/` 不归属任何层、独立成枝 `0-founder/`(§6.2)。

**可以开 Phase 0。** Phase 0 只动机器不动正文,现有 17 篇原地不动,CI 应保持全绿 —— 这是
整个重构里唯一一个「改错了立刻知道」的阶段,值得单独一个 PR。
