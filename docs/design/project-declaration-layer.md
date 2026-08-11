---
doc: design
title: "声明平面 — project/core/ as-code · 三层分离(声明 / 运行态 / 物化)· 四表对称(team / project / area / goal)"
status: current
summary: "项目声明层与四表对称:声明单向下行 · 运行态横向同步 · 物化可弃;team/project/area/goal 四张声明表共用同一条编译器管线与同一份 applier,含两份闭集必须同步的清单"
canon_ref: concept-hierarchy
adrs: ["0113", "0112", "0076", "0075", "0074", "0073", "0072", "0071", "0069", "0066", "0065", "0041", "0040", "0039", "0004", "0077"]
last_reconciled: "2026-08-11"
---

# 项目声明层(与三表对称)

> 当前状态:**声明层已落地**(core/ + schema + validate + .gen);运行态与物化层的合并读、
> 各手物化器为目标态(ADR 0069 落地阶段 2–5)。**goal 表为设计态**(ADR 0073,见 §8)。
> 行为以代码为准。
>
> 一句话:**声明在 repo(单向下行)· 运行态在 server(横向同步)· 物化在每只手(可弃)。**
> 而这套三层结构现在有**三个实例**:team / project / goal —— 见 §8。

## 1. 为什么要有这一层

`team/` 早就是两层的 —— [`team/core/roster.yaml`](../../team/core/roster.yaml) 是声明,
Hermes Provider 的 `profiles/<role>/` 是其私有运行态。project 曾把两半都塞进旧 `hermes-home/projects/`,
这是不对称的根源。

代价是实打实的:`title` / `category` / `exposure` 三个字段已经写进
[`dumper/whitelist.py`](../../dumper/whitelist.py) 的 `PROJECT_KEYS` 和 oc-cockpit 的
`ProjectRecord` 契约,而 [`brain-mcp/domains/project/projects_registry.py`](../../brain-mcp/domains/project/projects_registry.py)
的 `_FIELDS` 至今不认这三个键。这个漂移能悄悄存在数日没人发现,正因为项目名册**没有 schema、
没有 CI、没有 diff 可 review** —— team 侧同类漂移由 `validate_roster.py` 编译期拦死。

更硬的一条:把项目翻成 `exposure: public` 是**单向门**(已出境的内容收不回来),这种动作
此前走的是一次无审查的 `ensure()` 调用。

## 2. 三层职责

> **Task 不是第五张慢变声明表。** `task/core/` 声明 A2A 版本与 OC extension 协议,
> 不保存 Task 实例;快变 Task 状态住 Brain MCP Task Store。故本章 team/project/area/goal
> 四张声明表的对称性不因新增 `task/` 而改。Project 不加 `tasks[]`;反向关系由 Task 的
> `projectRef` 派生。

```
① 声明   project/core/<slug>.yaml          慢变 · 人写 · 可 review · CI 拦漂移 · 单向下行
     slug · title · category · description(★路由面)· division · exposure · board

② 运行态  brain-mcp + Storage Catalog                快变 · 机器写 · 横向同步
     memory · squad · WorkItem · Card/DAG/Run      exposure 决定该项目出不出私域

③ 物化   每手一份 · 可弃 · 随时重建
     中心运行态: Storage project.registry/project.squad/project.memory/work.unit
     hermes:      provider.hermes.home 内原生 profile/webui 物化
     claude-code: <workdir>/.oc/ + ~/.claude/
     codex:       <workdir>/.oc/ + AGENTS.md 段
     copilot:     AGENTS.md / .github/copilot-instructions.md
```

**为什么 Provider Home 不是项目真相源**:Hermes 在
[`team/core/hands.yaml`](../../team/core/hands.yaml) 里与 `claude-code`/`codex` 平级,
`gen-profiles.py` 把 team 物化到 `provider.hermes.home/profiles/<role>/`,与 `cc/apply.sh` 物化到
`~/.claude/` 是同一件事的三个投影。Hermes 没有特权 —— 那么按同构,项目物化到 Hermes 上的
落点也就只是"其中一手的落点"。

**为什么 `local_workdir` / `substrate` 属于第 ③ 层**:同一个项目在 Hermes 容器里是
`/workspace/monge-ai`,在 Windows 上是 `C:\...\monge-ai`;`substrate` 是从**某台机上的**
`.git` 状态推导的观测。它们是"这只手对这个项目的本地绑定",不是项目的全局属性。

