# OC+CC 端到端测试用例目录（≥30）

> 我作为一个**初次上手这套刚建起来的系统的高级测试开发**，按真实用户操作路径设计。
> 每条用例都标注：**surface**（被测面）· **tag**（怎么跑）· **用户路径** · **断言** · **可用性观察点**。
>
> **tag 语义**（详见 [DESIGN.md](DESIGN.md)）：
> - `auto` — 纯 Zone-0/静态/文件系统，**免费、快**，`run.sh dry` 默认就跑。
> - `brain1` — 触发**便宜的 LKEAP 大脑①**（consult/advise/路由 eval），非 Anthropic 计量；dry 默认跳过，`E2E_BRAIN1=1` 或 live 才跑。
> - `live` — 需要 `claude -p` 人机交互 mock（**Anthropic 计量**），仅 `run.sh live`。
> - `llm` — 需要真 `claude -p` 模型按 OC 命令面行动（**真实 token/成本**），仅 `run.sh llm`，且尊重 `team/.cc-allow-headless` 预算闸。
> - `browser` — Windows a-browser 真浏览器驱动公网 webui，**人工/operator 执行**，用 `run.sh record <id> pass|fail "note"` 回填。
>
> 一致性不变式：`run.sh audit` 强制「本目录里的每个 ID ↔ 一个可运行 `tc_<ID>`」，漂移即失败。

总计 **50 条**：pure-chat 7 · kanban 16 · cc-collab 15 · team-mgmt 10 · core-profiles 8。

---

## 1. Pure Chat（无脑直连聊天维度）— 7 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **PC01** | auto | webui 本地面活着（200/302）| 服务是否在线 |
| **PC02** | auto | 匿名访问 `/api/team` 被 401/403 挡住 → 鉴权到位 | 公网暴露面是否安全 |
| **PC03** | browser | 在 tailnet webui(:9443)用密码登录成功 | 登录态门槛、密码可用性 |
| **PC04** | browser | composer 切到 pure-chat chip → 发消息 → 流式回复，且**无任何工具/看板动作** | 模式切换是否直觉、是否真"无脑" |
| **PC05** | browser | pure-chat 多轮：追问能引用上一轮上下文 | 会话连续性 |
| **PC06** | browser | 切回 brain 模式 → 同类消息这次**真的调起 agent**（能看到工具/看板）| 两种模式区分是否清晰 |
| **PC07** | browser | 一段 pure-chat 之后，oc-e2e-demo 看板 + `recall_memory(list)` **无新增** → 证明 pure-chat 不落脑不落卡 | "无脑"承诺是否成立 |

