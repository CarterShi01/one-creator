---
doc: design
title: "IDP 标准层 + records 标准 — 装 vs 跑分层、记录六类+工作面、生命周期与 canon 仲裁、skill/契约/review 三分、分发模型"
status: current
canon: doc-standard
adrs: ["0101", "0049", "0057", "0061", "0086"]
last_reconciled: "2026-08-14"
---

# IDP 标准层 + records 标准

> **本章 = OC「标准层」这一面的当前设计 + 一份实施计划。** 它把"OC 里那些声明一次、装进每个项目的标准件"正式认作一个 **IDP(Internal Developer Platform)层**,与会跑的 runtime 脑分开;并把原 `adr/` 正名为 `records/`、补上缺失的 product 根、把 CI 收回到"只守形"、钉死 skill↔契约的消费关系。
> "为什么这么定"的辩论沉在本章 §6 决策清单(待立 ADR);"实际怎么跑"以代码为准。

> 🧭 **边界(ADR 0080 立 → ADR 0101 重画,2026-08-08)**
>
> | | 管什么 |
> |---|---|
> | **本章**(canon `doc-standard`) | **标准件怎么分发进项目**:装 vs 跑 · paved-road · `install-context.sh` · 分发模型 |
> | [`context-layers.md`](context-layers.md)(canon `context-layers`) | **六文种作为上下文怎么活**:怎么积累、精简、上浮、frontmatter 契约、索引 |
> | [`disclosure-plane.md`](disclosure-plane.md) | 它**怎么到 LLM 手里**(`exposure`) |
>
> **0080 原来的分法是「文种规则归本章 / 承载归 context」,ADR 0101 改了这一半**:
> 六文种是**标准的上下文工程** —— 工作过程中产生、持续累积、被喂进每一次推理,
> 故它们的 schema / validator / 模板 / 索引生成器整体归 `project/documents/`；Context 只编译引用。
> 本章保留的是**另一件真的不同的事**:这套标准怎么进到一个新项目里。
>
> 新线的一句话:**「这份文档作为上下文怎么活」归 context;「这套标准怎么装进来」归本章。**
> 三章都不得声称拥有对方那一份。

## 0. 一句话

**OC = 一人公司的 AI 操作系统 = IDP(标准层,被 install)+ runtime(Hermes 脑,在 run)+ glue。** 本章设计 IDP 层:① 认下 `team/`+`records/`+`workflows/` 是 OC 的 paved-road 标准层(业界成熟模式,非臆想);② `adr/` 正名 `records/`(它管的是四类记录,ADR 只是一类);③ 补 **product/PRD 根**(产品真相的缺失层,是"决策悬在空中"的总根因);④ CI **只守形、判断交 review**;⑤ skill(食谱)消费 records 契约,**schema 不进 skill**;⑥ 分发先 vendor、N 大再 reference-by-version。

## 1. 分层模型:装 vs 跑(承重边界)

one-creator 的自我定义是 **AI 操作系统**(不是 platform)。一个 OS 比一个 IDP 大,它装着两类**生命周期相反**的东西:

```
one-creator(AI 操作系统)
├─ IDP 层 = 标准件        声明→install→进项目/profile;版本钉、可 vendored、每项目隔离
│    context/ · team/ · workflows/
│    (ADR 0080 后伮目录 idp-standards/ 已退役;records 收编为 Context 的一个承载,
│     分发面由 context/materialize/install/ 承担——“装 vs 跑”这条边界本身不变)
├─ runtime 层 = 脑+控制面  一个常驻 Hermes 实例;跑卡、单写者、学习回路、手桥;不"装进项目"
└─ glue = 把上面缝起来的薄层
        ↑ 全程配合 skill(食谱)+ profile(角色)消费
```

| | IDP 层(标准件) | runtime 层(脑) |
|---|---|---|
| 动词 | **被安装** declare→install→runtime | **在运行** 常驻服务 |
| 数量 | 每项目一份快照 | 永远 1 个 Hermes 实例 |
| 跑代码吗 | 否(只定标准、铺路) | 是(编排/派卡/学习) |
| 类比 | ESLint config / Backstage golden path | OS 内核 + 调度器 |

> **为什么这刀承重**:两层生命周期相反——标准件"装"(钉版本、可 vendored、隔离),脑"跑"(单实例、常驻、跨项目)。**若把整个 one-creator 都叫 IDP,就抹掉了"装 vs 跑"这条边界**,而这条边界正是"1 个 Hermes 实例 / profile / workspace 三层别混"成立的根。结论:**IDP ⊊ one-creator**。IDP 是 OS 的标准子层,不是 OS 本身;会跑的那颗脑不是标准件。

