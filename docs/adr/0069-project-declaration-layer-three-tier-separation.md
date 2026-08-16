---
id: "0069"
title: "项目声明层:project/core/ as-code + 三层分离(声明 / 运行态 / 物化)—— hermes-home/projects 降级为 Hermes 这只手的物化落点"
status: accepted
date: 2026-07-26
deciders: [founder, architect]
tags: [project, as-code, declaration, materialization, registry, routing-surface, exposure, glue-only]
decision: "在 one-creator 仓库新建 `project/` 声明层,与 `team/` 严格对称(core/ 声明源 + .gen/ 派生视图 + materialize/ 编译校验),每项目一文件 `project/core/<slug>.yaml`,只放**慢变声明**:slug · title · category · description(★唯一路由面)· division · exposure · board,配 project.schema.json + validate_projects.py 两道 CI 闸。同时确立三层分离:①【声明】repo 内 as-code,人写、可 review、单向下行;②【运行态】memory/squad/卡/消耗,横向同步,归 brain-mcp(私域与公网同一套 server,由 exposure 决定项目出不出私域);③【物化】local_workdir/substrate/git_remote/本地缓存/平台原生可见位,**每手一份、可弃、随时重建**。据此把 `hermes-home/projects/<slug>/` 的语义从『项目的唯一真相源』降级为『project 物化到 Hermes 这只手上的落点』——与 `~/.claude/`(CC 落点)、`<workdir>/.oc/`(手侧缓存,ADR 0041 已如此定义)同级,因为 hands.yaml 里 hermes 与 claude-code/codex 本就平级。不引入 `plane` 字段(公网那份上有哪些项目 = exposure=public 的导出,不是独立声明)。本轮只落声明层,物化层与 projects_registry 合并读留后续。"
why: "第一性:ADR-0039 要解的题是『squad 怎么持久化』,project.yaml 是被 squad 顺带收编的搭车乘客 —— 整篇 ADR 没有一句在论证『项目身份为什么必须住脑侧』。而 0039 列的两个硬约束对项目名册都不成立:(a)『手≠脑同机』打的是 squad/memory 的运行时高频读写,项目名册是低频只读元数据,走 git 分发比走 brain-mcp 更自然(team/ 就是这么干的);(b)『被管项目不一定是 git』说的是**被管理的项目**,而名册住的是 **one-creator 的** git,one-creator 必然是 git —— 这里发生了偷换。代价已经在付:`title`/`category`/`exposure` 三个字段被写进 dumper/whitelist.py 的 PROJECT_KEYS 与 oc-cockpit 的 ProjectRecord 契约,而 projects_registry._FIELDS 至今不认,这个漂移能悄悄存在数日,正因为项目名册**没有 schema、没有 CI、没有 diff 可 review**(team 侧同类漂移由 validate_roster 编译期拦死);更严重的是把项目翻成 exposure=public 是**单向门**(已出境收不回),这种动作现在走的是一次无审查的 ensure() 调用。ADR-0065『一切皆项目』之后,项目从几个 repo 扩成个人成长/笔记/日常全算,数量级上升且大多**没有 local_workdir、不是 git、不需要 squad**——它们只有身份和描述,把纯声明对象塞进一个为运行态设计的目录只会越来越别扭。正确的切法不是『project vs team』而是『慢变声明 vs 快变事实』:这条线 team 早就画好了(team/core/roster.yaml 声明 ↔ hermes-home/profiles/<role>/ 运行态),project 缺的正是它。顺带修正一个此前的误判:local_workdir/substrate 不是『不能 as-code 所以留脑侧』,而是**放错了层**——它们是每手对项目的本地绑定(同一项目在 Hermes 容器是 /workspace/x、在 Windows 是 C:\\...\\x),本就是物化产物。不做完全搬迁(选项 A)是因为它会让 oc-init 变成『接入一个项目要 commit one-creator』,而暴露的 Windows Server VPS 对 repo 只读(CLAUDE.md 跨机纪律)将直接无法接入项目。"
design_refs: ["project-declaration-layer"]
supersedes: null
superseded_by: null
depends_on: ["0004", "0039", "0065"]
related_to: ["0005", "0024", "0034", "0036", "0040", "0041", "0055", "0062", "0064", "0066"]
---

# 0069. 项目声明层(project/core/ as-code · 三层分离 · 脑侧降级为物化落点)

> **一句话(Y-statement)**:在"ADR-0065 把项目扩成『一切皆项目』、而项目名册至今只存在于
> `hermes-home/projects/<slug>/`、无 schema 无 CI 无 diff,导致 `title`/`category`/`exposure`
> 三字段在快照契约与脑侧 registry 之间静默漂移"的 context 下,面对"要建一个像 `team/` 一样
> 显式、可审查、未来能经 bus 同步公网的项目目录"的题,我们决定**新建 `project/` 声明层并按
> 『慢变声明 / 快变运行态 / 每手物化』三层切开,把 `hermes-home/projects/` 降级为 Hermes 这只
> 手的物化落点**,放弃"脑侧目录即项目唯一真相"与"把 project 完全搬进 repo(选项 A)",以达成
> **名册可 review · schema+CI 拦漂移 · exposure 单向门进审查路径 · 与 team 同构可复用编译范式**,
> 接受**声明层与物化层暂时并存需一轮合并读**的成本,且 **glue-only**(复用 team 已验证的
> core/.gen/materialize 三段式,不造新基建)。

