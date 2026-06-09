# One-Creator — 工作原则(每次会话第一道门)

One-creator 是一人公司的 AI 操作系统:自己不造轮子、不具体执行,只在协议三角
(AG-UI/MCP/A2A)上做一层薄 glue,把 Hermes(大脑)+ hermes-webui(看板)+
开源的手(Claude Code 等)+ 大脑记忆(`hermes-home`,git 备份到 one-creator-notebook)缝起来。

## 使命
做一个让自己能力持续放大、且永不被任何具体技术锁死的工具。
放大 = 复利积累;不锁死 = 思维资产可移植、执行层随时可换。

## 总纲:glue-only
能用开源就极大限度复用,自己只写让流程跑通的 glue;任何"自研一个模块"的冲动,
先停下来找开源件,万不得已才造轮子。

## 记忆分层(大脑当索引,不是仓库)

不是所有手的决策/记忆都塞进大脑。大脑记忆(`hermes-home/memories` 的 MEMORY.md / USER.md)是
**有界、精选**的快照(Hermes 每轮注入系统提示、有字数上限),只放:跨项目长期有效的高层事实、
用户画像、全局约定,以及**指针**——指向详情在哪。详情各归其位:
- project 级关键决策 → 该项目**自己的 repo**(随代码走,不进大脑)
- 每只手的原生记忆   → 各自项目内的位置;大脑不强行合并
- 对话/运行细节       → `hermes-home/memories/runlogs/`(runlog-export 自动抽取 + 自动 git)

只有"会改变未来跨任务决策"的高价值结论才**上浮**进大脑(例:某只手在某条件下不可靠、
某约定全局适用、用户的硬偏好);其余留在原文件,大脑用指针引用。**联邦记忆,引用而不吞并。**

## 多项目组织:一个脑、N 个 workspace + 两层记忆

**三层别混(成本/数量天差地别):**
- **Hermes 实例** = 整套常驻服务 → **永远只有 1 个**,不为任何项目重启。
- **profile** = 大脑的身份/记忆包(SOUL+MEMORY+skills+sessions+凭证)→ **默认 1 个**,只有"换一顶帽子"(不同身份/模型/凭证)才加。⚠️ profile 是**状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏),真隔离靠 sandbox / terminal.cwd 纪律或独立实例。
- **workspace** = 当前工作目录(= 某个项目 repo,`terminal.cwd`)→ **每项目 1 个**,webui 里随手切。**切 workspace = 同一个脑换个目录干活,不是开第二个脑。**

→ **多项目用 workspace(每 repo 一个),不用 profile;profile 只为换身份。** "每项目一个 Hermes/profile" 是反模式(浪费 + 杀掉跨项目复利,且被社区/维护者实践推翻)。

**两层记忆(全行业一致 —— Cline/Continue/OpenHands/Mem0/Letta + Hermes 维护者都这么切):**
> **全局/共享层**(你是谁、偏好、跨项目约定、可复用 skill)+ **每项目/隔离层**(项目上下文、代码、决策、会话),**冲突时项目层优先**。

落地到 one-creator(谁放哪):

| | 全局/共享(跟你走) | 每项目/隔离 |
|---|---|---|
| 内容 | 用户画像、偏好、跨项目约定/教训、可复用 skill/tool/config | 项目上下文、代码、决策、会话、进度 |
| 放哪 | `hermes-home/memories`(USER.md/MEMORY.md/runlogs)+ **one-creator repo**(声明的 skill/tool/config) | `oc-hands-workspace/<project>/`(代码 + 决策 + repo 内 AGENTS.md 上下文)+ 各自 session |

**反模式:** ① 每项目一个实例/profile;② 以为 profile 能隔离文件系统;③ 把项目细节灌进全局 MEMORY(跨项目污染——头号反模式)。

## 跨机协作:CC(Ubuntu)设计 ↔ Codex(Windows)执行(git 当总线)

凡"一台机设计、另一台机执行"的跨机任务,按 [`docs/cc-codex-collab-standard.md`](docs/cc-codex-collab-standard.md):
- **Ubuntu = 主控/开发机**:CC + Hermes + one-creator 开发,**设计权威 + repo 权威**(出 spec、写文档、commit、push)。
- **Windows = 工作/执行机**:Codex 辅助,装 app/登录态/四层 MCP,**只 `pull` 最新文档照做**;对 repo **只读**(皇冠明珠机不给 push 权)。
- **介质 = git(one-creator repo)**:两机不互 SSH、不共享盘,只经 git 交接;文档是唯一契约。
- **文档铁律**:跨机 runbook 里 **CC 侧 prompt 与 Codex 侧 prompt 物理分开、各自整段贴给对应 agent**,不混写。
