> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# Notebook 知识中枢 — 设计记录

> ⚠️ **部分已被 2026-06 迁移反转**:本文「notebook 不分仓、物理塞 `hermes-home/notebook`」的结论(见下方)
> **已作废** —— notebook 已迁出成 one-creator 一级目录 + 独立 repo `CarterShi01/notebook-manager`,
> 由 notebook-manager profile 维护。最新事实以 [`notebook-migration.md`](./notebook-migration.md) 为准。
> 本文「壳/存储/分层(素材→蒸馏)/event-sourcing」其余部分仍有效。

> 本文是一次设计讨论的固化:**你的想法梳理 + 讨论结论 + 给出的方案**。
> 标注 ✅已定 / 🔵推荐待拍板 / 🟡已设计未落地 / ⬜未做,便于区分状态。

> **姊妹篇**:本文定**壳/存储/event-sourcing**(笔记放哪、什么格式);
> 「LLM 怎么基于笔记学习/总结/自我进化」的**学习回路**见 [`notebook-learning-loop.md`](./notebook-learning-loop.md)
> (§3.6 逼近引擎 / 上浮 的算法落地,经一轮 deep-research 核查综合)。

> ⚠️ **范围收敛(2026-06,后于本文的决定)**:notebook **回归纯个人笔记**。早期把「项目内容 + 各手协作上下文 + 项目级 event-sourcing」放进 notebook 的设想**已废**——**项目只在项目 repo**(`AGENTS.md` / `docs/adr/` / 代码 + Kanban)。
> **本文以下章节作废**:§2「成为各手交互信息的场所」;§3.4 + §4 的 `projects/<p>/roles/.../events/` 树;§3.5 / §3.6 的**项目级** event-sourcing / converge-per-project。
> **仍有效**:§3.1 格式、§3.2(+ 最新「Obsidian 主力 + SilverBullet 只读」)、§3.3 同仓、§3.8/§3.9 多模态分层/分阶段、§5 git 同步。
> 学习回路改为**只在个人知识上跑**(见 [`notebook-learning-loop.md`](./notebook-learning-loop.md) 顶部)。

---

## 1. 背景与目标

one-creator 需要一个**知识中枢(notebook)**:人(CEO)、手(各 agent)、脑(Hermes)共读写的
持久知识库。它是大脑的「磁盘」——与作为「内存」的 `hermes-home/memories`(有界、精选、每轮注入的索引)
互补:**内存放指针,磁盘放详情,引用而不吞并**(见 `../CLAUDE.md`)。

第一硬需求:**Hermes 能直接读**。由此推出格式与一系列选择。

---

## 2. 需求分析(你的想法梳理)

把你抛出的点收拢成一组连贯需求,并附我的分析:

| 你的想法 | 拆解后的需求 | 分析 |
|---|---|---|
| Notebook 引入大脑,外连可以拿到 | ① Hermes 直接读 ② 外连可达 | ①→纯文件格式;②→自托管 web 或 git sync(拉开壳的差距) |
| 成为各手交互信息的场所,每手持上下文 | 手在此读写各自上下文 | 落点 = `projects/<p>/roles/<角色>/` |
| 项目-角色二级划分;我是 CEO,输入是 event decision | 二级层次 + event 为输入单元 | event 成为核心抽象的由来 |
| 以 event 为核心抽象,可维护的数据结构 | event-sourcing:只追加,状态=fold(events) | 见 §3.5;这是"可维护"的根 |
| 学习成长/想法感悟;老笔记打通迁移 | 非项目型 event + 迁移路径 | `growth/`;纯 md 是迁移成本最低的目标格式 |
| 项目管理是一级目录;整 note 一级目录上 git | `projects/` 为一级目录;整库版本控制 | 见 §4、§5 |
| 未来跨项目、跨笔记知识工程 = knowledge hub | 同一个 graph 上做知识工程 | →必须单一 vault,项目是其中的文件夹(§3.4) |
| 逼近引擎:评估向目标逼近的方法论,给下一步 5 步 | 一个引擎 + 一个 skill | 见 §3.6;抽象 = gap 函数 + 步骤生成器 + 轨迹分析 |
| 项目有模板;能力边界有模板(skill/agent/tool 清单) | 项目模板 + 能力模板,正交配置 | 见 §3.7 |

---

## 3. 关键决策与结论