## 心智模型(本 ADR 确立)

**声明在 repo(单向下行)· 运行态在 server(横向同步)· 物化在每只手(可弃)。**

Hermes 在 [`team/core/hands.yaml`](../../team/core/hands.yaml) 里与 `claude-code` / `codex` **平级** —— 三者各有
`projection`(landing / content / emit / projector),`gen-profiles.py` 把 team 物化到
`hermes-home/profiles/<role>/`,与 `cc/apply.sh` 物化到 `~/.claude/` 是同一件事的三个投影。
Hermes 没有特权。按同构推,`hermes-home/projects/<slug>/` 就**不是** project 的真相源,
它是 project 物化到 Hermes 这只手上的落点。

而物化层其实**早已存在**,只是当时没被叫作物化:ADR-0041 已把 `<项目目录>/.oc/` 定义为
"从脑物化的**可弃缓存**"。真正缺的是上游 —— 链条是断头的:

```
（无声明源）  →  hermes-home/projects/<slug>/  →  <workdir>/.oc/
                 ↑ 被误当成权威                    ↑ 已承认是物化缓存
```

本 ADR 补上断头,并把中段的语义摆正:

```
① 声明  project/core/<slug>.yaml           慢变 · 人写 · 可 review · CI 拦漂移 · 单向下行
     slug · title · category · description(★路由面)· division · exposure · board

② 运行态  brain-mcp(私域 / 公网同一套 server)   快变 · 机器写 · 横向同步
     memory · squad · 卡 / 实例 / 消耗          由 exposure 决定该项目出不出私域

③ 物化  每手一份 · 可弃 · 随时重建
     hermes:      hermes-home/projects/<slug>/   local_workdir · substrate · 缓存的声明
     claude-code: <workdir>/.oc/ + ~/.claude/
     codex:       <workdir>/.oc/ + AGENTS.md 段
     copilot:     AGENTS.md / .github/copilot-instructions.md（degrade:无 squad 门）
```

与 team 逐层对齐:① ≡ `team/core/`,② ≡ squad/session 状态,③ ≡ `hermes-home/profiles/` +
`~/.claude/` + `~/.codex/`。

## 决策细节

### 1. 目录:与 team 严格对称
```
project/
├── core/                       声明源(每项目一文件)
│   ├── <slug>.yaml
│   ├── project.schema.json
│   └── labels.yaml             category / exposure 闭集;division 转指 team(组织树只一棵)
├── .gen/
│   └── projects.v1.json        派生扁平视图 —— 下游唯一读点,归一逻辑只写一次
└── materialize/
    ├── model/
    │   ├── project_resolver.py    读取 + 归一(对标 roster_resolver.py)
    │   └── validate_projects.py   一致性闸(对标 validate_roster.py)
    └── compile/views/
        └── gen-projects-view.py
```

### 2. 字段:只有慢变声明,运行态一个字都不进
`slug`(= 看板名 = 记忆 namespace = team labels 的 project 轴取值)· `title` · `category` ·
**`description`** · `division` · `exposure` · `board`(缺省 = slug)。

`description` 是**唯一路由面** —— 与 team roster 的 `description` 同职:它是被读来做派发决策的
那句话,不是装饰。这也划清了它与 `note` 的界限:`note` 是私域自由备注(可能含敏感信息),
留在物化层,**永不出境**。

### 3. 不引入 `plane`
曾考虑加 `plane: private|public` 表示"运行态住哪",**否决**:运行态住哪是**手的属性**
(手在私域连私域 brain-mcp,手在公网连公网 server —— 同一套 server 的两个部署),不是项目的。
公网那份上有哪些项目 = `exposure: public` 的项目,是 exposure 的**导出**而非独立声明。
加 `plane` 会造出 `exposure: private + plane: public` 这种非法组合 = 同一件事两个真相。

### 4. 两道闸(这是本层存在的主要理由)
`project.schema.json`(形)+ `validate_projects.py`(8 条不变式)。其中第 5 条**交叉一致性**
最有价值:`team/core/labels.yaml` 的 `project` 轴今天是一份**手抄的项目名册**,本闸把它钉死在
声明层上(轴取值 ⊆ 已声明 slugs),两份真相不再各行其是。第 7 条把 `exposure=public` 的名单
每次 CI 都打出来 —— 单向门必须常在视野里。

### 5. `oc-init` 一行不改
它继续只写脑侧物化落点,接入摩擦仍为零,**暴露的 Windows Server VPS(对 repo 只读)仍能接入项目**。
新项目先出现在物化层、声明层没有 → validate 报 warning「未声明项目」(**软门,不阻断干活**),人补一条 yaml。