## 2. IDP 层 = paved road(业界成熟,非臆想)

"一族 skill 共享一个中央维护、一键装进所有项目的标准底座"——这是软件业最成熟的模式之一,只是各领域名字不同:

| 领域 | 共享标准 | 校验器 | 分发 | 一族消费者 |
|---|---|---|---|---|
| JS lint | ESLint shareable config | ESLint | npm `extends` | IDE 修 + pre-commit + CI |
| 文档 lint | Vale styles(MS/GitLab/RedHat) | Vale | 拉 style 包 | 写作助手 + 本地 + CI |
| API 契约 | 一份 OpenAPI/JSON Schema | 各 validator | `$ref`/vendored | 生成客户端 + 校验 + 文档 + mock |
| 提交规范 | Conventional Commits | commitlint | 共享 config + CI | changelog + semantic-release + 写提交助手 |
| CI 本身 | GitHub reusable workflow | — | `uses: org/repo@v1` | 所有 repo 流水线 |
| 平台工程 | Backstage `catalog-info.yaml` + 模板 | 中央校验 | 平台团队 stamp | 目录 + TechDocs + N 插件 |

统一名:**Internal Developer Platform / golden path / paved road**。

> **唯一真·新的一点 = "谁来装":由大脑/agent 当安装器把标准 stamp 进项目**。底座(schema/lint/CI/模板/paved-road)是二十年成熟实践,**直接抄、零风险、glue-only**;OC 的增量只在最后一公里的 agent-installer。

## 3. records 标准(`adr/` 正名)

`adr/` 是**错名**:它实际维护**四类记录**,ADR 只是其中一类。这个错名让人误以为它只管"决策",是前期"和 CC 交流悬在空中"的来源之一(把一堆抽象 ADR 当 live 上下文喂)。正名为 **`records/`**(ADR 的全称就是 …Decision **Records**;准确上位词)。

> 🧭 **住址已变(ADR 0080,2026-07-30)**:records 的声明件从 `idp-standards/records/` 迁入 **`context/`**
> (`core/` 声明与 schema · `materialize/` 模板与分发 · `context-ops/` validator · `reference/` miner)。
> **名字没变、规则零改动**,变的是海拔:records 成为 **Context 平面的一个承载**
> (另有 memory/runlog/artifact/semantic 与它平级)。横切面定位与承载注册表见
> [`context-plane.md`](context-plane.md);项目内 runtime 目录 `docs/adr/` **两次正名都不改名**。

四类记录(同一套 schema+validator+CI 守同一条铁律 = **现状只有一个真相源**):

| 记录 | 目录 | 定位 | 真相性 | owner |
|---|---|---|---|---|
| **产品**(新根) | `docs/product/` | 做什么·为用户解决什么 | ✅ 产品真相源 | **PM** |
| **设计** | `docs/design/` | 系统现在怎么搭(integral) | ✅ 解的真相源 | architect |
| **决策(ADR)** | `docs/adr/` | 为什么这么决(diff) | append-only 档案 | architect |
| **调研** | `docs/research/` | 探索快照(去锚定) | ⚠️ 无权威 | architect/PM |

> 轴:`design↔adr` 是同一对象(解)的 integral/diff;`product` 是它们脚下的**根**(题);`research` 与 `adr` 同属"去锚定档案",只在"决策 vs 探索"分叉。

### 3.1 product 根 — 缺失层(决策悬空的总根因)

ADR 飘移的机械根因:**ADR 的 `why` 在每个 session 被架构 agent 从脑子里重新发明一遍**,因为没有可指的上游产品真相。design/adr/research **求的都是"解(架构)",没有任何东西钉住"题(产品需求)"**。补 `docs/product/`(PM 拥有的 PRD 真相)即根:

> **新边:ADR 的 `why` 不再写产品论证散文,只准 `prd_ref: [产品条目]`。** 写不出产品锚点 = 这条决策还悬在空中,不该立。架构 agent **没权限发明"为什么"**,只能引一个由 PM 拥有的、稳定的产品真相。

## 4. 三件分工:skill / 契约 / review(谁该装什么)