### 3.1 格式 ✅已定
纯 **CommonMark markdown + YAML frontmatter + `[[wikilink]]`**。理由(第一性):
被锁死/解锁的是**磁盘上的数据格式**,不是编辑器。一旦是纯 md——Hermes 直接读、git 直接备份、
编辑器随时可换。**先定格式(资产、要稳定),编辑器只是上面一层薄壳(可换、是细节)。**

### 3.2 壳(编辑器/服务端)✅已定:SilverBullet(文本层)
格式已定,壳只是上层。第一轮调研 6 款后的结论(第二轮加入多模态后仍成立,见 §3.8):

| 壳 | 开源 | 纯 md 落盘 | 外连可达 | 跨项目查询引擎 | 模板 | 契合 docker/git 栈 | 维护 |
|---|---|---|---|---|---|---|---|
| **SilverBullet** | ✅ MIT | ✅ | ✅✅ 自托管 web,浏览器/手机直达 | ✅✅ Space Lua + 对象查询 | ✅ | ✅✅ 加 1 容器进 compose | 🟢 v2 活跃 |
| Obsidian | ❌(闭源 App,2025-02 起全免费含商用) | ✅ | 🟡 git/付费 Sync | ✅ Bases/Dataview | ✅ Templater | 🟡 GUI 另开 | 🟢 |
| Foam | ✅ MIT | ✅ | 🟡 仅 git | 🟡 弱 | 🟡 | ✅ VSCode+git | 🟡 慢但在 |
| neovim(telekasten/obsidian.nvim) | ✅ | ✅ | 🟡 仅 git | 🟡 | 🟡 | ✅✅ 纯 CLI | 🟢 |
| ~~Logseq~~ | 🟡 | ❌ 转 SQLite DB 版,专有 schema | — | — | — | — | **出局:背离纯 md** |
| ~~Dendron~~ | ✅ | ✅ | — | — | — | — | **出局:2023 起停更** |

**推荐 SilverBullet 为主**:唯一原生命中「外连可达」(自托管 web、纯 md 落盘),Lua+对象查询是
knowledge hub / 逼近引擎仪表盘的最佳底座,MIT 开源,且**加第 4 个容器进现有 docker-compose**、
和 webui 同运维模型——最 glue-only。代价:web app 手感、v2 较新、`${lua}` 仪表盘页带脚本噪声(普通笔记仍干净)。
**备选**:要顶级编辑体验走 Obsidian;要零新增运维走 Foam。

> 第二轮深度调研(加入「多模态 + 用 LLM 自我进化 skill/idea」)进一步确认 SilverBullet 为**文本层**之选;
> 多模态不靠换工具,而靠**分层架构**——见 §3.8。落地用 glue-only 分阶段——见 §3.9。

### 3.3 仓库组织 ✅已定(你拍的)
**notebook 不分仓,作为一级目录塞进现有 `one-creator-notebook` 仓**(物理即 `hermes-home/notebook/`)。
心智模型:**`hermes-home` ≈ 大脑 CPU 的内存,`notebook` ≈ 磁盘**——同一块物理存储(同一个仓),两种角色。

> (讨论中曾提出"分独立第 4 仓"以彻底隔离索引/仓库;你权衡后选同仓 + RAM/磁盘分层,更简单。已采纳你的决定。)

**手怎么读到(不碰大脑私物)✅已做**:notebook 物理虽在大脑 home 里,但 `docker-compose.yml`
把 `./hermes-home/notebook` 单独以**顶层 `/notebook`** 挂进 agent/webui → 手(CC)经 `/notebook`
干净读写,**不必穿过 `/home/hermes/.hermes`**(那里有 `.env`/凭证/`sessions`/`kanban.db`)。
挂顶层(非 `/workspace/notebook`)是为避免在宿主 `oc-hands-workspace` 造空挂载点。
**于是「同仓免费备份」与「手干净访问」兼得**——这也是"物理挪到 oc-hands-workspace"做不到的
(挪出去就脱离 one-creator-notebook 工作树,蹭不到现成备份 cron)。

### 3.4 Project 目录 ✅已定
`projects/` 是 **notebook 内部的一级目录**,不单独成仓、不脱离 notebook。理由:跨项目知识工程要求
所有项目在**同一个 graph/vault** 才能互相 `[[link]]`、被一条查询一次扫到。拆独立仓 = 断图。

**两个海拔(别和代码混):**