## 3. 目录布局(与 team 严格对称)

| project/ | 对应 team/ | 职责 |
|---|---|---|
| `core/<slug>.yaml` | `core/roster.yaml` | 声明源 |
| `core/project.schema.json` | `core/resources.schema.json` | 形校验 |
| `core/labels.yaml` | `core/labels.yaml` | 闭集值域 |
| `.gen/projects.v1.json` | `.gen/roster.v1.json` | 派生扁平视图,下游唯一读点 |
| `materialize/model/project_resolver.py` | `materialize/model/roster_resolver.py` | 读取 + 归一 |
| `materialize/model/validate_projects.py` | `materialize/model/validate_roster.py` | 一致性闸 |
| `materialize/compile/views/gen-projects-view.py` | `materialize/compile/views/gen-roster-view.py` | 视图生成 |
| `materialize/compile/{projector,apply}.py` | `materialize/compile/{cc,codex,hermes}/apply.sh` | 各手物化 |

## 4. 字段契约

| 字段 | 必填 | 语义 |
|---|---|---|
| `slug` | ✓ | 规范化标识 = 看板名 = 记忆 namespace = team labels 的 `project` 轴取值。**必须 == 文件名** |
| `title` | ✓ | 短标题(人读,面板列表) |
| `category` | ✓ | `os`/`venture`/`knowledge`/`growth`/`ops`/`lab`,值域见 `core/labels.yaml` |
| `description` | ✓ | ★**唯一路由面** —— 被读来做派发决策的那句话。与 team roster 的 description 同职 |
| `division` | | 归属职能,值域**转指** `team/core/labels.yaml`(组织树只有一棵) |
| `exposure` | | `private`(缺省)/ `public`。**单向门** |
| `board` | | 看板名,缺省 = slug |

`description` vs `note`:`description` 是路由面,慢变、需 review、随 exposure 出境;
`note` 是私域自由备注(可能含敏感信息),留在物化层,**永不出境**。

### 为什么没有 `plane`
运行态住哪是**手的属性**(手在私域连私域 brain-mcp,手在公网连公网 server —— 同一套 server
的两个部署),不是项目的属性。公网那份上有哪些项目 = `exposure: public` 的项目,是 exposure
的**导出**,不是独立声明。加 `plane` 会造出 `exposure: private + plane: public` 这种非法组合。

## 5. 校验闸(`validate_projects.py`)

| # | 不变式 | 级别 |
|---|---|---|
| 1 | 每个 `<slug>.yaml` 过 `project.schema.json` | ✗ |
| 2 | 文件名 stem == `slug`,且 slug 合 `SLUG_RE` | ✗ |
| 3 | `category` ∈ project labels;`division` ∈ team labels | ✗ |
| 4 | `board` 唯一(两个项目共用 board 会串看板) | ✗ |
| 5 | **交叉一致性**:`team/core/labels.yaml` 的 `project` 轴取值(去 `*`)⊆ 已声明 slugs | ✗ |
| 6 | `description` 含 `TODO(...)` 占位 = 路由面空着,派发器实质看不见该项目 | ⚠ |
| 7 | 列出所有 `exposure: public`(单向门必须常在视野里) | ⚠ |
| 8 | Storage `project.registry/<slug>`(或激活前 legacy 目录)存在但无声明 → 未声明项目(**软门,不阻断**) | ⚠ |

第 5 条是本层最有价值的门:`team/core/labels.yaml` 的 `project` 轴此前是一份**手抄的项目
名册**,现在被钉死在声明层上,两份真相不再各行其是。

## 6. 不变式

1. **声明单向下行**:`project/core/` → 各手。任何运行/物化落点(Storage `project.registry`、Provider Home、`.oc/`、
   `~/.claude/`)都是可弃副本,**不得回写声明**。
2. **运行态横向同步,不经声明层**:memory/squad 走 bus / MCP;要上浮成声明需显式 ack
   (同 team 的 `/learn` 回流纪律)。
3. **`exposure` 是单向门**:改回 `private` 只停止后续同步,已出境内容收不回来。
   **`git revert` 不等于内容收回** —— 声明在 git 里容易让人误以为可撤销,面板必须明说。
4. **`oc-init` 不写声明层**:它只写物化落点。这样暴露的 Windows Server VPS(对 repo 只读)
   仍能接入项目。