| | skill(食谱) | records 契约(schema+validator+CI) | review |
|---|---|---|---|
| 形态 | 自然语言 prompt + 内嵌模板/示例/清单 | JSON Schema(声明)+ Python(命令)+ CI yml | 人/reviewer agent |
| 住哪 | 大脑侧 profile(`team/core/skills/`) | 项目 repo(install 进去,被一族 skill 共享) | — |
| 谁执行 | LLM agent(角色) | 机器(CI / pre-commit / 角色自检) | 判断 |
| 何时 | 写作时 | merge 时 + 提交前 | 评审时 |
| 管什么 | 怎么产出一份 | **形**:frontmatter 合 schema、字段在、链接/指针存在 | **义**:决策对不对、引用准不准 |

三条铁律:

1. **schema 不进 skill**。理由:① 被 `write-adr`/`write-prd`/`write-design-doc` 一族共享,不归任一条;② 物理上 CI 必须在项目 repo 的 GitHub Actions 跑,大脑侧 skill 装不下。**判别尺:资产只在 agent 会话内跑→可 bundle 进 skill;要在 CI/pre-commit 独立跑、或被多 skill 共享→留作独立 installed 模块。** 本 case 两条都中,故分离(= docs-as-code:style guide 指向 linter,从不把 linter 抄进 guide)。
2. **CI 只守形,不守义**。砍掉现 `validate-adr.py` 的**语义双向门**(`design_refs↔adrs` 强制"accept 却没更章节就红")——它超出业界常规且**已被你自己咬过**(README 已删"总误报的 supersede 双向 CI")。语义耦合做硬门必出假阳性,而**写文档最怕跟编译器打架→人干脆不写**。`prd_ref` 只校验"**文件存在**"(形),不校验"是不是那条对的"(义→review)。
3. **接口 = frontmatter**。一份记录两半:frontmatter(结构化→机器查→CI)+ 正文(散文→判断→review)。skill 两半都写,CI 只查结构化那半。

### 4.1 角色与子角色(skill 攒多了再升格)

文员/裁决/调研**不是角色,是 skill**(一套"怎么写某类文档"的规则 = skill 的定义)。塌缩成 **2 个真相 owner + N 条 skill**:

```
PM(产品真相 owner)        ── skill: write-prd · do-product-research
architect(解的真相 owner) ── skill: write-adr(已有) · write-design-doc · do-tech-research
```

> **判别尺:要独立身份/卡队列→角色;只是父角色干某类活的程序帽→skill。** 写文档是程序=skill。当某条 skill 攒到大得需要自己的卡队列时,**再自然升格为子角色**(Hermes team v2 有组级继承,底座支持),和真实组织"一个岗位事杂到多不过来就分平行/子岗"一样——但那是涌现,不是现在。

## 5. 分发模型

现状 `context/materialize/install/install-context.sh <repo>`(历史名 `install-adr.sh` → `install-records.sh`)= **vendor**:把 schema+validator+CI 拷进每个项目 repo。旧名在同目录留有转发壳(过渡期)。

- **远端 CC 怎么指向**:CC 的 cwd 就在项目 repo,标准已 install 进去 → skill 只写 repo 相对路径 `python docs/adr/scripts/validate-adr.py docs/adr`,**零网络、零远端解析、每项目版本自钉**。三方(本地/远端/CI)跑同一个 repo 内同一个 validator。
- **代价**:vendor 快照会**版本漂移**,中央修 bug 要重跑 install 传播。小 N 成本低,**保持现状**。
- **N 大再升级(业界成熟终态 = reference-by-version)**:可执行件(validator/CI)发成 **GitHub composite action / reusable workflow(`uses: …@v1`)或 pip 包**,各 repo 按 tag 拉,改一处 bump tag 全拉。**schema 永远留 vendor**(要每项目版本隔离,免得中央一升级把所有 CI 刷红)。

## 6. 决策清单(待立 ADR,可追溯)

| # | 决策 | 理由(一行) | 代价 |
|---|---|---|---|
| **D1** | `adr/` → `records/` 正名 | 实管四类记录,ADR 只一类;错名造成"只管决策"误读 | 改 install 脚本 + 交叉引用 + 1 条记忆 |
| **D2** | 认下 IDP 标准层(team/records/workflows),与 runtime 分开 | 装 vs 跑边界承重 | 概念入设计文档(零成本) |
| **D3** | 补 `docs/product/` 产品根 + PM owner | 决策悬空的总根因 = 缺产品真相 | 新目录 + product schema + PM charter |
| **D4** | CI 只守形:砍语义双向门,`prd_ref` 只校验存在 | 语义硬门必假阳性、劝退写文档 | 改 `validate-adr.py`(减法) |
| **D5** | schema 不进 skill;补 `write-prd`/`write-design-doc` skill | 共享底座 + repo/CI 绑定;skill=食谱 | 写 2 条 skill |
| **D6** | 分发先 vendor、N≥4 再 reference-by-version | 成熟终态 = 发布+按版本引用 | 升级时一次性 |
| **D7** | ~~**建一级目录 `idp-standards/`**,`records/` 置其下~~ —— **已被 ADR 0080 取代**:伯目录退役,records 迁入 `context/` | 当时:records 不该占顶层。今:上下文本身才是一级主题,records 只是它的一个承载 | 一次目录迁移 + 引用扫(已做两次)|