| | `oc-hands-workspace/<项目>/`(另一个仓) | `notebook/projects/<项目>/`(这里) |
|---|---|---|
| 装什么 | 能跑的:源码、可执行产物 | 为什么:goal/decision/event/沉淀 |
| 谁读 | 手 执行 | CEO + 逼近引擎 推理 |
| 互联 | — | frontmatter/`[[link]]` 指向代码仓路径/commit |

### 3.5 Event 抽象 🟡已设计(骨架已落 templates/)
**event-sourcing**:知识库真相来源是一条**只追加的 event 流**;项目状态 = `fold(该项目所有 event)`,
不手写维护两份真相。schema(见 `notebook/templates/event-template.md`):

```yaml
id: YYYY-MM-DD-HHMM-slug   # 时间戳+slug,天然有序、可链接、唯一
type: decision            # decision|insight|learning|dispatch|result|blocker|milestone|convergence-plan
project: ""               # 一级维度
role: ""                  # 二级维度
actor: ceo                # ceo / 某只手
status: open              # open|done|superseded —— 折叠的支点
links: []
```
设计要点:① 不可变(状态是算出来的);② 维度在 frontmatter 不在路径(同一 event 可任意重投影);
③ status 让"折叠出当前状态/保留历史不污染现状"成立。

### 3.6 逼近引擎(发动机)🟡已设计(未建 skill)
抽象:**项目 = 朝 goal 移动的轨迹;event 流就是轨迹;逼近 = 缩小"当前投影状态"与"goal"的 gap。**
引擎 = 对 event 流做 fold 的纯函数:
```
converge(project):
  state  = fold(project.events)               # 现在到哪了
  gap    = project.goal − state               # 还差什么
  steps  = generate(gap, project.capabilities)# 仅"能力边界内"的动作
  ranked = score(steps, leverage=gap缩减/成本)
  health = trajectory_check(events)           # 方法论体检:在收敛还是空转?
```
**两层抽象**:① 对象层=下一步×5(gap 缩减);② 元层=方法论体检(从 event 流算推进/回滚比、blocker
复发、cycle time → 空转就多一条"换方法"的 meta 步骤)。
**落地为 skill `/converge <项目>`**:输出 5 步 + 方法论判定,并**写回一条 `convergence-plan` event**闭环
(引擎自身也进轨迹,下次体检评估上次计划兑现没)。

### 3.7 模板 🟡已设计(骨架已落 templates/)
两套正交字段,挂在 `_project.md`:
- **项目模板(type)**:goal 形状、预期 event 类型、收敛节奏。例「读一本书」也是一个项目。
- **能力模板(capabilities = 能力边界)**:`{skills[], agents[], tools[]}` 三类清单。正交项目配不同清单;
  同时是引擎 `generate(gap, capabilities)` 的约束——**引擎只提清单内能做的步骤**,天然防越界。

### 3.8 多模态与分层架构(第二轮深度调研结论)✅已定方向
加入「多模态(表格/图片/视频)+ 未来用 LLM 自我进化 skill/idea」后做了第二轮深度调研。核心结论:
**没有单一工具能同时满足全部硬条件。** 生死线是**落盘格式**——能玩好多模态/画布的全用**专有二进制/DB**,
Hermes 读不了 → 撞 #1 出局;保住 plain-md 的把多模态当**附件/链接**。二者互斥。

落盘格式横评(决定 agent 能否直读 = 生死):

| 工具 | 落盘 | agent 直读纯文件 | 多模态 | single-source | 开源 | 判定 |
|---|---|---|---|---|---|---|
| **SilverBullet** | 纯 md(SQLite 仅索引) | ✅ 文件即真身 | 图/附件 + agent 转写 | ✅ 真单源 | MIT | **✅ 文本层最佳** |
| Wiki.js | PG 为准 + git md 镜像 | 🟡 读的是同步副本 | ✅ 图/视频 + S3/MinIO | 🟡 DB 为准 | AGPL | 🟡 次选(重、回引同步) |
| Obsidian | 纯 md | ✅ | 图 + s3 插件 | ❌ 多副本 | ❌ | 弃单/弃开源才选 |
| AFFiNE / AppFlowy / AnyType | 专有二进制/CRDT | ❌ 只能 lossy 导出 | ✅✅ 文档+白板+DB 最强 | local-first | 开源 | **出局(读不了)** |
| Trilium / memos / Docmost | DB(SQLite/PG) | ❌ | 中 | 服务器 | 开源 | 出局(读不了) |
| Outline | PG + 强制 S3 | ❌(经 API) | 外链嵌入 | DB | ❌ BSL | 出局 |

