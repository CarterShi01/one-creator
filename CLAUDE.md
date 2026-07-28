# One-Creator — 工作原则(每次会话第一道门)

One-creator 是**超级个体的上下文操作系统**(一人公司只是它的一个场景):自己不造轮子、不具体执行,
只在协议三角(AG-UI/MCP/A2A)上做一层薄 glue,把 Brain MCP(中央控制内核)+
Hermes(资源管理脑/平级 Agent/可选协调者)+ hermes-webui(Kanban 原生工作面)+
开源的手(Claude Code 等)+ 联邦记忆(`hermes-home`,git 备份到 one-creator-notebook)缝起来。

## 使命
One-Creator 是**超级个体的上下文操作系统**。

第一性:AI 会把单点问题、专精人才**完全稀释**——任何"专精"都能被 agent 按需复现,当专家不再是护城河。
唯一没被稀释的轴,是**在人与 agent 协作的每一道边界上管理上下文**的能力。故本质一句话:
**一切最终落在上下文管理。**

超级个体的上下文无界膨胀,而它必须同时喂给两个吸收力有限的接收者,**两种分辨率**:
- **人**:带宽固定,要"少"——压到 exception-first、一眼可决。
- **agent**:给太多会在海量信息里**捞不到最核心的意图、被淹没**,给太少会跑偏——要**意图保真**,
  裁到核心意图最显著、恰好不失真。

同一个操作(把上下文裁到匹配接收者的吸收上限、且意图最显著),两种目标分辨率。整个 OC = 一台
**上下文编译器**:给定接收者(人 or agent)+ 任务,编译出恰好保真、恰好不淹的上下文;
cockpit / gate / projection / 记忆分层都是它的部件。

**放大的新定义 = 降低边界熵。** 算力/agent 廉价充裕后,瓶颈从"能不能做完"移到"人机边界上的熵";
压住这道熵,有效带宽才在别人溺水时还涨。故放大 ⊂ 上下文管理,不再是"多开手";复利仍在,
但复利的是**被管理好的上下文**。

**不锁死** 不变:思维资产可移植、执行层随时可换。

**创业只是一个输入场景**(原 OPC):按"一切皆项目"(ADR-0065),它与个人成长、笔记、日常平级,
都是同一台编译器的不同输入。顶层是超级个体本身,OPC 降为子项。

## 总纲:glue-only
能用开源就极大限度复用,自己只写让流程跑通的 glue;任何"自研一个模块"的冲动,
先停下来找开源件,万不得已才造轮子。

## Task Plane(P1-P8 协议/Store/Binding/Direct/Hermes/Cockpit/Records 已落,尚未部署)

Task 是 Goal/Project 与 Team/Infra 的运行时接合点,规范核心直接采用 A2A 1.0。默认拓扑是经
Brain MCP 共享协议与状态的**平级 Agent**:自建自做、平级委派、按需协调同为一等模式。

- **Brain MCP** = 中央协议/身份/权限/Task/Context/Event 控制内核,**不是中央规划智能**。
- **Hermes Agent** = 与 CC/Codex 平级的 Agent;只有某个 Task/Context 显式选择时才当 coordinator。
- **Hermes Kanban** = 可选 execution backend;内部 Card/Run/DAG 不等于系统级 Task。
- **Task authority** = Brain-owned 本地 Task 住 Brain MCP Task Store;远端 A2A Task 仍归远端 server。
- **五域** = Goal(为什么)→Project(归属)→Task(做什么),Task 引用 Team(谁做)×Infra(靠什么跑);
  其它域不回写 `tasks[]`。

当前生产仍走 Hermes Card + `work_*` + Cockpit RunProjection;不得按“Task Plane 已上线”推理。
已落的 `task/` contract、Infra provider、Brain Task Store/Policy、scoped `task_*` MCP binding、
P6 Hermes adapter、P7 Cockpit TaskProjection 与 P8 Task receipts 尚未部署到生产实例;
P5 已证明 Hermes 不可用时 self/peer/follow-up/restart 主路。
P6 写路径仅在 orchestrator 与 no-agent housekeeping 以 `OC_TASK_ENABLED_BACKEND_REFS` 显式开放,
thin 面保持关闭;
Cockpit 生产仍未切到 TaskProjection;legacy Card 只做虚拟投影、不批量复制。P8 只把 terminal Task
编成 metadata-only Record/记忆候选,不复制 history/Artifact 正文;runlog 仍未建。P9 A2A HTTP 未触发。
权威设计见 [`docs/design/task-plane.md`](docs/design/task-plane.md),实施阶段见
[`docs/briefs/task-plane-spec-and-implementation-plan.md`](docs/briefs/task-plane-spec-and-implementation-plan.md)。