## 7. 现状与缺口

**已落地**:`project/core/`(4 条种子声明)· schema · validate(8 条)· `.gen/projects.v1.json`
· **`projects_registry` 合并读**(阶段 2)。

合并读的实现要点(三条都是实现时才看清的):

1. **读 `.gen` 不读 `core/`** —— `.gen/projects.v1.json` 是纯 JSON,stdlib 可读;
   `core/<slug>.yaml` 带 `description: >` 块标量,解它要引 pyyaml,而
   `projects_registry` 有**零依赖纪律**(`project.py` 靠它做目录→slug 反查)。
   这也与 team 同构:webui 读 `team/.gen/roster.v1.json`,不各自解析 core。
   (⚠️ 该派生物的落点由 `OC_TEAM_GEN_DIR` 覆盖,默认 `team/.gen/`;工作树里出现过
   `team/.gen/.gen/.gen/` 这样的嵌套误落,见 [`team-layout.md`](team-layout.md) 的同名提醒。)
2. **`read()` 语义不变** —— 仍 = "该项目在这只手上物化了没有"(未物化 → None)。
   `projects_sync` 靠它判"要不要 seed",改了就不再 seed。物化了才叠声明(声明优先)。
   `list_all()` 则升为**名册全集 = 物化 ∪ 声明**—— 声明了但本手未物化的项目照样在册。
3. **写时剥离声明字段**(`_DECL_ONLY`)—— `ensure()` 先 `read()` 再 `write()`,而 `_dump_yaml`
   有一条"保留 `_FIELDS` 之外的自定义键"的向前兼容逻辑 —— 不剥就会把 title/category/
   description 写回 project.yaml,**两层各採一份 = 漂移复发**。自检盯死了这一条。

> 阶段 2 推翻了 ADR 原先写的「`_FIELDS` 扩 title/category/exposure」—— 那正是第 3 条要防的事。
> ADR 落地阶段 ② 已按实现修正。

**副作用(零改动得来)**:`title` / `category` / `exposure` 三字段至此**真的有源了** ——
它们经 `list_all()` 流进 `dumper/adapters/projects.py`,再经 `whitelist.project_record`
的构造式白名单进快照。那一步 **dumper 一行未改**。

### 阶段 3 · `description` 按 exposure 分级出境

`PROJECT_KEYS` 已放行 `description`,但**只有 `exposure: public` 的项目带它出境**。

| | 出境条件 | 理由 |
|---|---|---|
| `title` | 无条件 | 识别用短标签,面板没它就是一堆 slug |
| `description` | **仅 public** | 创始人手写的一段话,常含阶段/风险/合规判断;公网机被攻陷 = 现成侦察材料 |
| `note` | **永不** | 物化层私域自由备注 |
| `local_workdir` / `git_remote` / `remote_host` | **永不** | 私域路径与仓库地址是拓扑,不是状态 |

与 title 不同待遇是刻意的:据 ADR 0066「默认不出去,出去要显式」且 **放宽容易、
收回不能**(exposure 是单向门),默认取保守那一边。

> 当下的实际后果:四条项目全是 `private`,所以**面板上一条描述也看不到**。想看到,
> 要么把某个项目翻 `public`(单向门,想清楚),要么改成不分级—— **这是创始人的风险取舍**,
> 不是实现细节。改成不分级只需删 `project_record` 里的 `if out["exposure"] == "public"`。

### 阶段 4 · 物化器:策略不另立,从 hands.yaml 推导

物化 = 把项目纳入某只手的管辖范围。关键在于**没有发明新矩阵** ——
[`team/core/hands.yaml`](../../team/core/hands.yaml) 的 `projection` 早就声明了每只手的能力与落点:

| hands.yaml 字段 | 物化器拿它干什么 |
|---|---|
| `projection.ambient.supported` | 推导策略:`true`→native · `false`→degrade |
| `projection.content.rules_file` | degrade 时往哪个文件落托管块(CLAUDE.md / AGENTS.md) |

两个落点,**风险不同所以待遇不同**:

| 落点 | 随 git travel? | 何时写 |
|---|---|---|
| `<workdir>/.oc/project.json` | ❌ gitignored 可弃缓存(ADR 0041 已定此用途) | 默认总写 |
| `<workdir>/<rules_file>` 托管块 | ✅ 会进项目 repo | 仅 `--rules` opt-in |