**真正的答案 = 分层架构,不是换工具**(被开源项目 SwarmVault 验证 —— 它就是「纯 md + git + ffmpeg/Whisper 转写 + MCP」):

| 层 | 放什么 | 用什么 |
|---|---|---|
| **文本/结构层** | 笔记、event、转写文本、frontmatter、双链 | SilverBullet(单源)/ 纯 git-md;Hermes 直读直写、git 版本化 |
| **二进制层** | 图片/视频/大文件 | MinIO/S3 对象存储(或 git-LFS);笔记里只放**链接 + 缩略图** |
| **理解层** | 让 LLM「看见」多模态 | **agent 侧**:视觉模型描述图片、Whisper 转写音视频 → **文字回写进 md 语料** |

**视频的影响**:视频恰是「压垮单一工具」的稻草,反而逼出分层——任何 notebook 都不该存视频(git 撑爆),
视频 = 对象存储 + 转写。接受这点后 notebook 只需扛文本 + 图片嵌入 + 链接,SilverBullet 够用。
**所以视频不改 notebook 选型,只在旁边加一条「对象存储 + 转写」管线。**

### 3.9 落地策略:glue-only + 分阶段(SilverBullet + SwarmVault)✅已定
**SwarmVault 与 SilverBullet 无任何关系**——两个独立开源项目(不同作者、非 fork),
只是**共用 plain-md + git 地基**,因而**可组合、可丢弃、可替换**:
- **SilverBullet** = 给人用的编辑器 / 单源服务器(文件即真身)。
- **SwarmVault**(MIT、niche/新)= 给 agent 用的**摄入/转写**管线(视频→ffmpeg→Whisper、图→视觉、PDF→抽取)+ 自带 MCP。
  当**蓝本 / 可借用组件**,**不是地基**(其转写逻辑也可自己写成一个 Hermes 技能替代)。

**同时用两者必须守的 4 条纪律**(否则多个写者打架):
1. **划写区**:SwarmVault 只写 ingest/transcript 子目录(append-only、机器拥有);人/SilverBullet 编辑策展笔记;
   event 各自追加。**别让两个进程改同一文件**(event-sourcing 天然帮忙:不同文件名)。
2. **单一 git 权威**:只留一个提交者——保留现有 `backup.sh` cron,**关掉 SwarmVault 的 `--commit`**(二选一,别都自动提交)。
3. **SwarmVault 只用「摄入/转写」层,别开它的 agent/MCP 层**——那与 Hermes 重叠,**大脑只能有一个(Hermes)**。
4. **二进制进对象存储,不进 git**。

**分阶段(YAGNI:先不做太多开发)**:

