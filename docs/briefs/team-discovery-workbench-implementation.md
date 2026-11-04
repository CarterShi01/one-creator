# TeamOps 工作台与 Hermes 执行关系

> 2026-11-05 修订：本文中日/周 Session 学习、recommendation 和 Team Hermes 采集日程已被
> [ADR 0148](../adr/0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md) 取代。这些段落仅作历史实施背景；
> 当前 TeamOps 只拥有能力建设、Draft 治理与已审 Taskset 优化，Agent 来源采集统一在 Agent → 知识同步。

状态：2026-09-05 已按本轮确认关系实现首期闭环。本文细化现有 Contexture-first 设计，不改变 Team 的对象模型。

后续建设以 [TeamOps 第二轮设计规格](teamops-round2-experience-and-runtime-design.md) 为准：
补齐目标驱动交互、真实改动/验证/生效闭环与共享 Hermes 底座。本文保留第一轮定位及实施背景，
不应将首期接口和页面存在解释为第二轮验收已经完成。

## 定位与关系

TeamOps 是唯一的团队内部运营元 Role，稳定路径 `team/ops`，Python 类名 `TeamOps`。
其他 Agent 与团队专用 Hermes 都通过同样的 Contexture discover/open/invoke 使用它。
Hermes 是 Agent runtime，不是 TeamOps 的上级、下级业务角色，也不另建 team-builder/team-manager Profile。
团队专用 Hermes 的特化只有默认工作范围、独立常驻环境、操作会话关联以及与 Cockpit 的交互。
管理方法仍声明在 TeamOps 的 Skill，业务动作仍声明在 Tool；权限和业务结果由应用服务负责。

```text
其他 Agent ───────────────────────────┐
团队页面 → 团队专用 Hermes Agent ──────┤
                                     ↓
                       Contexture team/ops
                   Role → 按需读取 Skill → 调用 Tool
                                     ↓
页面上的确定性操作 ──────────── TeamOpsApplication
已授权的 Provider routine ────────────┤
                                     ↓
                        可替换的外部 Provider
                                     ↓
                        产物／测量／运行引用
                                     ↓
                     现有 Draft → Decision → PR/apply
```

Skill 是 Agent 执行的方法，不是自动运行的进程；Tool 提供有 schema 的调用边界，其背后的服务可以含模型。
人明确选择一次搜索、扫描、停止或审核时，HTTP 直接走相同 application use case，无需模型翻译。
开放问题由 Agent 遵循 Skill 选择步骤。成熟 Provider 内置的算法与调度直接复用，不让 Hermes 重演其内部循环。

## TeamOps 要完成的事情

| 职责 | 用户意图 | 应输出什么 |
|---|---|---|
| Inspect | 现在团队会什么、有什么缺口或重复 | 声明与绑定证据、能力差距、健康问题 |
| Discover | 从已有收集或外部市场找到可复用方案 | 带出处和版本的候选、已有采纳/拒绝记录 |
| Develop | 引入、适配、生产、从工作经验优化能力 | Skill/Tool/Role 组合变更草稿、MCP 包装候选、原生优化产物 |
| Govern | 比较、校验、调整装备、合并/拆分/下线 | 针对明确候选的评测、理由和现有 Draft/Decision |
| Operate | 跟踪执行、上游更新、周期维护和接入健康 | 运行与 Provider 状态、失效/回退信息、原生日程投影 |

发现新 Skill 是其中一条线路。不能把 TeamOps 固化为市场搜索器、单一 Skill 优化器或 Hermes 试验器。

## 现有资产和缺口

以当前代码与现行 design 为准，历史 research/ADR 的架构方案不是生效模型：

- `oc_app/capabilities/team` 已是唯一 Role/Skill/Tool 声明源；正式业务连接包含 GitHub MCP、Context7、Playwright。
  Serena/codebase-memory 等本机工具由 Hand/Host 持有，不强行远端化。
- `oc_app/modules/team/providers/skillopt_sleep` 已实现受限 MCP，处理已审任务集、优化、stage、历史及原生 cron。
  实际可用性还取决于部署；代码中的 Provider 清单目前只登记它。