默认不碰 repo 内规则文件,是因为 ADR 0039 的纪律是「不把需 travel 的东西压在项目目录」。
但无 hook 的手(codex)没别的通道 —— 所以给 opt-in,并在 CLI 里警告"不加 `--rules` 等于白物化"。
托管块带 `BEGIN/END` 标记、幂等重写、**不吃块外人手内容**(自检盯死了这一条)。

Hermes 是兼任常驻 Provider 的手:它的原生 profile/webui 物化住
`provider.hermes.home`,项目 registry/squad 则与其他手共用 Storage 中心真相。
`projects_registry.ensure()` 在 Storage 激活后只经 Catalog 写 `project.registry`。

> **想物化到 GitHub Copilot?** 先在 `hands.yaml` 里给它写 descriptor,而不是先写投影器。
> 本轮没加 —— 加一只手要同步动 `team/core/labels.yaml` 的 hand 轴与 `validate_roster`,
> 属于 team 侧变更。未登记的手 CLI 直接报错(自检盯住了)。

### 接线:谁写、谁读

```
oc-init <slug>                     接入项目时自动跑(步骤 2b)
  └→ apply.py --hand claude-code   写 <workdir>/.oc/project.json
                                    未声明的项目只提示、**不阻断接入**(声明允许后补)

CC 开会话
  └→ session-start.sh              读 .oc/project.json → additionalContext 注入项目身份
```

读的一侧复用 `oc_project.oc_dir(slug)` —— 与 `oc-gate` / `squad_gate` **同一判据**(DRY),
且它只在「cwd 的锚 == slug」时才给目录:防 `OC_PROJECT` env 覆盖时读到**别的项目的缓存**。
三条降级路径均静默不阻断:无锚(非 OC 目录)· 锚与 env 不符 · 有锚但未物化(无 project.json)。

### 阶段 5 · 物化↔声明漂移体检

改了 `project/core/<slug>.yaml` 之后,各手已物化的 `.oc/project.json` 会**静默变陈** ——
除非有人查。`apply.py --drift` 就是那个人,已接进 doctor
([`infra/core/components.yaml`](../../infra/core/components.yaml) 的 `project-declaration-drift`)。

**两条漂移检查方向不同,互补而非替代**:

| 检查 | 方向 | 查什么 |
|---|---|---|
| `records_sweep --drift` | 声明 ↔ 现实 | registry 的 `substrate` vs 就地推导 —— 三层模型下**仍然成立**(substrate 本就是物化层的推导缓存) |
| `apply.py --drift` | **物化 ↔ 声明** | 各手 `.oc/project.json` vs `project/core/<slug>.yaml` |

> 设计时我把阶段 5 写成了「doctor 校验方向反转」—— **不准**。旧那条不该反转,
> 缺的是另一条。ADR 落地阶段 ⑤ 已按实现修正。

判读规则(三条都有意义):
- **未物化 → 跳过**。按需物化 = 这只手不参与该项目,不是错。
- **已接入但缺缓存 → 红**。有 `local_workdir` 却没 `.oc/project.json` = 开会话注入不到项目身份。
- **缓存 ≠ 声明 → 红并点名具体字段**。

**未落地**(ADR 0069 落地阶段 3 的 cockpit 半边):

| 缺口 | 影响 |
|---|---|
| `contract/snapshot.ts` 的 `ProjectRecord` 补 `description?: string` | 面板拿到了字段但契约不认(多余 JSON 字段向后兼容,不会抬);oc-cockpit 重构中,本轮避开 |
| Codex 侧未接线 | `oc-init` 只物化给 claude-code;codex 需手跑 `apply.py --hand codex --rules` |
| GitHub Copilot 未入 `hands.yaml` | 物化不到它(CLI 报错);前置是 team 侧加 descriptor |
| `--drift` 只看得到本机句柄的项目 | 跨机物化(Windows VPS 上的 codex)的陈缓存查不到 |