| 阶段 | 上什么 | 触发条件 |
|---|---|---|
| **Phase 1(现在)** | 只上 **SilverBullet** 指向现有 `/notebook` | 立刻——覆盖文本/表格/**图片**(SB 本就行) |
| **Phase 2(以后)** | 加 **MinIO + 转写**(SwarmVault 或一个 Hermes 技能) | **等真有视频/大量多模态**再加 |

plain-md 地基保证 **Phase 2 晚加和早加成本一样** → 现在不必为还没有的视频先扛复杂度。

**「等开源成熟直接换」的保险**:承重墙永远是「**plain md 文件 + git**」;SilverBullet / SwarmVault 都当**可替换件**,
胶水**别硬绑某工具的非可移植特性**(SilverBullet 的 Lua 仪表盘、SwarmVault 的图结构)——那些当锦上添花。
如此换工具近乎零迁移。

---

## 4. 目录结构(✅已落地)

物理位置:`hermes-home/notebook/`(= `one-creator-notebook` 仓内一级目录)。

```
notebook/
  README.md                          # vault 总览 + RAM/磁盘 + event-sourcing 说明
  projects/                          # 一级:项目域(同一 graph → 跨项目 [[link]])
    monge-ai/
      _project.md                    # goal + type + capabilities(带 ← 标记待你补全)
      roles/{orchestrator,architect,backend,qa,mongolist}/_context.md   # 每只手上下文落点
      events/2026-06-06-0000-seed-example.md   # 示例 event(展示命名+schema,可删)
  growth/README.md                   # 学习成长/想法感悟(非项目型 event)
  knowledge/README.md                # knowledge hub:event 折叠出的跨项目知识
  templates/{event,project,capability}-template.md   # 三套模板
  daily/README.md                    # (可选)按天 event 日志入口
```
(monge-ai 的角色取自 team 花名册 `team/roster.tsv`。)

---

## 5. Git 同步机制(✅已建)

notebook 搭**现有的 hermes-home 备份顺风车**,无新增机制:

1. **`hermes-home/.gitignore`** 是 default-deny;已加 allowlist `!/notebook/` → notebook 进入跟踪。
2. **`hermes-home/scripts/backup.sh`** 用 `git add -A` → 自然带上 notebook,有改动则 commit + push 到 `one-creator-notebook`。
3. **Hermes 原生 cron `hermes-home-backup`**(`*/10 * * * *`、`no_agent`、零 LLM)按时触发 backup.sh。

→ 你在 notebook 里的任何改动,**10 分钟内自动 commit + push**,与 RAM/磁盘同仓模型一致。
(密钥/锁文件仍被 .gitignore 排除;推送凭证是 `.git/config` 里的限权 PAT,`.git` 不进备份。)

---

## 6. 状态总览 / 后续(本次未做,留待你拍板后再推进)

| 项 | 状态 |
|---|---|
| 格式、仓库组织、Project 目录、目录骨架、git 同步 | ✅ 已定/已落地 |
| 手访问:`/notebook` 挂载(agent+webui),不碰大脑私物 | ✅ 已落地(docker-compose.yml) |
| 壳选型 = SilverBullet(文本层) | ✅ 已定(§3.2) |
| 多模态走分层架构(文本/二进制/理解三层) | ✅ 已定方向(§3.8) |
| 落地策略 = glue-only + 分阶段 + 4 条纪律 | ✅ 已定(§3.9) |
| event schema / 项目·能力模板 | 🟡 骨架已落 templates/,待实际使用打磨 |
| 逼近引擎 `/converge` skill | ⬜ 仅设计,未建 |
| **Phase 1**:SilverBullet 进 docker-compose(钉 2.8.1 digest)指向现有 notebook(`/space`),localhost:3000 | ✅ 已落地(docker-compose.yml + README + .gitignore 排除 SB 产物) |
| **Phase 2**:MinIO 对象存储 + 多模态转写(SwarmVault 或 Hermes 技能) | ⬜ 等真有视频/多模态需求再做 |
| monge-ai 的 `_project.md` 补全 + `monge-ai-caps` 能力清单实例 | ⬜ 待你补 |
| 老笔记迁移 | ⬜ 未做 |

---

## 附:调研来源

**第一轮(壳选型):**
- [Logseq DB 版(SQLite,非纯 md)](https://github.com/logseq/docs/blob/master/db-version.md)
- [Dendron 仅维护模式](https://github.com/dendronhq/dendron/discussions/3890)
- [SilverBullet(MIT,自托管,Space Lua)](https://github.com/silverbulletmd/silverbullet) · [官网](https://silverbullet.md/)
- [Obsidian 商用免费 + Bases](https://obsidian.md/help/teams/license)
- [Foam](https://github.com/foambubble/foam) · [telekasten.nvim](https://github.com/nvim-telekasten/telekasten.nvim) · [obsidian.nvim](https://github.com/epwalsh/obsidian.nvim)

**第二轮(多模态 + 分层架构):**
- 架构蓝本:[SwarmVault(MIT,纯 md+git+ffmpeg/Whisper 转写+MCP)](https://github.com/swarmclawai/swarmvault) · [Karpathy LLM-Wiki(git-md 语料)](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) · [DiffMem(git 做 agent 记忆)](https://github.com/Growth-Kinetics/DiffMem)
- agent 接入:[silverbullet-mcp](https://github.com/Ahmad-A0/silverbullet-mcp) · [silverbullet-ai](https://github.com/justyns/silverbullet-ai)
- 候选落盘格式:[Wiki.js git 存储](https://docs.requarks.io/storage/git) · [AFFiNE YJS 格式 / affine-reader](https://github.com/toeverything/affine-reader) · [TriliumNext document.db](https://docs.triliumnotes.org/user-guide/advanced-usage/database) · [Outline 自托管(PG+S3,BSL)](https://github.com/outline/outline/discussions/5106)
- 二进制存储:[obsidian-s3](https://github.com/ttax00/obsidian-s3) · [git-lfs](https://git-lfs.com/) · [GitLab 对象存储](https://docs.gitlab.com/administration/object_storage/)