## 记忆分层(大脑当索引,不是仓库)

不是所有手的决策/记忆都塞进大脑。大脑记忆(`hermes-home/memories` 的 MEMORY.md / USER.md)是
**有界、精选**的快照(Hermes 每轮注入系统提示、有字数上限),只放:跨项目长期有效的高层事实、
用户画像、全局约定,以及**指针**——指向详情在哪。详情各归其位:
- project 级关键决策 → 该项目**自己的 repo**(随代码走,不进大脑)
- 每只手的原生记忆   → 各自项目内的位置;大脑不强行合并
- 对话/运行细节       → 🚧 **待建**(拟落 `hermes-home/memories/runlogs/`,runlog-export 尚未实现)。
  意图与目标见 [`docs/briefs/memory-plane-intent-and-goals.md`](docs/briefs/memory-plane-intent-and-goals.md),
  当前卡在哪见 [`docs/TODO.md`](docs/TODO.md)。**在它建起来之前,这一档没有落点** ——
  别按"已经在自动归档"来推理。

只有"会改变未来跨任务决策"的高价值结论才**上浮**进大脑(例:某只手在某条件下不可靠、
某约定全局适用、用户的硬偏好);其余留在原文件,大脑用指针引用。**联邦记忆,引用而不吞并。**

## 多项目组织:一个 Hermes 资源脑、N 个 workspace + 两层记忆

**三层别混(成本/数量天差地别):**
- **Hermes 实例** = 资源管理/记忆/可选协调的常驻服务 → **永远只有 1 个**,不为任何项目重启。
  这不表示每个 Task 都以 Hermes 为主;Task 的 coordinator 可空或是别的 Agent。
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
- **Ubuntu VPS = 主控/开发机**:CC + Hermes + one-creator 开发,**设计权威**(出 spec、写文档、commit、push)。
- **Windows Server VPS = 皇冠明珠/暴露执行机**:Codex 辅助,装 app/登录态/四层 MCP,**只 `pull` 照做、对 repo 只读不给 push 权**(暴露机被攻陷也炸不了 repo)。
- **Windows 开发机(本机,非 VPS)= 本地非暴露开发机**:读 brief、跑实现,**可 `commit`/`push`**(走 WSL 的 SSH 钥匙)。
  > ⚠️ 三台机别混(2026-07-26):只读约束是给**暴露的 Windows Server VPS**的、**保留**;本地 **Windows 开发机**另一台、有 push 权。钥匙安全 = 本机的新信任边界。
- **介质 = git(one-creator repo)**:两机不互 SSH、不共享盘,只经 git 交接;文档是唯一契约。
- **文档铁律**:跨机 runbook 里 **CC 侧 prompt 与 Codex 侧 prompt 物理分开、各自整段贴给对应 agent**,不混写。

## 交接槽:开工前先看 `docs/handoff/`(两端唯一的消息通道)

**本文件是常驻原则,不是消息通道** —— 它没有"这次部署炸在哪"的位置。
凡「Windows 开发机开发 → 核心机部署 → 回报问题 → 再改」这条来回,走
[`docs/handoff/`](docs/handoff/README.md)。**每次会话开工前先 `git pull` 并看一眼有没有轮到自己的球。**

- **一条消息一个文件,推上去就不再改**:`docs/handoff/<单子>/<三位序号>-<dev|core>-<brief|report>.md`,
  序号**全局递增、两端共用**(`005-dev-brief.md` → `006-core-report.md` → `007-dev-brief.md`)。
  改已推的文件 = 对方在 `git status` 里看不见,必漏读;新消息是新文件,藏不住。
  要更正就写下一条,并在开头点明"更正 00N 的哪一点"。**绝不改对方的文件。**
- **轮到谁 = 看最后一条**:`ls <单子>/ | sort | tail -1`。是 `*-dev-brief.md` → 球在核心机;
  是 `*-core-report.md` → 看它的 `status`(`needs-dev` 球在 Windows / `in-progress` 核心机还在做 / `done` 关闭)。
  没有共享状态文件、没有各记各的轮次 = 没有那两个冲突点。
- **日志硬规则**:只贴最小可诊断片段(失败命令 + 退出码 + 前后各 ~20 行,超 100 行说明还没定位);
  token/密码/cookie/authkey/`.env` 全文**一律打码**;**已泄漏的先轮换再说**(git 历史抹不掉)。
- **结论上浮**:handoff 是流水不是索引。会影响未来决策的结论**必须**上浮到 ADR/runbook,handoff 只留指针。