- `docs/reference/team-sources/sources.yaml` 登记 10 项资料源（含内部 handbook），含 agency-agents、
  wshobson-agents、oh-my-hermes、yao-meta-skill、harness、squad、Product Manager Skills 等。
  adopted 表示有策展成果，concepts-borrowed 表示借鉴；均不能解释为上游服务已部署。
- `miners/` 保留来源搜索、提取和融合方法，但不是当前 Contexture Skill。应按需把仍有效的方法编为
  TeamOps 的 Skill，并让已有研究记录可通过只读 Resource 检索，不恢复旧目录运行依赖。
- 上一轮目标方案已经列出 SkillAlchemy、skills-ref、Cisco Scanner、SkillHone、SkillRevise、Trace2Skill、
  Promptfoo 等接入位置；多数只有研究/计划，尚无正式 Provider。
- GitHub/Registry/Hub/URL 与已有资料索引现已进入同一来源接口；独立 Team Hermes 从 `team/ops` 展开，
  为每项能力建设保存独立连续 Session，并支持停止、澄清和单次授权。

## 开源组件的组合原则

区分「建造团队的方法和工具」与「团队成员工作时使用的方法和工具」，两者都由 Contexture 表达。

| 外部形态 | OC 中的使用方式 | 是否需要 Hermes |
|---|---|---|
| Role 模板、SKILL.md、方法文档 | 提取/适配为相应 Role 的 Skill，保留出处与引用文件 | 执行自然语言方法需要 Agent；Hermes 是其中一个 runtime |
| 已有 CLI、SDK、API、MCP | 原生接口可复用就复用；必要时薄包装，绑定到明确 Tool | 确定性调用本身不需要 |
| plugin 包 | 分析其 Skills、Tools、依赖与宿主要求，按需组合 | 取决于组件；宿主专属插件仍归相应 Hand |
| 自带优化循环/评测/调度的系统 | 调用其任务接口，消费原生产物与回执 | Hermes 可决定何时使用；不重写其算法或调度 |

第一组恢复优先级：

1. 现有能力和已收集来源可检索：先回答「有没有、以前为什么选/不选」，再查询 GitHub/Registry/Hub/公开链接。
2. 为 TeamOps 补全可执行的发现、适配、评估 Skills，并配套稳定 Tools；一个来源适配器不需要一个新 Role。
3. 接入 `skills-ref` 和 Cisco Skill Scanner 的适用检查；按资源类型选 gate，扫描通过不等于行为有效。
4. 打通一个新能力接入例子：已有 Skill 直接适配；确需从资料生产时，再引入 skill-creator 或 SkillAlchemy。
5. 保留 SkillOpt-Sleep 的已审任务优化线路；确有整包优化、verifier 或多轨迹需求时，再选 SkillHone、SkillRevise、Trace2Skill。

SkillAlchemy 是需要 Agent 执行的方法包，不能假定一个名为它的 CLI 已经完成生产；它属于较新的候选，
应先在本场景验收。skills-ref、扫描器、SkillOpt 则有各自的可调用实现；不统一称为「成熟且已接入」。
原生 Tool 合同稳定时增加/替换 Provider 不改页面；新增业务动作才新增 Contexture Tool。

## Hermes 的具体贡献

团队专用 Hermes 默认从 TeamOps 入口展开，负责理解运营目标、检索当前团队、按需读方法、选择/组合工具、
解释结果和错误、在必要时请求用户澄清，并持续推进一次操作。它自身不保存第二份 Role 定义或业务真相。
它的 MCP/Account 权限与其他 Agent 一样必须由应用服务检查；默认 role 提示不等于权限边界。

一次运营中可调用有独立权限的试验 Provider。这里是「管理 Agent 调用试验工具」，不是「TeamOps Role
本身运行一个 Agent」。试验者不能继承管理 Agent 的 Team 写权限。

Hermes 也不是所有能力的默认验收运行时。例如 Researcher 声明的主要 Hand 是 Claude Code；验证要记录
目标 Role、Hand、模型和工具配置，优先在实际目标运行时比较 current/baseline 与 candidate。
Hermes 上一次成功输出，只能证明那次 Hermes 配置下的表现。

