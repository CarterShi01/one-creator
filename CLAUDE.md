# One-Creator — 工作原则(每次会话第一道门)

One-creator 是**超级个体的上下文操作系统**(一人公司只是它的一个场景):自己不造轮子、不具体执行,
只在协议三角(AG-UI/MCP/A2A)上做一层薄 glue,把 Brain MCP(业务/身份/Context/投影入口)+
Hermes(资源管理脑 + 本地 Task/DAG/Run 内核)+ hermes-webui(Kanban 原生工作面)+
开源的手(Claude Code 等)+ 联邦记忆(`hermes-home`,git 备份到 oc-brain-bus)缝起来。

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

## WorkItem × Hermes 执行(ADR 0081,W0-W7 代码迁移完成)

- **WorkItem** = 一次完整业务改变 + 共享 Context + 整体验收;可以跨多个 Role/Hand/Card/Run。
- **Hermes Kanban** = 本地 Task/DAG/Run 的唯一 authority;Task 的物理形态就是 Card,
  DAG=`task_links`,Attempt=`task_runs`。
- **Role/Profile**(职责)× **Hand/Engine**(执行席位)× **A2A boundary**(独立远端 authority)是三根正交轴;
  跨 Role/跨 Engine 不自动等于 A2A。
- **Workflow** = 可复用的 Hermes Task DAG 模板;一次触发先产生 WorkItem,再实例化 root Card 子图;
  不持第二套运行状态。
- **Context 最小持久粒度** = Project × WorkItem;Role/Hand 交接复用 Hermes `build_worker_context`,
  只有跨 Task/跨时间/需审阅复用的内容才落项目 `docs/work/<workitem>/`。
- **Brain MCP** 只保留业务/身份/Context/Command/Event、Hermes 薄适配和 Cockpit 投影;
  不再作为本地 Task authority。
- **agentgateway** 是 MCP/A2A/LLM 通信总闸。当前远端能力默认走 MCP;只有真实远端长期 Task authority
  出现时才加薄 A2A worker-lane adapter,不恢复本地 A2A Task Store。
- **Cockpit** 看 WorkItem 与异常优先摘要,并按需读取 Card 正文、放行四动作闭集;完整 DAG/Run 历史仍在
  Hermes WebUI。公网 Cockpit 不反代私域 WebUI,不复制 Task 编辑器。
- **运行期真相源**(ADR 0097):WorkItem/records/work-lease/session 的真相在
  `$HERMES_HOME/oc.db`(SQLite);`projects/<project>/workitems/*.yaml` 等文件是**写时导出的
  备份格式**,不是读路径——存储格式与备份格式分离,`oc.db` 本身永不进 git 备份。
  声明层(`project/core/`、`goal/core/`、`team/core/`)与 `memories/` 不受影响,原样留文件。

⚠️ **部署状态:**生产一直走 Hermes Card + `work_*` + bridge。旧 `task/` contract、Brain Task Store、
`task_*` MCP、HermesTaskBackend、TaskProjection/receipts 从未部署,现已物理删除。WorkItem contract/store、
Workflow root graph 与 Cockpit WorkItem 面已在代码落地;真实 Hermes decomposition/部署仍须走 core preflight。

权威设计见 [`docs/design/workitem-execution.md`](docs/design/workitem-execution.md),实施计划见
[`docs/briefs/workitem-hermes-execution-context-realignment-plan.md`](docs/briefs/workitem-hermes-execution-context-realignment-plan.md)。
运行期存储面见 [`docs/design/runtime-storage-plane.md`](docs/design/runtime-storage-plane.md)
([ADR 0097](docs/adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md))。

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

Claude Code auto memory 若提醒"要记到记忆中么":只关于本机/本手偏好的留给 Claude Code 本地记忆;
需要跨机器、跨手、跨会话共享的项目经验,提醒用户改走 `/learn` 分流,或明确调用 `learn_deposit`
写入 OC 项目 memory。不要把同一条同时塞进本地 memory 和 OC memory。

## 多项目组织:一个 Hermes 资源脑、N 个 workspace + 两层记忆

**四层别混(成本/数量天差地别):**
- **Hermes 实例** = 资源管理/记忆/可选协调的常驻服务 → **不为任何项目重启**。
  这不表示每个 Task 都以 Hermes 为主;Task 的 coordinator 可空或是别的 Agent。
  > ⚠️ 2026-08-04 补的限定:这条的论据是"跨项目复利",管的是**项目**轴。
  > **用户是另一根轴** —— 跨用户没有复利可杀。多用户下每人一个家
  > (`hermes-home/users/<user>/`),是否配独立执行容器由 `OC_MULTI_HOME` 决定,
  > 与"不为项目重启"不冲突。
- **user(家)** = 一个人的身份边界:记忆 / 会话 / 凭证 / 项目物化 / 归属 → **每人 1 个**。
  它是 profile 的**上一层容器**,不是 profile 的一种。见 §用户维度。