## 2. Kanban 看板 — 16 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **KB01** | auto | `recall_board(view=boards)` 返回板注册表 | 多项目板是否清楚 |
| **KB02** | auto | `recall_board(view=list)` 返回卡（id/title/status/assignee）| 卡片信息完整度 |
| **KB03** | auto | `work_context` 取真实卡 → 完整 worker 上下文 | 手接卡时上下文够不够 |
| **KB04** | auto | `team_commit` **直接落卡**(2026-06-15:HITL/dispatcher 硬门已移除,无需 flag）| 落卡本身是否正常 |
| **KB06** | auto | `recall_board(view=mine, claude-code)` 列出该执行器的卡（只读挑活）| 手能不能找到"自己的活" |
| **KB07** | auto | `work_next` 原子选择并签发 lease（含 run_id）| 人机交接队列是否清楚 |
| **KB08** | auto | `recall_board(view=digest)` 返回 running/ready/done 增量 | 看板刷新机制 |
| **KB09** | auto | `kanban_comment` 已退役且不再出现在公开面 | 四条边唯一写路 |
| **KB10** | auto | `work_context` 取不存在的卡 → 优雅报错不崩 | 错误处理健壮性 |
| **KB11** | auto | 第二个 holder claim 一张已有有效 lease 的卡 → 被拒（原子性）| 并发安全 |
| **KB12** | live | 全生命周期：已播种卡 → mock 直接领取 → `work_signal(done)` 即时终态 | 端到端闭环是否真跑通 |
| **KB13** | live | run-id 守卫：用过期 run_id 完成被弹回（ADR-0010）| 一致性守卫 |
| **KB14** | live | 撤销通道：`kanban_cancel`(座舱专属) 在飞卡 → `work_alive` alive=false | 撤销是否可靠 |
| **KB15** | browser | 看板 UI 渲染卡 + 状态列（a-browser）| UI 直观性 |
| **KB16** | browser | DAG 依赖图渲染节点+边+实时状态着色 | 依赖关系可视化 |

## 3. CC 协同开发（CC↔脑环 + claude -p 人机 mock）— 15 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **CC01** | auto | **成本门**：非 live 模式下 cc-mock **拒绝运行**（exit 3、零花费）| 钱包安全的核心不变式 |
| ~~CC02~~ | — | 退役 2026-06-15：`plan_request` 已删（②拆解交给 CC Opus，§2.6） | — |
| **CC03** | auto | **ADR 0091**：单一端点暴露**全量**工具面（≥60 件，且执行/议事/整板读同时在场）| 面没有被重新切开 |
| **CC04** | auto | `work_report(discovery, crosses=role)` 落 outbox 事件，手**不自己建卡** | 编排归脑的纪律 |
| **CC05** | auto | CC v2 包仅声明 SessionStart/UserPromptSubmit 静默 Activity hooks，不复制旧本地执行门 | 引导包与 live agent interface 边界 |
| **CC06** | auto | CC 纪律物件齐全（内外环契约 doc + `/do`/`/next` 命令）| 上手文档是否到位 |
| **CC07** | live | **头号用例**：claude-p mock 扮演领取并完成等待卡的人（work_next→干活→work_signal done）| 人机 mock 是否真能替代手工 CC |
| ~~CC08~~ | — | 退役 2026-06-15：测 7 硬门执行端拦截，HITL 治理已整体移除（§9.2） | — |
| **CC10** | brain1 | `team_roster(question=...)` 回答"谁来做"（只读决策情报，7 硬门已移除）| 不开 webui 也能问脑 |
| **CC11** | auto | 源头②正路：founder `team_commit` 直接落卡（无 refused、assignee 正确）| 座舱侧对照 |
| **CC12** | auto | 源头②profile 对齐：非法 assignee 自动改写成真 profile + **明告 reassigned**（不静默搁死）| 落点不漂 + 易用性 |
| **CC13** | auto | **W2 后翻转**：project 作用域仍解析正确，但卡落在**这件活自己的 `wi_` 板**上，且必绑定 WorkItem（不再有游离卡）| 板解析 + 收口生效 |
| **CC14** | auto | 源头②DAG：子卡依赖父卡 → 父未完成时子卡不 ready（todo）| 依赖图正确 |
| **CC15** | auto | 源头②=借 CC 大脑：`plan_request` 已删（调用报未知工具）| 自造拆解器已退役 |
| **CC16** | live | **贯通②**：`team_commit`→`work_next` direct lease→mock 干活→`work_signal done`→完成 | ②全链是否真通 |
| **CC17** | auto | ADR 0091：旧 `:8930` 别名不可达，Founder/Runner 共用 `:8932` | 单一 facade |
| **CC18** | auto | **贯通②(确定性·无 mock)**：team_commit→`work_next`→`work_signal(done,run_id)`→立即 done | direct lease + 即时终态回归 |

## 4. Team 管理 — 10 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **TM01** | auto | `team_roster` 返回完整 roster，每个角色都有描述 | 团队画像完整度 |
| **TM02** | auto | `team_roster(manifest=true)` 列出 divisions + default_executor=claude-code | 团队结构是否清楚 |
| **TM03** | auto | 核心工程角色齐（dev/qa/architect/security）且 hand=claude-code | 核心队是否到位 |
| **TM04** | auto | 脑侧 hand=none 角色（team-consult/team-discuss/cto）不执行 | 编排/执行边界 |
| ~~TM05~~ | auto | AgentProfileRelease 隔离确定性重生成 | Team → Profile 编译一致性 |
| ~~TM06~~ | — | ~~`advisor.py build` 能力图谱~~ → **退役(ADR 0035**,重造原生发现面） | — |
| ~~TM07~~ | — | ~~`advisor.py advise` 推荐角色~~ → **退役（ADR 0035**,reinvent 原生 decompose；改座舱 Opus 读 team_surface） | — |
| ~~TM08~~ | auto | 旧 `oc_app/domains/team/assets/governance` 迁移副本已退役 | 当前 Team/Distribution 闸见 TM13/TM14 |
| **TM09** | auto | 磁盘上已装 profiles 含核心 tier | 安装落地是否一致 |
| ~~TM11~~ | auto | System/Business 双投影统一 AgentProfile identity/Hand 契约 | Profile 模型完整性 |
| **TM12** | auto | orchestrator = `kanban-orchestrator` 能力（取代 spawn）：cto 是、leaf 不是 | spawn→能力 替换正确 |
| **TM13** | auto | `selftest_squad_policy`（hand-neutral 策略内核：profile/skill/mcp allow/deny/passthrough + 每 kind 强度）| 阶段二门策略正确（ADR 0050） |
| **TM14** | auto | Distribution v2 resolve/render/package/apply/rollback 全生命周期 selftest | 引导包事务闭环 |
| **TM15** | auto | `team/ops/get-squad,set-squad` live 在 oc_app，CC 包不复制旧本地 squad/project gate | Team 权威与 Distribution 边界 |
| **TM16** | live | 真 `claude -p` 经 Contexture 调 `team/ops/get-squad` 读取项目 Squad | live Team 权威最后一英里（计量） |
| **TM10** | browser | team 面板 UI 渲染 roster + 复用矩阵 + 实时活动 | 团队面板可读性 |

## 5. Team 核心 Profile（路由 + 真实执行）— 8 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **CP01** | brain1 | 路由回归门：native 路由 ≥ floor（probe）| 路由准确率回归 |
| **CP02** | brain1 | `score_native` classify 给出准确率 + 混淆 | 路由质量可观测 |
| **CP03** | brain1 | 路由：后端实现+修 bug → dev | 核心角色路由正确性 |
| **CP05** | brain1 | 路由：选型/接口契约/架构评审 → architect | 同上 |
| **CP06** | brain1 | 路由：secret/CVE/OWASP 审 → security | 同上 |
| **CP08** | brain1 | 路由：微信小程序前端渲染问题 → frontend | 领域角色路由 |
| **CP09** | auto | 核心叶子角色描述足够厚（无 thin 路由面）| 角色边界清晰度 |
| **CP10** | live | **dev 核心 profile 真执行**：mock 修复 demo bug → pytest 转绿 | 核心角色端到端真能干活 |

---

## 6. 扩展覆盖 round 2（第一轮没覆盖的功能流程）— 20 条

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **MEM01** | auto | recall_memory(list=true) 返回 global + per-project 结构 | 分层记忆可见性 |
| **MEM02** | auto | memory_write(座舱专属)→recall_memory 往返(scope=project) | 写读闭环 |
| **MEM03** | auto | recall_memory(query) 20s 内返回(回归无界扫描挂起) | 性能 |
| **MEM04** | auto | recall_memory(global) 20s 内返回 | 性能 |
| **MEM05** | auto | 项目记忆写入不污染 global(分层隔离) | 分层正确性 |
| **NB01** | auto | recall_notebook(query) 返回稳定搜索形状(空 vault 允许零命中) | 笔记检索 |
| **NB02** | auto | recall_notebook(path) 读到内容(参数契约) | 笔记读取 |
| **RF01** | auto | learn_deposit 写可移植项目记忆(ADR 0021) | 学习回流 |
| **RF02** | auto | reflux v2:reflux_replay 工具已删(不再绕 :8642)| off-track 修复回归门 |
| **LN01** | auto | `/learn` 的 Team 候选只走当前 `team/ops/create-draft` 写口 | 学习·人工策展 |
| **LN02** | auto | Line B-lite:显式 learn_deposit 写 project-memory + pending;resource 分流不进 weekly reflect | 学习·自动 |
| **LN03** | auto | 搬运:promote-learned 候选区→资源中心 + 删候选副本 | 学习·搬运 |
| **LN04** | auto | 通用性:codex adapter 保留 /learn + learn_deposit 工具面,不再依赖自定义 hook | 学习·平台通用 |
| **LN05** | auto | 一键多平台:oc-init 检测在装平台逐个 apply;cc 旧入口委托统一入口 | 学习·一键安装 |
| **LN06** | auto | Codex package 自足声明 `oc mcp proxy --hand codex`，bridge 实现由统一 Client 提供 | 学习·一键安装 |
| ~~LN07~~ | — | 退役：旧 portal 候选提升器已删除；当前没有等价产品面，避免保留永久 skip 的伪用例 | — |
| **LN08** | auto | CC adapter 不再安装 reflux-deposit 自定义学习提醒 hook | 学习·平台通用 |
| **LN09** | auto | 旧 reflux_replay 不再存在；学习回流由 work-execution/memory 能力承接 | 学习·架构收口 |
| ~~LN10~~ | — | 退役：用例调用已删除的 `brain-mcp/offline/oc-reflux-reflect.py`，不能代表当前学习链 | — |
| **KX01** | auto | kanban_sweep(座舱专属) 确定性(reclaimed/promoted,零 spawn) | housekeeping |
| **KX02** | auto | recall_board(view=digest) 分桶(running/ready/blocked/done) | 看板刷新 |
| **KX03** | auto | work_context(fetch=) 缺附件优雅报错(attachment_get 已折入) | 错误处理 |
| ~~WF01~~ | — | 退役：旧 Workflow 定义层已删除，当前没有 `start-reflux` 替代能力；不保留永久 skip 用例 | — |
| **WF02** | auto | workflow.py validate 全 yaml 通过 | 定义校验 |
| **WF03** | auto | workflow.py show 返回步骤 | 定义查看 |
| **RT01** | brain1 | team_roster(question) 对乱码给能力缺口提示不崩 | 路由健壮性 |
| **RT02** | auto | team_roster capability 搜索(前端→frontend) | 能力检索 |
| **RT03** | brain1 | 路由:小红书种草 → gtm 角色 | gtm 路由 |
| ~~GV01~~ | — | 退役 2026-06-15:测已删的 governance_check 7 硬门标注（consult 不再返回门信息，§9.2） | — |
| ~~GV02~~ | — | 退役 2026-06-15:同上（HITL 治理已整体移除） | — |

> round 2 共 70 条:在原 50 条上新增 memory 5 · notebook 2 · reflux 2 · kanban-extra 3 · workflow 3 · routing 3 · governance 2。

## 7. 装备面 capability-projection（资源 skill/tool；ADR 0036 底座对称重构）— 17 条

| id | zone | 用例 | 验证点 |
|---|---|---|---|
| ~~EQ01~~ | auto | `roster_resolver --selftest`(selector/绑定/A2A/role_view 基础不变量 + 资源对称) | substrate 编译期核心正确 |
| **EQ02** | auto | Notebook Authority 全局 scope：one-creator 与 idea-factory 均含 notebook-gardening | 全局能力不绑定历史 Project |
| **EQ03** | auto | `projector --selftest`(manifest IR + project(manifest,engine) + ruler conformance + 失明不变式) | 统一投影器健全 |
| **EQ04** | auto | `--plan` 产 manifest:CC→.claude/skills,Codex→CODEX_HOME/skills(源 hands.yaml projection.content) | 平台原生目标正确 |
| **EQ05** | auto | `--apply`:ruler 在场 dry-run / 缺位 guard 降级(都不崩) | 不锁死降级路径 |
| **EQ06** | brain1 | `equip.py` 为任务从本 scope 推最小 skill/tool 子集 | 推荐 JIT 引擎 |
| **EQ08** | auto | 装备 hook(equip-init)注入合法 SessionStart additionalContext | 自动推荐 hook |
| **EQ09** | auto | 装备推荐折进 `/do` 同一条预演 + equip hooks 已声明注册(as-code),无 `/team equip` 命令树 | 命令/hook 落地 |
| ~~EQ10~~ | auto | 组织树子树作用域 `scope_resources(division ~ <node>)`:选节点+子孙、跨树隔离、多层继承、防前缀误伤 | 按组织树加载资源(多层) |
| ~~EQ11~~ | auto | Hermes Role 投影完整，全部禁用原生 `kanban`，且不下发 `kanban.*` 配置 | 守住 Brain 唯一 Card/DAG authority |
| ~~EQ12~~ | auto | 统一资源注册表 resources.yaml 单一真相源 + 派生访问器保真 + 3 legacy 文件已删 | 资源注册表合一 |
| ~~EQ13~~ | auto | 资源侧对称 selector:`select_resources` + `~` 子树 + `give:{select}` 对称绑定 gen 期展开 | 底座对称(资源也有 label selector) |
| **EQ14** | auto | Manifest IR:`manifest_for_profile/scope` → 同一 schema(identity/resources)+ 同源 | 两线汇流 IR |
| **EQ15** | auto | 统一投影器:`emit_ruler` 产真 `.ruler/`(AGENTS.md+ruler.toml+skills)；`project(manifest,engine)` 不崩 | projector 后端层 |
| **EQ16** | auto | ruler 真投影 conformance:在场→CLAUDE.md+.mcp.json+.claude/skills 到达;缺→guard(都不崩) | ruler 真当投影后端 |
| ~~EQ17~~ | auto | 旧 `equip --any` / `profile_ask` 逃生舱已随 Brain MCP 退役 | 不保留不存在的兼容面 |
| ~~EQ18~~ | auto | 资源治理:`checkup resource_health`(孤儿/缺描述/重复/膨胀)随审计零-LLM 跑 | 底座对称治理(resource 同族) |

## 8. 议事面 discuss（team_discuss / 多 profile 讨论 v1, ADR 0032）— 3 条

| id | zone | 用例 | 验证点 |
|---|---|---|---|
| **DSC01** | auto | `team_discuss` 建一张带 `discuss` skill 的议事卡(异步,返回 id+started,不阻塞) | 触发面建卡 + 路由标记 |
| **DSC02** | llm | Runner principal 调团队议事时按当前 scope/policy 约束 | 议事权限边界 |
| **DSC03** | auto | `team_discuss` 拒空议题(不建卡) | 入参校验 |

## 9. ambient 面（founder-ambient 数字孪生 + ambient-officer 消费）— 2 条

> 定位:ambient = **数据层**(数字孪生·纯记录,不推理);ambient-officer = **消费层**(读记录→推理)。两条用例分别测两层。

| id | zone | 用例 | 验证点 |
|---|---|---|---|
| **AMB01** | auto | 数据层完整:`ambient.md` 5 段模板 + `ambient-officer` 入册 roster + charter 在 | as-code 记录层完好,无漂移 |
| **AMB02** | live | 消费层:`ambient-officer` 读挂载的 `ambient.local.md` → 提案 grounded 在声明的真实数据(蒙语/出海/人脉…) | 角色真读到记录 + 守人决策门 |

## 10. Journey / L6 真用户旅程 — 4 条 + 3 条发布黄金旅程

> 定位:journey 用来验“模型会不会按命令面走”，不是替代 L4 工具级 e2e。`llm` 明确花 token；`auto` journey 是零 token 的会话边界/环境负例。

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **J1** | llm | 真 `claude -p` 在真实项目里执行 `/do` 预演，只到人点头前；断言不擅自落板、不擅自建 WorkItem、项目参数不越界、读完整路由面、输出给人可审 | prompt 是否真遵守 `/do` HITL 边界，成本是否膨胀 |
| **J2** | auto | work-execution 读面契约：`pending-work`/`next-work(preview)`/`board-summary` 经网关返回合法响应，不含 TOOL_ERROR；zero token | 读面 wire 契约、gateway 连通性 |
| **J3** | auto | WorkItem 写闭环(仅隔离实例)：area→focus→project→create→get→cancel，receipt_expect 验 terminal 状态落账 | 写路径 wire 契约、域不变量；非 localhost 则 skip | 
| **J6** | auto | 直接调用项目边界 PreToolUse 门：本项目放行、跨项目拒、不传 project 注入锚、连字符 typo 拦截、无 `.oc/project` 拒绝 | 一个会话只消费所在项目卡，防影子板和跨项目误领 |

### 架构发布黄金旅程 — 3 条

这三条不并入 legacy CASE ID 审计，而由统一 registry 严格运行。`contract` 模式零模型费用；
`full` 模式会产生 API 费用，并要求所有真实依赖与业务终态都存在，不能用 skip 代替通过。

| id | 使用方式 | full 模式关键断言 |
|---|---|---|
| **GJ01** | Interactive Hand | Claude Code 安装/发现/认证调用；Codex 延续同一用户工作方式；隔离仓库精确写入且无 remote |
| **GJ02** | Unattended Runner | mode-a WorkItem、部署态 Hermes、双 Runner fencing、exactly-once、done/run_id、重启不重放、清理 |
| **GJ03** | Resident Hermes | Schedule 持久输出、Cockpit POST+SSE 真终态、飞书 WebSocket 实时连接与已消费消息证据 |

```bash
bash e2e/run.sh golden --mode contract
bash e2e/run.sh golden --mode full
bash e2e/run.sh golden --journey runner --mode full --keep
```

## 11. `/brain` 命令面 — 4 条

> 定位:`/brain` 是系统只读导航入口；优先使用当前 OC App 的 Architecture/Infra/WorkItem/Notebook 能力，
> 后台 Agent Run 是否可用由宿主提供，不在命令里伪造旧 MCP operation。
> 用户不需要学习 `actions/guide/model/flow` 这类二级命令;它们只是自然语言意图识别和旧习惯兼容。

| id | tag | 用户路径 / 断言 | 可用性观察点 |
|---|---|---|---|
| **BR01** | auto | `/brain` 命令与 resources 物化提示都是 `[自然语言问题]`,且旧 section 命令树不再暴露 | 是否避免二级命令复杂化 |
| **BR02** | auto | `/brain` 明确不保存 chat session，后台不可达时不得伪装成功 | ephemeral 边界是否清楚 |
| **BR03** | auto | frontmatter 声明的只读 operation 全部存在于当前 capability manifest | 命令与发布物是否漂移 |
| **BR04** | auto | 真实 MCP wire 可路由 `architecture/map` | 当前导航能力是否真正部署 |

### 覆盖度自检（对照创始人点名的 5 大面）
- ✅ pure chat — PC01–07
- ✅ 看板操作 — KB01–16
- ✅ cc 协同开发 — CC01–10、KB12/CP10（claude -p mock 闭环）
- ✅ team 管理 — TM01–10
- ✅ team 核心 profile — CP01–10、TM03/04
- ✅ 装备面 capability-projection — EQ02–09(部分已退役删除)

### 跑法速查
```bash
e2e/run.sh dry                 # 免费、快：所有 auto 用例
e2e/run.sh dry --tag brain1    # 加跑便宜 LKEAP 路由/consult 用例   (或 E2E_BRAIN1=1 e2e/run.sh dry)
e2e/run.sh live                # 开 claude -p mock（计量！）+ 全部 auto/brain1
e2e/run.sh llm --only J1       # 真模型 L6 journey（计量！不自动打开 headless 预算闸）
e2e/run.sh live --only CC07,CP10,KB12   # 只跑代表性子集
e2e/run.sh record PC04 pass "pure-chat 流式回复无工具调用"   # 回填 a-browser 用例
e2e/run.sh audit               # 校验 目录↔harness 一致
e2e/run.sh report              # 渲染上一次结果为 markdown
```