## 7. 实施计划(分阶段,按价值/风险排序)

### Phase 1 — 正名 + CI 收形(✅ 已完成 2026-06-24)
1. ✅ `git mv adr/ records/` + `install-adr.sh` → `install-records.sh`(内部路径/提示/HERE 注释已改)。
2. ✅ 全仓交叉引用批改 `one-creator/adr/` → `one-creator/idp-standards/records/`(20 文件 + 记忆 `adr-as-code-standard` + `adr-as-code.md` 加正名 banner);`docs/adr/` runtime 不改名;破损根-adr 链接 0。
3. ✅ `validate-adr.py`(中央 + runtime 双副本同步):`design_refs↔adrs` 语义回指门 → **warning**(非阻塞);保留形检(schema/编号/状态链/指针存在/调研 banner)。顺带修预存漂移 `team-builder-agent.md` 多余 `status` 字段。
4. ✅ 回归绿:`records/` 与 `docs/adr/` 两 validator 均 **43/43 exit 0**;`install-records.sh` 装进 throwaway 项目端到端通(seed ADR 1/1 过)。

### Phase 2 — product 根 + skill(✅ 已完成 2026-06-24)
**PRD 形态(待决点)已定:一 PRD 一文件** `docs/product/P-NNNN-slug.md`(与 ADR 对称、prd_ref 可精确引、合 deanpeters"一初始计划一文档")。
5. ✅ `idp-standards/records/schema/product-doc.schema.json`(`id(P-NNNN)/title/status/date` 必填 + `need`/`outcome` 一句话核心 + personas/metrics/adrs 反向 provenance)+ 模板 `product-doc.md`(deanpeters 8 段);`install-records.sh` 装 schema+模板,**present 时才校验**(不预铺空目录,同 research);修了 seed-drop 启发式(排除 *template*)。
6. ✅ `adr.schema.json` 加 `prd_ref`(`^P-[0-9]{4}$` 数组);validator 加**形检**:`prd_ref` 必须指向存在的产品记录 id(不校验语义);product 记录走 schema 校验 + `adrs` 反向 provenance。
7. ✅ skill:`team/core/skills/write-prd.md`(PM,**蓝本 = deanpeters `prd-development` 8 阶段**)+ `team/core/skills/write-design-doc.md`(architect);均"提交前自跑 validator"。roster:pm 加 `skill: write-prd`(produces 记录标准 PRD,与官方 `cc-plugin: knowledge-work/product-management` 广义 PM 工具箱**互补并存**);architect + `skill: write-design-doc`;pm.md/architect.md charter 补"产品根拥有/ADR 必带 prd_ref"。gen-profiles 重生成 + `validate_roster` PASS。
8. ✅ 测试:7/7 端到端(基线/合规PRD/prd_ref正例/prd_ref反例/非法id/多余字段/Phase1门降级回归)全过;OC 自身 43/43 green;install 端到端通。
8. PM 角色补 PRD-ownership charter(`team/roles/…`),architect charter 加"ADR 必引 prd_ref"。

### Phase 3 — 推迟,触发条件驱动(别提前做)
9. **N≥4 项目**或 re-sync 开始疼:validator/CI 升 reference-by-version(action@tag / 包);schema 留 vendor。
10. **顶层目录 ≥4 个标准件**:建小写伞目录 `idp/`(或 `standards/`)收 team/records/workflows。

## 8. 决策状态

- ⚠️ **D7 已被 ADR 0080 取代**(2026-07-30):伯目录 `idp-standards/` 退役,`records/` 迁入 **`context/`**。
  下行是当时(2026-06-25)的决议记录,保留作历史:
  ~~D7 一级目录 = `idp-standards/`(founder 拍板 2026-06-25),`records/` 已迁入 `idp-standards/records/`。~~
  team/ 与 workflows/ 是另两类 paved-road 件,各自保持顶层(team/ 已被 master materialize 重组,不并入)。