## 后果

- **收益**:名册进 diff/review/CI;exposure 单向门进审查路径;`title`/`category`/`exposure` 三层
  漂移有了唯一的收敛点;裸机(无 hermes-home)也能拿到项目名册;新增纯声明型项目(个人成长/笔记/
  日常)不再需要在脑侧凭空造运行态目录。
- **代价 / 边界**:`git revert` **不等于**内容收回,exposure 的单向性必须在面板上明说,
  不得因为声明在 git 里就产生"revert 即撤销"的错觉;`division` 值域跨仓引用 team,
  team/ 不可达时该校验降级为跳过;声明层读的是 `.gen` 派生物 —— 忘跑
  `gen-projects-view.py` 就会读到陈声明(故 CI 设了 in-sync 门)。
- **未做(留后续,刻意不在本轮碰以避开并行 session)**:
  dumper 放行 `description`、各手物化器(`project/materialize/compile/<hand>/`)、
  doctor 校验方向反转(现为"声明↔现实",应为"物化↔声明")。

## 落地阶段
1. ✅ 声明层 + schema + validate + 派生视图 + 4 条种子声明。
2. ✅ `projects_registry` 合并读声明层。**实现推翻了本条原先的写法**(原作
   「`_FIELDS` 扩 title/category/exposure」):那会把声明复制进物化层 = 两层各採一份,
   漂移复发。正确做法是 `_FIELDS` **不动**(它只管物化层落盘字段),声明字段读时叠加、
   写时由 `_DECL_ONLY` 剥离。另:读的是 `project/.gen/projects.v1.json`(纯 JSON,stdlib)
   而非 `core/<slug>.yaml` —— 后者带块标量,解它要引 pyyaml,会破掉本模块零依赖纪律
   (`project.py` 靠它做目录→slug 反查)。语义:`read()` 仍 = 本手物化了没有(projects_sync
   靠它判 seed,不能变);`list_all()` 升为名册全集 = 物化 ∪ 声明。
3. ✅(私域半边)dumper `PROJECT_KEYS` 放行 `description`,**按 exposure 分级**:
   只有 `exposure: public` 的项目带它出境。与 `title` 不同待遇是刻意的 —— title 是识别用
   短标签,description 是创始人手写的一段话,常含阶段/风险/合规等判断。据
   ADR 0066「默认不出去,出去要显式」+ **放宽容易、收回不能**(单向门),默认取保守一边。
   顺带把 `note` 写进白名单注释与自检(物化层私域备注,永不出境)。
   ⚠️ **cockpit 消费那半未做**:`contract/snapshot.ts` 的 `ProjectRecord` 需补
   `description?: string`。本轮未动 —— oc-cockpit 正在大重构(`opc/` → 根目录),
   避开并行 session。多一个 JSON 字段对 TS 消费方向后兼容,不会抬。
   注:`title`/`category`/`exposure` 已随阶段 2 自动有源 —— 那一步 dumper 零改动。
4. ✅ `project/materialize/compile/{projector,apply}.py` 物化器。**不另立 capability-matrix**
   —— 策略从 `team/core/hands.yaml` 的 `projection.ambient.supported` 推导(有 hook=native:
   hook 读 `.oc/project.json`;无 hook=degrade:必须落 `projection.content.rules_file`),
   落点从 `projection.content.rules_file` 读。两个落点风险不同:`.oc/project.json` 是
   gitignored 可弃缓存(默认写)、rules_file 托管块**会随 git travel**(opt-in `--rules`)。
   hermes 特例:落点在 `hermes-home/projects/<slug>/`,归 `projects_registry.ensure()`。
   ✅ **已接线**:`oc-init` 2b 步自动物化(未声明的项目只提示、不阻断接入);
   CC 的 `session-start.sh` 读 `.oc/project.json` 注入项目身份(复用 `oc_project.oc_dir`
   同一判据 —— 锁锚不符就不读,防 `OC_PROJECT` env 覆盖时读到别的项目缓存)。
5. ✅ 物化↔声明漂移体检(`apply.py --drift`,已接进 doctor:infra/system.yaml 的
   `project-declaration-drift`)。**方向要看清**:原先写的"doctor 校验方向反转"不准
   —— `records_sweep --drift` 查的是 substrate 推导缓存 vs 就地事实,那条在三层模型下
   **仍然成立**(substrate 本就是物化层的推导缓存),不该反转。真正缺的是**另一条**:
   改了 `project/core/<slug>.yaml` 后,各手已物化的 `.oc/project.json` 会静默变陈 ——
   没人会发现。两条互补而非替代。
   判读:未物化→跳过(按需物化不是错)· 已接入但缺缓存→红 · 缓存≠声明→红并点名字段。
   遗留:`oc-init` 语义正名为"把项目物化到当前这只手"(命名层面,行为已到位)。
