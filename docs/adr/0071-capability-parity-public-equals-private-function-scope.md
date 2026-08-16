---
id: "0071"
title: "功能面对等:公网与私域功能 scope 完全一致,只有数据 scope 由 exposure 分级 —— 推翻 0063 裁决 E 的『双向范围只限 memory/team』与『公网不许凭空建项目』"
status: accepted
date: 2026-07-26
deciders: [founder, architect]
tags: [public-work-plane, capability-parity, intents, project, bus, security-boundary, glue-only]
decision: "确立**功能面对等原则**:公网工作面的【功能 scope】与私域**完全一致** —— 私域能做的,公网都能做;差异只允许出现在【数据 scope】(由 ADR 0066 的逐项目 `exposure` 分级决定看得到什么)。据此推翻两条**功能限制**:① ADR 0063 裁决 E『双向范围只限 memory/team 两样』—— `dumper/intents.py` 的 TARGETS 扩到 `(memory, team, project)`,公网可提交 `target=project` 的 upsert 意图建/改项目;② `dumper/apply.py::_require_known_slug` 注释里的『公网不许凭空建项目』—— 该门**保留但重新定性**:它不再是功能限制,而是与私域一致的**顺序要求**(先有项目再写记忆,同私域先 oc-init 再写 memory),挡的是 slug 笔误种出垃圾项目。落地点是 ADR 0069 的**声明层** `project/core/<slug>.yaml`(git 内,有 diff、过 CI、可 revert),而非直写 hermes-home —— 公网提交的项目因此**比旧路径更可审查**。**安全边界一条不放**:`SLUG_RE` 防路径穿越、构造式白名单、私域零入站端口、只走既有写入路径、公网绝不直投真相源,全部原样保留。**`exposure` 明确划归数据 scope**:公网意图**永远设不了它**(构造式白名单不 pick),新建项目一律落 `private`,已存在项目的 `exposure` 不被公网意图覆写 —— 单向门只在私域开。"
why: "创始人裁定:『公网的使用体验能力要和私域完全对齐,除了数据 scope,功能 scope 要完全对齐;不能上传 memory、不能新建 project 是肯定不行的。』第一性:公网工作面存在的意义是**让任意机器上的手与创始人本人都能真正干活**,而不是做一个只读橱窗 —— 功能上残缺的面板,用户会绕开它回私域,于是公网这条线的投入归零。审查现有阻碍后发现,挡路的两条**都不是安全边界,而是当时图省事的功能限制**:(a) 0063 裁决 E 的『只限两样』是**范围保守**,没有任何威胁模型要求项目创建必须留在私域;(b) `_require_known_slug` 的注释把两件事混在了一起 —— 它自陈理由是『memory_tools._project_file(create=True) 会 os.makedirs,一条意图就能种出任意名字的新项目目录』,但**路径穿越那一半早已由第一道 SLUG_RE 挡死**,剩下的『不许建项目』纯粹是功能限制;而一旦『建项目』本身是合法功能,makedirs 就是预期行为而非漏洞,前提只是名字受控 —— SLUG_RE 已经保证了。更关键的是 ADR 0069 引入声明层之后,落地点从『直写 hermes-home(无 diff、无 CI、无 review)』变成了『写 project/core/<slug>.yaml(在 git 里、过 project-validate CI、随时 revert)』——**公网建项目现在比过去私域自己 ensure() 还更可审查**,原先那条门守护的『名册不被污染』反而被更好地实现了。唯一坚持不对齐的是 `exposure`:它是**数据 scope 的控制器**且是**单向门**(ADR 0066:已出境的内容收不回来),而创始人的原话就把数据 scope 划在了对等范围之外 —— 故公网建的项目一律 private、已有项目的 exposure 不被公网触碰,漏配的后果保守而非泄漏。"
design_refs: ["project-declaration-layer", "cockpit-operations-hermes-backend"]
supersedes: null
superseded_by: null
depends_on: ["0062", "0063", "0069"]
related_to: ["0064", "0066", "0070", "0004", "0005"]
---

# 0071. 功能面对等(公网 ≡ 私域的功能 scope · 差异只在数据 scope)