部署沿用上一轮讨论：共享镜像和只读安装，一个独立轻量常驻 API 进程；Team 与 Resident 分开 Home、
凭证、会话和工作目录；不额外启动 IM、WebUI、TUI 或独立调度守护进程。后台学习复用同一 Team Hermes
进程内的原生 cron，只在任务到期时创建 Agent 执行。每项运营有自己的会话，避免所有任务串在一个无限增长的
聊天上下文。对话 Tab 的常驻 Hermes 保持现状。

不因常驻或按需本身引入 Omnigent。需要多 Host、多 Harness 或远程统一运维时才使用它的对应能力。
新增 Provider 不等于再建一个常驻服务；CLI 按调用启动，原生服务按其需求运行。

## 场景与信息架构：主动建设、后台发掘、统一审核

Founder 本轮补充明确保留日/周级历史 Session 学习与推荐，以及独立审核入口。
上一版「能力定义／业务过程／执行诊断」只是阅读角度，不能当作三个并列业务场景或替代现有导航。
本轮进一步明确：允许并应使用三级子 Tab；问题是名称和职责不清，而不是 Tab 层数本身。
「事项工作区」「执行详情」不再作为产品入口名称。建设记录直接以目标命名，例如「为 Researcher 接入资料核验能力」；
步骤下钻使用「搜索记录」「适配改动」「验证结果」「失败原因」等与当前动作对应的名称。

### 参考 ServiceNow，按 Team 的工作目的组织三级导航