- ✅ **PRD 形态 = 一 PRD 一文件**(`P-NNNN-slug.md`;Phase 2 已实现)。
- ✅ **本章已立成 ADR**:实际落为 **ADR 0049**(2026-06-25;原文误写 0044 已更正)。生命周期/canon/索引生成的后续决策 = **ADR 0057**(2026-07-03,机制细节见 §10)。

> 已决:~~一级目录 `idp-standards/`,records 迁入 `idp-standards/records/`(D7)~~(**已被 ADR 0080 取代:迁入 `context/`**)· PRD 一文件一记录 · §9 调研+对账完成 · Phase 1+2 已实现并测试通过 · 已合并 origin/master(records 标准 + master team materialize 重组)。

## 9. 调研:内部现状 + 业界 skill + 目标一致性对账(删旧前的体检)

> 铁律:**删/换任何现有机制前,先证"新机制覆盖旧机制的目标"。** 本节是这道体检。

### 9.1 内部现状(老机制到底在做什么)

| 件 | 位置 | 现状 | 缺口 |
|---|---|---|---|
| **ADR 写作 skill** | `team/core/skills/write-adr-from-decision.md`(v2.0.0,MIT) | 成熟:读卡+评论→蒸馏→MADR+Y-statement+AgDR provenance→design_refs 回流→kanban 回链→跑 validator+索引 | 无缺口;唯 CI 语义双向门过严 |
| **ADR 标准件** | `adr/`(schema/validator/CI/install) | 落在 L3,业界超集 | 同上 |
| **PRD 角色** | `team/core/roles/pm.md`(v0.2.0)| PM 已存在,产"需求票"模板(用户&场景/问题/价值/范围/验收 Given-When-Then/RICE)| ⚠️ 票是**看板临时卡内容**,非耐久记录 |
| **PRD 写作 skill** | —— | pm 有官方 `cc-plugin: knowledge-work/product-management`(广义 PM 工具箱:/write-spec、roadmap、stakeholder…),但**无产出"记录标准 PRD(docs/product/ + schema/CI)"的 skill** | ⚠️ 无 `write-prd` 落 `docs/product/` 记录、`prd_ref` 无处可指 |

**结论**:ADR 侧老机制**强且完备**(别推翻,只松 CI);PRD 侧**有角色无记录、有方法无 skill**——这正是 §3.1 "产品根缺失"的实证。

### 9.2 业界知名 skill(调研 + 已下载)

**确认非臆想**:ADR/PRD 两类都有成熟开源 skill。已 vendored(见 [`context/reference/skills/README.md`](../../context/reference/skills/README.md)):

- **ADR**:`affaan-m/everything-claude-code` 的 architecture-decision-records skill —— 决策侦测 + MADR 模板 + proposed→accepted→superseded 生命周期 + docs/adr 索引。**是 OC 现有 skill 的子集**。
- **PRD**:① `deanpeters/Product-Manager-Skills`(52 技能框架,**金标准** `prd-development`:8 阶段 + template.md + 示例,JTBD/OKR/epic-hypothesis/user-story+Gherkin/out-of-scope);② `jamesrochabrun/prd-generator`(13 段);③ `iannuttall/prd-writer`(10 段 + US-NNN)。
- **方法论底座**:`obra/superpowers`(brainstorming → writing-plans,OC 已有同名 `team/core/skills/writing-plans.md`)。

### 9.3 目标一致性对账(✅ = 新机制保留 / ➕ = 新增 / ⤵️ = 降级但不丢业界目标)

**ADR**:

| 旧 OC ADR 机制的目标 | 业界 skill 有? | 新机制 |
|---|---|---|
| 卡决策 → 耐久可溯记录 | ✅ affaan-m | ✅ 保留 skill |
| MADR 模板 + 生命周期 + 永不删 | ✅ | ✅ |
| Y-statement / AgDR provenance / kanban 回链 | ✗(OC 增量)| ✅ 保留 |
| 索引 + DoD 门 | ✅/部分 | ✅ |
| **design_refs↔design 双向 CI 硬门** | ✗(**业界无人做**)| ⤵️ 降为 warning(形检)|
| 产品锚点 | —— | ➕ 加 `prd_ref`(形检:存在性)|

> **判定:旧 ADR 机制的每条"普适目标"都保留;唯一被砍的(双向 CI 硬门)是 OC 自造、非业界目标,砍它不丢任何业界认可的 ADR 目标。** 故"删旧"实为"松一道自造门 + 留全部内核",**安全**。

**PRD**:

| 旧 OC(pm.md 票)| 业界 deanpeters | 新机制 |
|---|---|---|
| 问题/谁/痛/价值 · 验收 Given-When-Then · RICE · 范围守门 | ✅ 全覆盖(同源)| ✅ 保留方法论 |
| Personas/JTBD · 成功指标 · out-of-scope · 风险/开问 | 部分 | ✅ 采 deanpeters 8 阶段补全 |
| **耐久 `docs/product/` 记录 + schema + CI** | ✗(deanpeters 也只是文档,无 schema/CI)| ➕ OC 叠 frontmatter+形检,落耐久根 |

> **判定:PRD 侧不是"删",是"从无到有 + 升耐久"。** OC 的 pm.md 方法论已与金标准同源 → 采 deanpeters 结构为 `write-prd` 蓝本、叠 OC 的 schema/CI/frontmatter,落进 `docs/product/`。**无旧目标可丢,只补缺。**

### 9.4 对账总结(给"删旧"放行)

1. **ADR**:不删 skill(业界超集),只把 CI 语义硬门→warning。零普适目标损失。
2. **PRD**:无旧机制可删,纯补缺;采 deanpeters `prd-development` 为蓝本,glue-only 叠 OC 形检。
3. **补 records-标准 PRD 能力**:pm 原有官方 `knowledge-work/product-management` plugin 是广义 PM 工具箱,不产 `docs/product/` 记录 → Phase 2 加 `write-prd` skill **并存**(plugin 起草/调研,write-prd 落记录标准产物 + prd_ref 锚点)。

→ **放行**:Phase 1/2 不会丢任何"旧机制原本想做的事";净效果 = 砍一道自造严门 + 补上缺失的产品根 + 用业界蓝本而非自创。

## 10. 记录生命周期与顶层 docs 纳管(ADR 0057)

> 动因:2026-07-03 三层审计(规则/执行/实践)实证系统"只生不死"——design/ 历史**零删除**、
> 21/47 篇脱册(含被钦定 canonical 的 team-meta-model=孤儿)、同一抽象域 6+ 个"单一真相源"prose 宣称、
> 5 篇已完成执行计划永生、顶层 51 篇里 ~25 篇一次性产物无标记。本节 = 补"死"机制的单一真相源。
> **硬边界:ADR 子系统零改动**(创始人拍板 2026-07-03:56 篇、schema、gen-adr-index、banner 全维持现状)。

### 10.1 记录 kind:四类 → 六类(补运维面)

| kind | 目录 | 回答 | 生命周期 | 过期后果 |
|---|---|---|---|---|
| product | docs/product/ | 什么问题/为谁 | 活(PM 维护) | 误导方向 |
| design | docs/design/ | 现状怎么样 | 活(status 管理,见 10.2) | agent 猜错真相 |
| adr | docs/adr/ | 为什么这么决定 | **冻结档案**,只增不改 | 无害(banner 标记) |
| research | docs/research/ | 当时探索了什么 | **归档**,banner 去锚定 | 无害(已去权威) |
| **runbook**(新) | docs/ 顶层 | **怎么做**(会再执行的操作程序) | **活**——系统一变必须跟改,否则照跑会坏 | **有害**→ 必须维护或退役 |
| **reference**(新) | docs/ 顶层 | 心智模型/机制考证(活参考) | 活(现有"活参考"banner 的机器化) | 轻度误导 |

- **runbook 判据 = 还会被再次执行**。带日期的一次性执行记录(如 `upgrade-2026-06-runbook`)不是 runbook
  是 log → 跑完归 research/。调查/评估/旧计划同理:干完活即出清(research/ 或删,历史在 git)。
- runbook 与 ADR 的分界:runbook 是现在祈使句的 how(活文档),ADR 是过去完成时的 why(冻结档案)。

### 10.2 status 受控生命周期(design + 顶层)

frontmatter 新增(schema 受控,`additionalProperties:false` 下显式加入):

```yaml
status: draft | current | done | superseded   # 必填(P3 清仓后 flip 为 required)
summary: "<一句话,供索引生成>"                 # status:current 必填
canon: <domain-slug>        # 可选:本篇是该抽象域的 canonical(每域恰好一篇)
canon_ref: <stem>           # 可选:本篇附属于某 canonical(同域非 canon 必填)
```

**目录 × status 合法矩阵(validator 硬门)**:

| 目录 | 允许的 status | 违规处置 |
|---|---|---|
| docs/design/ | draft · current | **done/superseded 出现即红** → 同 PR 删(历史在 git)或搬 research/(打归档 banner) |
| docs/ 顶层 | current(runbook/reference) | superseded 即红 → 删或搬 research/ |
| docs/research/ | (恒为归档,banner 已管,status 可省) | — |