> **一句话(Y-statement)**:在"ADR 0069 把项目名册做成了 git 内可审查的声明层、公网工作面
> 却仍只能提交 memory/team 两类意图"的 context 下,面对"创始人裁定公网功能 scope 必须与私域
> 完全对齐、不能建项目不能传记忆是不行的"的题,我们决定**确立功能面对等原则并推翻两条功能限制
> (0063 裁决 E 的『只限两样』· `_require_known_slug` 的『不许凭空建项目』),把公网建项目落到
> ADR 0069 的声明层**,放弃"用范围保守替代威胁建模",以达成**公网可真正干活 · 且因落声明层而
> 比旧路径更可审查**,接受**名册审查从『事前人手写』变为『事后 review + 可 revert』**,
> 且 **glue-only**(复用既有意图管道与声明层,不造第二条写通道)。

## 一、原则

```
功能 scope:公网 ≡ 私域        私域能做的,公网都能做
数据 scope:公网 ⊆ 私域        由 ADR 0066 逐项目 exposure 分级决定看得到什么
安全边界  :一条不放           与功能无关,不参与"对齐"
```

**判据**:遇到一条"公网不能做 X"的规则,先问它属于哪一类。
- 属**安全边界**(防路径穿越 / 防越权 / 防注入)→ 保留,且应写清威胁模型。
- 属**数据 scope**(看得到什么、内容出不出境)→ 保留,由 exposure 管。
- 属**功能限制**(纯粹"不让做")→ **删掉**。范围保守不是安全,它只是把成本转嫁给用户。

## 二、推翻了什么

| 旧规则 | 出处 | 性质 | 处置 |
|---|---|---|---|
| 双向范围只限 `memory` / `team` | 0063 裁决 E | 功能限制 | **推翻** → `TARGETS` 加 `project` |
| 「公网不许凭空建项目」 | `apply.py::_require_known_slug` 注释 | 功能限制(混在安全门里) | **重新定性**:门保留,但它是**顺序要求**不是功能限制 |
| 「公网只收推荐,不做裁决」(team) | 0064 | 功能限制 | **推翻** → 公网**直接改** `team/core/{resources,roster}.yaml` |

`_require_known_slug` 这条最值得说清楚:它自陈的理由是"`os.makedirs` 能种出任意名字的
新项目目录"。但**路径穿越那一半早已由第一道 `SLUG_RE` 挡死**;剩下的"不许建项目"是纯功能
限制。一旦"建项目"是合法功能,`makedirs` 就是预期行为而非漏洞。

保留这道门的**新理由**:memory 意图带一个不存在的 slug,绝大多数是**笔误**;默许它自动建
项目会种出一堆名字相近的垃圾。而建项目现在已有显式意图,不需要靠 memory 的副作用来建。
**这与私域完全一致** —— 私域也是先 `oc-init` 再写 memory。所以它不破坏功能对等。

## 三、安全边界(一条不放)

- `intents.SLUG_RE` —— 防路径穿越(slug 一路流到 `os.path.join` + `makedirs`)
- **构造式白名单** —— 只有显式 pick 的字段能活下来,多带的一律进不去
- 私域零入站端口 · `push`/`pull` 都由私域发起 · 公网不持私域凭据(ADR 0062)
- 只走既有写入路径,不自建第二条写通道
- 公网写的是**提案**不是真相;私域 `apply` 是唯一落地点

## 四、`exposure` 明确划归数据 scope

公网意图**永远设不了 `exposure`** —— 构造式白名单不 pick 它,天然挡住。

| 情形 | 结果 |
|---|---|
| 公网新建项目 | 一律落 `exposure: private` |
| 公网改已有项目 | 保留既有 `exposure`,**不被覆写** |
| 翻 `public` | 只能创始人在私域改 |

理由:`exposure` 是**单向门**(0066:已出境的内容收不回来),而创始人的裁定把数据 scope
划在对等范围之外。漏配的后果保守而非泄漏。

## 五、落地点:声明层,不是 hermes-home

```
公网 target=project 意图
  → 私域 apply.py::_apply_project
    → 写 project/core/<slug>.yaml        ← ADR 0069 声明层:在 git 里
    → 重生成 project/.gen/projects.v1.json
    → projects_registry.ensure(slug)     ← 物化层身份(无 local_workdir:公网不该知道私域路径)
```