Horizon 区分应用入口与具体记录导航；记录页组合标题与动作、关联材料、活动历史和上下文侧栏。
其说明建议单项持续数天的工作可用面包屑，多项高吞吐处理才考虑可同时打开的记录 Tab。
[Horizon 页面组织](https://horizon.servicenow.com/workspace/basics/creating-an-experience)

AI Control Tower 的 Activity Center 集中呈现治理待办和 AI 推荐，并允许直接处理或转到相应业务位置解决。
这支持「集中判断、关联推进」的设计。[Activity Center](https://www.servicenow.com/docs/r/intelligent-experiences/aict-activity-center.html)

应用到 OC：复用既有三级导航，队列与记录共享上下文；保留统一审核，助手附着当前对象。
这里是本项目的设计判断；不因参考 ServiceNow 引入另一份资产库、通用工单模型或企业审批层级。

现有 `OperationShell.tertiaryNavigation` 已承载四个同级入口。保留这一层级，不另加一层“TeamOps”菜单：

```text
Team 的三级子 Tab
├── 能力全景                    现在团队会什么、怎么组合
├── 能力建设                    引入能力、优化能力、调整角色及装备
│   └── 按目标命名的建设记录    目标、候选方案、适配改动、验证结果、团队助手
├── 审核                        哪些推荐值得做、哪些具体变更可以批准
│   └── 推荐或变更详情          同一份证据与历史，按成熟度提供不同动作
└── 任务                        页标题：后台发掘；日/周历史 Session 学习与推荐
    └── 按学习目标命名的任务    学习设置、运行记录、发现推荐
```

“任务”沿用用户所指的已有入口；当前仓库对应 `lens=run`，显示文案是“运行”。本设计保留该路由与功能，
建议展示名使用“任务”，页内明确“后台发掘”；不因它需要更多执行信息而吞并到通用日志页。

| 三级 Tab | 默认首屏与主动作 | 边界 |
|---|---|---|
| 能力全景 | 当前能力关系与选中对象；从对象发起引入、优化、调整 | 已生效声明表示当前能力；候选和已批准未应用的变更另标状态 |
| 能力建设 | 等待输入及进行中的建设列表；「新建建设」选择目标类型或直接描述目标 | 外部发现、内部生产、已有优化、合并/下线共用过程；覆盖能力的全生命周期 |
| 审核 | 推荐待处理、变更待审核；显示数量、来源、影响对象、待决原因 | 甄别价值和批准明确改动是不同动作；已处理可查生效回执 |
| 任务 | 学习任务列表、异常和最新覆盖；「新建任务」配置日/周学习 | 管长期策略及其批次；一次手动搜索或验证留在原建设记录中 |

「能力建设」比「发现与构建」覆盖更完整，也比「事项工作区」直接说明目的。首期不拆出独立「发现」Tab：
用户可以先搜索浏览，选择保存/继续建设时才持久化，选定方案后在同一记录继续适配，不必跨队列搬运候选。
建设内提供「已有收集 / 公网与市场 / 指定链接」来源选择，以及「管理来源」入口；维护可插拔来源、接入方式、
上次同步/搜索状态与历史采纳结果。资料来源与执行 Provider 分别表示，不能把登记过的开源仓库显示成已部署工具。
来源配置是各 Agent 共用的 TeamOps 能力，不在 Hermes 会话里私藏；若来源维护形成独立大量工作，再评估提升入口。

四个 Tab 各显示相关待办：建设的等待输入、审核的待决数量、任务的异常分别直达原记录，首期不增设重复数字的运营首页。
健康问题在全景定位对象，有明确改进建议时关联审核；已有变更的失效问题回到原建设记录。
三级导航之下，具体记录用标题/面包屑进入，常用材料可有局部内容切换，不继续扩张全局 Tab 层级。

### 两条生产线路，一个判断入口

```text
主动目标（人或 Agent） → 建设事项 → 适配/验证 → 明确变更 ─────┐
                                                          ↓
后台任务 → 历史 Session 学习 → 推荐 ────────────────→ 审核
                              ├─ 尚需研究/实现 → 进入建设 ──┘
                              ├─ 已有充分产物 → 送成 Draft → Decision
                              └─ 无需采用 → 记录理由，不自动新建建设事项
                                                          ↓
                                          既有 PR/apply → 接入验证 → 能力全景
```

后台任务不是一个长时间挂着的聊天。任务配置长期存在，按天/周产生独立执行批次；一次运行可无推荐、
产出一个或多个推荐。同一推荐也可被后续多个批次补充证据。只有需要交互推进时才打开建设工作区。

### 能力建设：围绕明确目标推进

用户入口是“引入能力”“优化已有 Skill”“调整角色装备”等目标；不强制从搜索开始。
列表按「等待输入 / 进行中 / 已结束」过滤，显示具体目标、影响对象、当前阶段、阻塞原因与下一动作。
新建目标包括「引入能力 / 优化能力 / 调整角色与装备」；排查、合并、下线在目标中明确，不新增管理 Role。
记录页顶部为目标、状态和主动作，过程条显示业务步骤和分支，中间为候选、变更、评测等材料，助手作为可展开的协作区。
明确操作直接走 Team API；自然语言由团队 Hermes 使用 TeamOps 推进。外部 Hand Agent 也可加入同一事项。
已完成、失败和等待中的步骤均可打开执行详情，但不要求跳到后台任务页查询一次手动执行。

```text
Team    能力全景  [能力建设]  审核  任务
能力建设 / 为 Researcher 接入资料核验能力   [暂停推进] [更多]
影响对象：Researcher     当前：比较候选     等待：选择适配方案
过程：检查现状 ✓ → 查找方案 ✓ → 比较/适配 ● → 验证 → 审核 → 生效确认
┌───────────────────────────────────┬──────────────────┐
│ 候选方案 / 适配改动 / 验证结果        │ 团队助手         │
│ 来源 A             来源 B          │ 建议与当前问题   │
│ 证据与限制         证据与限制       │ [补充要求____]   │
│ [选用] [比较] [继续搜索]            │                  │
│ ▸ 搜索记录与来源文件                 │                  │
└───────────────────────────────────┴──────────────────┘
```

过程条不是强制向导：优化已有 Skill 可直接进入证据与优化，调整绑定可直接检查影响；失败可重试、候选可更换。
当前材料与主动作随阶段切换。计划步骤、实际运行、治理决定、生效回执分别呈现；Agent 提出计划不会点亮“完成”，
批准不会点亮“已生效”。材料改版后，旧验证保留但标记适用版本，需要补验时清楚提示。
审核使用同一记录的紧凑阅读视图呈现差异和证据，退回补充时关联原记录，不复制一个新的建设。

### 任务：长期策略、批次与产出

任务页默认关注有效任务、等待处理和异常，而不是要求用户打开聊天才能知道是否工作。
任务配置包括学习目标、Session 来源与项目/Role 范围、运行频率与时区、证据窗口、方法/Provider、资源上限。
列表显示最近成功、下次运行、实际覆盖到的证据时间、推荐数、失败/未覆盖原因；不能只显示 cron 已安装。
任务详情提供“学习设置 / 运行记录 / 发现推荐”三个局部内容切换，使用具体名称，不扩张全局导航。
控制区提供立即执行、暂停、恢复、修改；关闭网页不停止后台任务，停止一次运行不等于暂停日程。

```text
任务 · 后台发掘                           [新建任务]
任务                  频率      最近结果                下次运行
研发返工模式学习       每天      覆盖新增 Session · 2 推荐  明日 03:00
团队方法沉淀           每周      本周证据已整理 · 无新增    周日 04:00

选中任务：学习设置 ｜ 运行记录 ｜ 发现推荐
2026-09-05 批次：有效证据 18 项，排除 4 项，生成 2 条推荐
[查看本批推荐] [查看学习记录] [立即执行] [暂停任务]
```

以上数字仅为交互示例，实际 UI 必须来自结果投影。
日级建议处理新增工作与局部失败；周级建议聚合跨 Session 的重复模式。频率与证据窗口分别设置，
不能将“每周运行”自动解释成“再次读取全部历史”。无增量证据可记录 skipped/no-new-evidence 并结束。

### 审核：推荐甄别与变更决策保持区别

审核入口汇聚主动建设、后台发掘、外部 Agent 和 `/learn` 的输出，保留来源过滤和上下文链接。
默认是“待我处理”；可过滤“推荐待甄别 / 变更待批准 / 已处理”。它们是队列过滤，不再新增顶层页面。

| 所处阶段 | 主要内容 | 动作语义 |
|---|---|---|
| 推荐待甄别 | 为什么建议、原始证据、影响目标、已有/重复方案、尚缺什么 | 进入建设、补充依据、合并已有事项、忽略/稍后处理 |
| 变更待批准 | 明确改动、适用检查、目标运行时结果、来源版本、影响范围 | 既有 Draft approve/dismiss；需修改则关联返回原建设事项 |
| 已处理 | 判断理由、关联建设/Draft、后续 PR/apply/验证回执 | 回溯证据和生效状态；新证据到来时重新评估 |

“值得做”不能标为“批准接入”；反过来，已经有完整产物的候选不必强制创建一项空的建设任务才能送审。
原生候选送 Draft 与最终 Decision 的边界继续遵守既有应用规则；界面减少重复录入，不暗中合并权限。
忽略理由应参与后续推荐去重：同一个目标和同样证据不每天重复打扰；出现实质新证据仍可再次提出。
结构体检默认附着能力全景和对象详情；需要人处理的发现可成为审核中的推荐，避免审核常驻堆放无动作的指标。

### 步骤记录：共用组件，使用具体动作名称

建设的一步、任务的一次批次、审核中的一份证据，都能打开同一个执行详情组件；这是内部组件职责，
用户看到的是「搜索记录」「优化记录」「验证结果」「学习记录」或「失败原因」：
触发来源、步骤、输入摘要、方法与 Provider 版本、原生运行引用、输出、错误和耗时。
默认抽屉或内联展开，复杂内容可深链到完整详情页；关闭后回到原入口及筛选状态。
业务状态仍归 Team，Provider 执行状态和 transcript 仍归原 owner；不建立一个额外“运行中心”争夺会话事实。
审核里的“查看执行”用于解释证据，不要求用户在全局日志中手工寻找对应 Session。

### Hermes 在不同场景中的参与方式

- 建设：默认常驻协作入口，每项事项分开会话；主动推进 TeamOps 方法并响应用户干预。
- 任务：用户可通过助手配置和解释任务；批次由既有 Provider 原生调度执行。需要模型执行的方法才选 Agent，
  不为了读取状态或触发已有优化器额外经过一次 Hermes 推理。
- 审核：解释推荐和比较证据，也可按指令补充研究；人工 Decision 仍走已有审核 API。
- 能力全景：围绕选中对象提问或发起建设，继续使用同一 TeamOps 能力面。

这些是同一团队 Hermes 的不同业务上下文，不增加四个管理 Role 或四个常驻服务。

### 后台历史学习的首期实现

`TeamLearning` 现已支持日/周增量读取对话 Tab 的已授权历史 Session，并通过 Team Hermes 原生日程形成推荐；
原 `create_routine` 继续负责固定已审 Taskset 的 Skill 优化。

首期约束：

1. 通过 Resident Session owner 的受权接口取得证据；记录目标与持续授权，不扫描私有 Home。
2. 每个批次生成可追溯证据快照、时间边界和处理游标，保留来源引用；Team 不复制整个 transcript 库。
3. 已有 reviewed Taskset 线路继续保留。新增的后台授权应明确“人工审过内容”与“按持续授权规则采集”两种依据，
   不把自动采集伪装成人工 `reviewed=true`，也不要求用户每天重复导入相同范围的证据。
4. 每日/每周表达式交给 Team Hermes 原生 cron；未配置独立 Team Hermes 时 API 和 UI 如实拒绝创建，
   不新增周报服务或另一套 Team scheduler。
5. 关联 routine → run/batch → recommendation/candidate → acquisition/Draft。已有对象补来源引用，
   不定义第二份 Team、通用工作流语言或强制所有推荐成为 Project Task。
6. 同一目标的日级、周级任务避免争用共享优化工作区，按目标串行或使用批次隔离工作区；后到的旧证据结果
   不覆盖新版本结果。任务频率、资源上限、证据质量和推荐采纳情况可用于调整后台运行。

本需求恢复和完善的是“历史经验 → 有证据的推荐/候选”，不恢复已退役的固定周报及第二份学习汇总。
一次任务无推荐可以成功；推荐被忽略不等于运行失败；Draft 获批不等于已经应用。

## 这次原型的处理

保留 TeamOps 类名及稳定路径、公共来源薄适配、固定候选和既有 Draft 对接等可复用部分。
重新组织顶层 Agent 关系、已有来源入口、Provider 选择、真实目标运行时验证和前端交互。
原型中的统一「必须先 Hermes 试验才能送审」、固定 trial/rubric 页面和只读完成文本不作为长期合同。
不同变更用不同证据：纯绑定调整可用声明检查与已有有效评测；新能力使用行为试验；结构调整校验影响范围。
不得为迎合既有原型把所有 TeamOps 运营压成发现候选的一条路线。

## 产品实践与交互细化

本轮追加研究见 [TeamOps 垂直 Agent 工作台：产品实践与设计取舍](../research/teamops-vertical-agent-product-patterns.md)。
采用 ServiceNow 的业务对象内操作、Copilot Studio 的活动与对话联合视图、Agentforce 的规则/推理边界；
参考 LangGraph 的中断恢复合同和 AG-UI 的事件分类，不引入新的 Agent 核心或编排语言。
Magentic-UI 的共同计划与途中接手只作为研究交互参考，不称为成熟运行底座。

页面入口按「能力全景／能力建设／审核／任务」区分业务场景；「业务过程」「执行诊断」是可复用的详情视图，
不作为替代后台发掘和审核的顶层导航。首期主做业务过程，暂不建拖拽流程编辑器。
暂停自动推进与停止已运行 Provider 区分；业务修改用 revision 与执行归属防止人和 Agent 相互覆盖。
成功以目标运行时的实际结果和既有治理/接入回执认定，聊天完成与能力生效分开显示。

## 依据

- 现行：`docs/design/10-application/capabilities.md`；`docs/design/20-modules/collaboration.md`。
- 已有目标：`docs/briefs/team-contexture-ops-provider-architecture.md`。
- 已有资料：`docs/reference/team-sources/sources.yaml` 和 `miners/`。
- 原生实现：仓库 pin 的 `vendor/hermes-agent/gateway/platforms/api_server.py` 与 `tools/skills_hub.py`。
- 2026-09-05 核验：[SkillAlchemy](https://github.com/agentsope/SkillAlchemy)、
  [SkillOpt](https://github.com/microsoft/SkillOpt)、[skills-ref](https://github.com/agentskills/agentskills/tree/main/skills-ref)、
  [Cisco Skill Scanner](https://github.com/cisco-ai-defense/skill-scanner)、[SkillHone](https://github.com/Tencent/SkillHone)。