- **profile** = **角色席位**(SOUL+skills+模型),物理住在家里(`profiles/<role>/`)→ 由
  `team/core/roster.yaml` 声明、物化下来,**跟角色走不跟人走**。
  ⚠️ profile 是**状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏),真隔离靠 sandbox / terminal.cwd 纪律或独立实例。
- **workspace** = 当前工作目录(= 某个项目 repo,`terminal.cwd`)→ **每项目 1 个**,webui 里随手切。**切 workspace = 同一个脑换个目录干活,不是开第二个脑。**

→ **多项目用 workspace(每 repo 一个),不用 profile;profile 只为换身份。** "每项目一个 Hermes/profile" 是反模式(浪费 + 杀掉跨项目复利,且被社区/维护者实践推翻)。

**两层记忆(全行业一致 —— Cline/Continue/OpenHands/Mem0/Letta + Hermes 维护者都这么切):**
> **全局/共享层**(你是谁、偏好、跨项目约定、可复用 skill)+ **每项目/隔离层**(项目上下文、代码、决策、会话),**冲突时项目层优先**。

落地到 one-creator(谁放哪):

| | 全局/共享(跟你走) | 每项目/隔离 |
|---|---|---|
| 内容 | 用户画像、偏好、跨项目约定/教训、可复用 skill/tool/config | 项目上下文、代码、决策、会话、进度 |
| 放哪 | `hermes-home/memories`(USER.md/MEMORY.md/runlogs)+ **one-creator repo**(声明的 skill/tool/config) | `oc-hands-workspace/<project>/`(代码 + 决策 + repo 内 AGENTS.md 上下文)+ 各自 session |

**反模式:** ① 每项目一个实例/profile;② 以为 profile 能隔离文件系统;③ 把项目细节灌进全局 MEMORY(跨项目污染——头号反模式);④ **用 profile 表达用户**(见下)。

## 用户维度(单租户多成员)

**一句话:除 team infra 外,一切运行期资源按用户切;用户轴挂在 `HERMES_HOME` 层级,不挂 profile。**

判据一条:**声明期的不分区,运行期的归人。**
- **声明期**(人写进 repo、评审、版本化、越共享越值钱)→ 不分区:
  roster/resources/hands、infra 能力注册表、project/goal/area 声明、schema 与标准。
- **运行期**(系统跑出来的、无界增长、串台即事故)→ 恒有唯一 owner:
  WorkItem、Card/Run、cron、会话、记忆、凭证、项目物化、手(admission token)。

**为什么用户轴不能是 profile:** `team/core/hands.yaml` 把 profile 定死为
`hermes-home/profiles/<role>` —— profile **就是角色**(roster 今天 30 个),且它是**分发单元**
(内容件是拷进去的)。把用户也压上去 = 30×N 份物化,还会逼着 team infra 按用户分叉,
与上面那条判据自相矛盾。

**正解是读懂既有布局:** Hermes 里「切 profile」本来就是「换一个 `HERMES_HOME`」
(`brain-mcp/bridge/sourcing/oc-reflux-reflect.py`),而 profile 物理住在家里面。
家可嵌套,用户是 profile 的**上一层容器**:

```text
hermes-home/_platform/           ← 平台层:用户表 · 归属旁表(不属于任何用户)
hermes-home/users/<user>/        ← 用户家:memories · sessions · cron · claude-code · projects
  profiles/<role>/               ← 角色席位,从共享 roster 物化
```

切用户与切角色**是同一个 env 机制的两个嵌套层级**,零新抽象。

**三根正交轴**(ADR 0081 三轴 + 第一根;A2A 那根本来就没启用,ADR 0091 一并收掉):
**User/Principal**(归属与隔离)× **Role/Profile**(职责)× **Hand/Engine**(执行席位)。

> ⚠️ **ADR 0091(2026-08-05)**:能力面不再是一根轴 —— 认证是**唯一**的权限边界,
> 通过即全能力。hand/orchestrator 双面与座舱 partner 分级已退役。
> **User/Principal 这根轴只管数据归属,不再管能力。**

**不变式:**
- 一个资源恰好一个 owner,**所有权永不共享**;共享的只是可见性。
- **认不出身份 = 匿名,不是创始人。** 任何"兜底成 founder"的默认都是灾难。
- `X-OC-Principal` 只由可信边界注入,**入口必剥**(`cockpit/gateway/src/proxy.ts` 的 STRIP)。
- 锚(`.oc/project`)**不带用户**:用户来自 token,项目来自锚。
- 逐请求身份用 **contextvars**,**绝不改 `os.environ`**(那是进程全局的 = 并发串号)。

设计见 [`docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md`](docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md),
实施与实际落地见 [`docs/briefs/user-dimension-implementation-plan.md`](docs/briefs/user-dimension-implementation-plan.md)。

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