- **执行计划的原子退役**:计划模板尾步 = "flip status:done **并在同一 commit** 删/搬"。
  "做完一步删一步"从自觉(实证零执行)变成 CI 挡 merge 的机制。
- ADR 的 status 沿用原有枚举与 banner 机制,**不动**。

### 10.3 canon 唯一仲裁(真相源从 prose 变注册表)

- validator 不变式:**每个 `canon: <domain>` 值,恰好一篇 status:current 的持有者**;
  `canon_ref` 目标必须存在且持有 canon;持 canon_ref 者不得同时自持 canon。
- 正文"单一真相源/唯一真相源"字样**不再承重**;含此字样但无 canon 字段 → warn(引导迁移)。
- 现存 6+ 宣称在 P2 摊牌一次(域清单与推荐见执行计划);此后新文档想自立门户在 CI 撞墙。

### 10.4 索引生成化(照抄 gen-adr-index 模式)

- `gen-design-index.py`:扫 design/ frontmatter(title/summary/status/canon/last_reconciled/adrs)→
  README.md 的 AUTO 标记区块(按 canon 域分组,附属文档缩进挂在 canonical 下);人写导语留在标记外。
- `gen-docs-index.py`(或同脚本 `--root docs`):生成顶层 `docs/README.md`(runbook 组 / reference 组)。
- CI:生成后 `git diff --exit-code`(与 ADR 索引同一守法)。
- **效果:"不在索引里"这个状态物理消失**——索引=frontmatter 的投影,不可能滞后;
  孤儿 canonical 不可能再发生。手写元数据只剩每篇自己的 summary(与内容同文件同 commit,不漂)。

### 10.5 research 归档铁律补丁(TODO 收割)

0027 铁律"归档前收割仍有效的现状结论"补一句:**连同活 TODO 一起收割进 `docs/TODO.md`**
(项目级开放事项台账)。validator:research 正文含 `TODO|待办|待落地` → warn(index/模板豁免;
warn 不 hard-fail,避免误伤引用性提及)。

### 10.6 出生控制(write-design-doc skill 的"先查户口"步)

skill 第一步:读生成索引(=canon 注册表)→ 判定本次写作落在哪个域:
- 同域已有 canonical → **默认外科手术改写它**(status/last_reconciled 就地刷);
- 确需新开篇 → frontmatter 必须显式声明关系(`canon_ref` 附属 / 新域自持 `canon` / `supersedes` 取代);
- 无声明关系的新 design 文档 → validator 红。
治的是根因"会话边界=文档边界":agent 动笔前被迫回答"这篇和谁是什么关系"。

### 10.7 分发一致性

schema/validator/gen-* 的改动落**两处**:`context/`(标准声明,装进 N 项目)+
`docs/adr/scripts/` 等(本 repo 安装的运行时)。这是 0049 既定的 vendor 分发模型,两侧必须同 commit 同步
(现状二者逐字节一致,保持)。

## 11. 工作面:records 第二平面(ADR 0061,两面一协议)

records 原六类全是**知识面**(存量:系统的状态)。0061 补第二平面**工作面**(流量:一次改变的状态)，
0081 又把它收口为 **Project × WorkItem 共享 Context**。WorkItem 是业务/接受边界，
Backlog Card/DAG 与 principal `work.runtime-db` 持执行状态；git 文档只保存跨
Task/时间/人审仍需成立的正文。

### 11.1 分界线与生命周期

一句话判据:**任务结束后这份文档还成立还被引用吗?** 成立→知识面;使命随任务完结→工作面。
0057 审计抓到的"done 执行计划赖在 design/"= 工作文种无户口寄生知识面的实证,本平面就是给它们造的户籍。

- 住址:`<project>/docs/work/<workitem-id>-<slug>/`；`context/{spec,plan,acceptance}.md`、
  `outputs/<role>/`、`reports/<role>/` 与 `artifact-index.yaml`。身份只认完整 `workitem_ref`。
- 生命周期:`draft→approved→in-progress→done→integrated`;**done/integrated 必带 `harvest`**
  (积分边收割清单:决策→ADR · 现状→design 章节 · 教训→/learn · 活 TODO→docs/TODO.md);
  **integrated 滞留 docs/work/ = validator 红**(残余收割完即退役:归档 research/ 或删,历史在 git)。
- 唯一性:知识面靠 canon(每域一篇);工作面靠 `workitem://<project>/<id>`(一 WorkItem 一套)。

### 11.2 机制件(一台机器,第二个刀头;知识面 0057 规则零改动)