**种子 4 条现状**:全部 `exposure: private`,`description` 均已写实(无 `TODO(...)` 占位)。
其中 `idea-factory` 的描述里记了一条现状风险 —— 北京侧 top-3 生成 cron 已停、数据停在
2026-06-15(见 [docs/TODO.md](../TODO.md#idea-factory-数据通路)),这是**声明层如实反映现状**
而非占位。描述由创始人后续校正,validate 不为此报警。

## 8. 四表对称(team / project / area / goal)

> ADR 0073 新增 `goal` 声明表、ADR 0076 又把它拆成 `area` + `goal` 两个海拔之后,
> 同一条编译器管线有了**四个实例**。
> 本节是四表的全矩阵 —— **改任何一张表之前先看这里**,漏一格就是静默失败。
>
> ⚠️ `area` 与 `goal` **共用一个目录与一个校验器**(它们是同一问句的父子两层,
> 不是两个正交问句)—— 见 ADR 0076 裁决 A。列为四列是因为它们各自有独立的
> schema / applier / MCP 工具 / 意图 target。

### 8.1 全矩阵

| | **team** | **project** | **area**(ADR 0076) | **goal**(0073 建,0076 改) |
|---|---|---|---|---|
| 声明源 | `team/core/roster.yaml` + `resources.yaml` | `project/core/<slug>.yaml` | `goal/core/areas.yaml`(**单文件**) | `goal/core/goals.yaml`(**单文件**) |
| 形校验 | `core/roster.schema.json` | `core/project.schema.json` | `core/areas.schema.json` | `core/goals.schema.json` |
| 一致性闸 | `materialize/model/validate_roster.py` | `materialize/model/validate_projects.py` | ← **两表共用** `goal-ops/validate_goals.py` + 跨名册对账接进 `validate_projects.py` 第 9-12 条 → | 同左 |
| 治理工具 | `team-ops/`(checkup / routing / usage) | `project-ops/`(checkup,ADR 0074) | ← **两表共用** `goal-ops/`(只有 validator) → | 同左 |
| **有无 materialize 层** | ✅ roster → profiles | ✅ 声明 → 各手 `.oc/` 与规则文件 | ❌ **什么都不物化**(见 §8.4) | ❌ 同左 |
| 派生视图 | `.gen/roster.v1.json` | `.gen/projects.v1.json` | 并入 `.gen/projects.v1.json` 的 `areas` 键 | 并入同一文件的 `goals` 键 |
| applier(私域落盘) | `dumper/apply.py::_apply_team` | `_apply_project` | `_apply_area` | `_apply_goal` |
| MCP 写工具 | `team_upsert` | `project_upsert` | `area_upsert` | `goal_upsert` |
| 意图 `target` | `team` | `project` | `area` | `goal` |
| 座舱频道 | 团队 | 项目 | ← **共用**目标频道(两层展示)→ | 同左 |
| 治理 profile | `team-builder` | `project-learner` | `project-learner` 兼任 | 同左 |
| **不可写字段** | 无(改动过 `validate_roster` 否则整文件回滚) | **`exposure`**(单向门,ADR 0071 §4) | **`budget` · `status`**(Goodhart,0073 裁决 D → 0076 搬到这里) | **`status`**(完成/放弃是人的判断) |
| 归属字段 | — | `area` **单值必填** + `goals[]` 多值可选 | — | `area` **单值必填** |

### 8.2 不可写字段:两条不同理由的同一条纪律

| 字段 | 为什么不给工具 |
|---|---|
| `project.exposure` | **单向门** —— 已出境的内容收不回来。`git revert` ≠ 内容收回(§6 不变式 3) |
| `area.budget` / `area.status` | **Goodhart** —— `project-learner` 的核心产出是「错配度 = 实际份额 − budget 的绝对值」。**指标不能被被测者修改**,否则 agent 可以调配额让错配自动消失。**ADR 0076 把这条防线从 goal 搬到 area** —— 配额既然住领域,分母也该在领域上封死 |
| `goal.status` | 目标的**完成/放弃是人的判断**,不该由公网意图翻。(0076 后 goal 已不持 budget) |

三者共同点:**它们都是控制器,不是数据**。控制器只有创始人在私域能动。

**防线不只在运行时**:`declare_api.selftest` 有一条**签名形状断言** ——
`area_upsert` 的参数里一旦出现 `budget`/`status`,自检当场红。
形状检查比行为检查便宜,也硬得多。

### 8.3 ⚠️ 两份闭集必须同步(漏一处 = 静默失败)

意图的 `target` 闭集在**两个仓、两份代码**里各写了一遍:

| 位置 | 角色 | 现有值 |
|---|---|---|
| `oc-cockpit/panel/src/intents.ts` 的 `accept()` | 公网**早失败**第一道 | `{memory, team, project, goal}` |
| `one-creator/dumper/intents.py` 的 `TARGETS` | 私域**构造式白名单**第二道 | `{memory, team, project, goal, area}` |

`dumper/intents.py` 的注释已明写「与公网 contract 同步」。

> ⚠️ **当前私域领先公网一格(`area`)** —— 这是“只改私域”那一侧,
> 后果是公网早失败先拦(用户看到 400,**吵但安全**)。公网侧接上前坐这一格是预期内的。
> 反过来才致命:只改公网 → 面板收下意图、私域静默拒掉,用户看到的是
> 「提交成功但什么都没发生」—— **静默失败比报错危险得多**。

同类的"两处闭集"还有 `op`(`{upsert}`)与 `scope` 的 target 映射 —— 加任何新 target 时一并核对。

### 8.4 `materialize/` 与 `<x>-ops/` 的分野(为什么 goal 只有后者)

三张表都有 `core/`(声明),但另外两层**按需要而有,不按对称而有**:

| 层 | 什么时候该有 | team | project | goal |
|---|---|---|---|---|
| `materialize/` | **有东西要编译、要投影到手** | ✅ roster × 资源 × 手 的笛卡尔物化 → profiles | ✅ 投影到各手 `.oc/` 与规则文件 | ❌ **没有** |
| `<x>-ops/` | 有治理/体检工具 | ✅ checkup · routing · usage | ✅ checkup(ADR 0074) | ✅ 只有一个 validator |

**goal 什么都不物化** —— 它不投影到任何手,只被读:被 `validate_projects` 读来校验引用,
被 `gen-projects-view` 读来并进派生视图,被 `checkup.py` 读来算错配度。

所以 goal 的形校验住 [`goal/goal-ops/validate_goals.py`](../../goal/goal-ops/validate_goals.py),
**不是** `goal/materialize/model/` —— `goal/` 根本没有 `materialize/`(§ 见
[`declaration-modules.md`](declaration-modules.md) §6:goal 复用 project 那条管线,不建第二套);
`materialize/model/` 是 team/project 的 validator 位置。

> **这条是实施 B1 时创始人当场纠正的:**
> 建一个永远不会装编译器的 `materialize/`,是让**目录名承诺一个不存在的东西** ——
> 声明↔现实漂移的一种,而且是最阴的一种(它不报错,只是长期误导每个来读代码的人)。
> **对称是结果,不是目标。** 三表共用同一条纪律,不等于三表必须有同样多的目录。

于是 goal 的全部结构就两层:

```
goal/
├── core/                    声明
│   ├── goals.yaml
│   └── goals.schema.json
└── goal-ops/                治理工具
    └── validate_goals.py
```

**3-5 条声明不需要编译器。**

### 8.5 applier 复用纪律(不重写实现)

[`brain-mcp/app/declare_api.py`](../../brain-mcp/app/declare_api.py)
的模块注释把这条讲透了:

> **不重写实现**:两个工具直接调 `dumper/apply.py` 的 `_apply_project` / `_apply_team` ——
> 那里已经有全部该有的东西(声明层落盘 · 值域对账 · 单向门保护 · 校验红则整文件回滚 ·
> 保留注释的文本手术 · 派生视图重生)。bus 路径与隧道路径**共用同一份 applier**,
> 两条路不可能漂移。

`goal_upsert` **照抄这个形状**:薄 wrapper → `I.validate(...)` → `A._apply_goal(it)`。
不要在 MCP 层再写一份落盘逻辑。

## 9. 相关

- 决策史:[ADR 0069](../adr/0069-project-declaration-layer-three-tier-separation.md)
- 物化落点的既有定义:[per-project-home.md](per-project-home.md)(ADR 0039/0041,本文把它的
  "脑侧权威"重述为"Hermes 这只手的物化落点")
- 出境分级:[cross-domain-data-plane.md](cross-domain-data-plane.md)(ADR 0066,🟡 draft)
- team 侧的同构范式:[team-layout.md](team-layout.md) · [team-meta-model.md](team-meta-model.md)
- 第三张表:[goal-attention-layer.md](goal-attention-layer.md)(ADR 0073,🟡 draft)
- 谁来治理这三张表:[project-governance-loop.md](project-governance-loop.md)(ADR 0074,🟡 draft)
- 谁能远程唤醒治理者:[semantic-handbook.md](semantic-handbook.md)(`profile.ask` scoped Function,ADR 0079)