**这是本 ADR 最反直觉、也最重要的一点**:开放公网建项目**提高**了可审查性。
旧路径(私域 `ensure()` 直写 hermes-home)无 diff、无 CI、无 review;新路径落在 git 里,
过 `project-validate` CI(schema · 文件名=slug · 闭集 label · board 唯一 · team project 轴对账),
且随时 `git revert`。

`category` / `division` 在落地前对账值域(`project/core/labels.yaml` 与
`team/core/labels.yaml`),不合法即拒 —— 免得公网塞进一个值让 CI 事后变红。

## 五二、team:公网直接改声明源(推翻 0064「只收推荐」)

创始人裁定「team 可以直接改,和私域直接对齐」。私域怎么改 team(team-builder 编辑 yaml),
公网就怎么改 —— 不再落 `.oc-suggestions.json` 推荐台账。

```
target=team · scope=resource → team/core/resources.yaml
target=team · scope=role     → team/core/roster.yaml
content = 该条目的 YAML 映射体(不含 name;name 从 slug 来,单一身份源)
```

**安全不靠「不让写」,靠既有的 as-code 闸**:

```
写入 → 跑 team/materialize/model/validate_roster.py → 红则**整文件回滚 + 拒绝意图**
```

`validate_roster` 查 schema / selector 键 / 资源存在 / 硬轴显式 / card↔string 同源 /
路由无环 等 8 类不变式 —— **比任何手写字段白名单都严**,且它本就是 CI 用的那一把。
实测已证:一条无人 binding 的孤儿 skill 直接被 E5 拦下并回滚。

### 两个实现约束(都是踩出来的)

1. **必须做保留注释的文本手术,不能 yaml round-trip**。`safe_load` + `safe_dump` 会把
   `resources.yaml` / `roster.yaml` 里**上百行承载设计理由的注释全部吃掉**。
   代价:被更新的**那一条**自身的行内注释会丢 —— diff 里看得见,由 review 兜。
2. **只刷 `roster.v1.json`,不刷 `portal.json`**。portal 除声明外还聚合**运行态**
   (各 profile 待晋升 skill、建议台账)—— 在拿不到那些数据的机器上重生会把
   `candidates` / `pending_*` **清零**(实测:18 条 candidates 直接消失)。它归
   `install-team.sh` 在宿主上刷。

## 六、后果

- **收益**:公网工作面可真正干活(建项目 + 写记忆);名册审查路径不降反升;
  意图管道从"两样"变成可扩展的能力面,后续加 squad / 看板控制态(ADR 0070)是同一套机制。
- **代价 / 边界**:名册审查从"事前"变"事后 review + revert";公网机被攻陷时攻击者可提交
  项目提案(受 SLUG_RE + 值域校验 + 私域把关,且全部留 diff)。
- **未做**:`squad` 与看板控制态的对等(前者 0066 ④、后者 0070 草案)。

> **2026-07-26 修正(ADR 0072 终态)**:本节原写着两句现已作废的话 ——
> 「私域 `apply` 仍需触发,公网提交到落地之间有人工延迟」与「已由 `dumper/cron.sh` 补上」。
> 隧道方案下 **根本没有待 apply 的队列**:面板点一下就是 `POST /mcp` 直接调私域工具,
> 200 applied 当场生效,拒绝则 422 带真实理由。而 `dumper/cron.sh` 已于同日退役、拒绝执行。
> 两句一并删掉 —— 问题没了,就不该再留着它的解法。

## 七、契约交接

`dumper/intents.py` 是**私域权威**,oc-cockpit 的 `contract/intent.ts` 照抄它
(那边刚做过"意图契约照抄私域权威"的修正)。本 ADR 改的是权威侧,公网侧需跟进:

```ts
export const INTENT_TARGETS = ["memory", "team", "project"] as const;
// project: slug 必填 · content(=description)必填 · 可选 title/category/division
// team   : scope ∈ {resource, role} 必填 · slug(=条目 name)必填 · content = 条目 YAML 体
// exposure 不在契约里 —— 公网设不了(ADR 0071 §4)
```

⚠️ **不兼容变更**:`target=team` 现在要求 `scope ∈ {resource, role}`。旧的
`scope=project` 的 team 意图会被拒(带清楚理由)。bus 是覆盖式写,陈意图不积压。