| 件 | 落点 | 干什么 |
|---|---|---|
| Context 注册表 | 各域 `domain.yaml` 的 `carriers[]`(schema `context/core/carrier.schema.json`;旧 `context-registry.yaml` 已随 ADR 0100 M6 删除) | 条目的出生控制;单期文档 `doc:` 必须在册(validator 强制)。**ADR 0086 起 `genres.yaml` 与 `carriers.yaml` 合并成一表**,`plane` 字段删除 —— 两面由 `tier`+`form` 判定(`tier1∧doc` = 旧 plane:work,`tier2∧doc` = 旧 plane:knowledge)。**ADR 0100 再改一次**:组织轴换成 `subject`,`tier` 降为 `f(subject, medium)` 的派生值。**2026-08-08 又简化一次**:`kind`/`form` 两个派生值连同旧 entry 兼容视图一并删除 —— 文种判别式就是「**有 `schema` ⟺ 是文种**」本身,不需要 `form` 这个中间层;模型收成 Source + `exposure` 两个概念(见 [`context-layers.md`](context-layers.md))。读门 `context/api.py::doc_ids()` 的签名始终没变,故本表的规则一条没改 |
| 工作面 schema | `core/work-doc.schema.json` | 共用一个 schema,`doc` 字段区分文种(合法值单源在注册表,schema 不硬编码枚举);done/integrated 条件必填 harvest;spec 条件必填 prd_ref。**harvest 闭集也在注册表**(0086:派生自 entry 的 `harvest` token + `harvest_specials`),schema 只守形状 |
| validator 刀头 | `scripts/validate-adr.py`(工作面节,present 时才校验) | 缺 frontmatter/文种不在册/integrated 滞留/done 无 harvest = 红;spec 空 prd_ref = warn;`workitem_ref`↔目录名 = warn；legacy `card` 仅一版只读告警。★harvest 闭集与 report_kind **无条件执法**(不在「无 jsonschema」分支里) |
| 工作面索引 | `scripts/gen-work-index.py` → `docs/work/README.md` | 递归投影嵌套 Context/outputs/reports 的状态与 owner；缺 spec/integrated/workitem_ref 不符可见；不读取 Hermes 进度 |
| selftest | `scripts/selftest_doc_lifecycle.py` + `selftest_workitem_docs.py` + `context-ops/validate_registry.py --selftest` | 原生命周期矩阵 + WorkItem ref/legacy/tasks 退役/嵌套索引/scaffold 红绿例 + 注册表 11 条不变量红绿例 |
| CI | `ci/adr-validate.yml`(+本仓 workflow) | paths 加 `docs/work/**`;生成物 diff 门加工作面索引;**自装件不漂门**在 `context-validate.yml` |

模板(源侧 `materialize/templates/single/`,装到项目侧仍叫 `<ADR>/templates/work/` —— ADR 0049 D1
项目侧不改名):spec/plan/acceptance/report + Artifact Index；`create-workitem-context.py` 从已有
WorkItem ref 幂等物化目录。`tasks.md`/`write-tasks` 已退役，任务切片编译进 Backlog Card brief，DAG 只落
`task_links`。owner↔roster-bind 一致性检查在 team 侧 `validate_roster`。

> 🧭 **文种的持久度归属见 [`context-plane.md`](context-plane.md) §2.4**(卡内 / 单期 / 长期,
> 每档分 archive 与 curated)。本章只管 records **内部**规则(§3/§10/§11),不拥有持久度轴 ——
> 两个 canon 的分工不因这次合并而模糊(§7 边界不变)。

---

## 关键不变量 / 边界

- **IDP ⊊ one-creator**:标准层"被装",runtime 脑"在跑";别让"IDP"吃掉会跑的脑。
- **schema/CI 永远在项目 repo,不进 skill**;skill 永远指 repo 相对路径,不指远端 URL。
- **CI 只守形,义交 review**;任何"语义是否正确"的判断都不该做成阻塞硬门。
  (0057 的 status/canon/索引门都是**形检**:检查字段与唯一性,不判断内容对错——与本不变量一致。)
- **现状只有一个真相源** = `docs/design/` + 代码;product/adr/research 都是档案,不当 live 约束喂 LLM。
- **多不是病,不死才是病**:append-only 档案(ADR)越多越无所谓;活文档(design/runbook)每篇都是
  维护负债,必须有 status 生命周期与退役出口。

---
*维护:IDP 层 / records 标准有新取舍就**就地更新本章 + 刷 `last_reconciled`**;实施进度在 §7 就地勾。*
