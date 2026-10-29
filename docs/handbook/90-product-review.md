# Handbook 产品差距与 Cockpit Next Review

> **历史评审快照（2026-09-14）**：本页保留当时的产品审计证据，不再代表当前产品合同。Area、Goal、Memory、Desk 等旧对象已由 `docs/adr/0144-project-tree-is-the-single-content-model.md` 统一到 Project 层级、Tag 与 Resource；当前用户流程以本手册其他章节为准。

这不是另一套用户流程，而是用 handbook 验收产品实现的工作表。handbook 正文描述最终应有的体验；本页记录当前差距、实现顺序、测试证据和 Founder 实际体验路径。

## 产品裁决

当前能力完整，但入口仍以内部模块和运行概念组织。最终体验采用四层渐进披露：

1. **今天**：需要我的决定、继续现场、当前主线；
2. **Project**：目标、Workspace、完整任务、结果和三个下一步；
3. **开始工作**：先问清楚 / 现场做 / 自动做；
4. **高级与诊断**：Area/Goal、DAG、Machine/Agent/Runner、Team、Architecture、Authority receipt。

当前产品采用 `tenant-access-v2`：Account 只负责认证，Authorization 统一按 Tenant、角色、能力与 Project 成员关系实时裁决访问；个人数据按用户隔离，项目数据按成员协作，组织数据按角色治理。该后端边界不会引入新的前端“空间”概念，也不改变既有空间、知识和 Message 导航；权限管理只进入 System。

以下内容不再作为新用户前置知识：十个命令、Host/Harness/Runner 区别、Prefect/Omnigent 品牌、Project 声明的全部字段、先去工作台配置再回项目建 Task。

## 为什么这样排序

这套顺序不是对现有导航的翻译，依据是用户在每一步真正新增的能力：

1. 没有身份，任何状态都不能安全归属，所以账号先于一切；
2. 没有执行环境，代码 Project 无法形成真实闭环，所以先接机器，但此时不要求配置某个 Project；
3. Project 是方向、工作、知识和环境的共同 scope，所以在选择工作方式之前确定 Project；
4. Workspace 是 Project 与机器的唯一连接点，确认一次后应成为默认值；
5. “先问清楚 / 现场做 / 自动做”是同一个意图的三种执行深度，不应是三个互不相干的产品入口；
6. Task 只在需要跨时间、恢复或交接时出现，避免把所有对话都强迫成项目管理；
7. 结果先验收、后沉淀，防止运行输出未经判断直接污染长期知识；
8. Team 与系统拓扑是能力治理和诊断面，放在主工作闭环之后渐进披露。

这里的“默认值”分两层：人工现场只继承当前账号最近使用的 bound Workspace；automatic Task 继承 Project 明确配置的共享执行 Workspace。两者不能共用一个 readiness 开关，否则新成员会被同事的绑定误判为已完成，或在现场做时被错误派往团队 Runner 的机器。

方向治理在索引中位于 Project 前，是因为 Owner 创建长期 Project 时应先知道它服务哪个 Area/Goal；但普通受邀成员和第一次快速闭环可以跳过，由现有 Project 带入方向。这是有意的双速路径，不是遗漏。

## 被否决的产品形态

| 方案 | 为什么否决 |
| --- | --- |
| 按后端模块编一本功能字典 | 用户仍要自己把 Account、Hands、Work、Automation、Memory 串起来，正是本轮要消除的问题 |
| 只有编号目录，没有章间下一步 | 文件顺序正确仍会让用户每章读完回到模块菜单重新决策；旅程章节必须自己交接到一个推荐下一步和少量真实分支 |
| 让所有人先学十个 Agent 命令 | 命令是客户端快捷方式，不是产品心智模型；换客户端还会暴露投影差异 |
| 登录后先展示完整全景 | 首屏库存不能回答“现在该做什么”，还会把 partial/unavailable 混进注意力 |
| 每次 Session 都手选 Machine/Agent/Workspace | 重复选择扩大误操作面；Project 已确认的路线应默认继承，仅在歧义时展开 |
| 把 Assistant、Workbench、Automation 当三套对象 | 同一意图会产生三份状态和三条恢复路径；三者只能是共享 Project/Task 事实的使用线路 |
| 用聊天记录保存项目进度 | transcript 属于 Provider，无法代替可查询、可验收、可跨 Session 的 Task Context |
| 自动任务允许人直接点完成 | 会绕过 findings/acceptance 和真实 Session 证据，页面绿色不再可信 |
| 把 Project 文件都放 Desk | Desk 是 principal 级未分类空间，会制造没有强制力的目录约定和错误归属 |
| 把 ResourceScope 做成新的前端“空间”或导航层级 | ResourceScope 是后端授权边界，不是产品空间；用户进入系统后直接看到其身份与授权范围内的既有功能，权限管理只进入 System |
| 个人现场与自动执行共用一个 Project Workspace | 会让同事的机器替新成员完成 onboarding，也让 manual Session 依赖团队自动路线；两者必须共享 Project 身份但分别解析物理环境 |

## 所有新流程的统一页面合同

每个步骤都必须同时提供：

- **目的**：用户为什么现在做它；
- **最少输入**：只收集当前决策真正需要的字段；
- **预览**：有后果的动作写入前展示目标、范围和不可逆部分；
- **进行中**：显示当前系统在等什么，不用无期限 spinner；
- **完成标准**：可见的对象、状态、时间和 receipt；
- **下一步**：只给 1 个推荐动作和少量替代；
- **就地恢复**：失败保留输入、位置和 identity，说明缺哪个前置条件；
- **持久验证**：刷新、重登或新 context 后再次读同一 authority。

没有“下一步”和“恢复”的成功页，只完成了接口调用，没有完成用户旅程。

## Handbook 治理

- 本目录只描述用户目标、操作、完成和恢复，不复制内部接口说明。
- 新的用户可达能力在发布前必须更新索引、对应章节、H-ID 和 Journey/Case 映射。
- 旧顶层 runbook 若仍有运维价值，改为面向 operator，并在开头指向 handbook；不得继续充当平行用户手册。
- 页面帮助深链使用稳定 handbook 章节，不链接 ADR、brief 或源码行。
- 网页手册只能在发布时由本目录生成到同源 `/handbook/`；不得维护第二份网页正文，也不得把用户送到 GitHub 或第二个 OC 前端域名。
- `/handbook/` 是独立静态文档边界；不存在的章节必须返回 `404`，不能由 Cockpit SPA fallback 伪装成成功页面。
- 每个旅程章节必须以“下一步”结束，提供一个推荐动作和少量真实条件分支；不能让用户读完后回模块菜单猜接下来去哪。
- 文档示例不含真实账号、Host、Workspace、token 或 Provider 原文。
- 每次 Founder Review 后，把结果写入本页 Review 记录；正文只在产品裁决改变时修订。

## 当前能力与主要摩擦

| ID | Handbook 目标 | 当前事实 | 判断 | 修改方向 |
| --- | --- | --- | --- | --- |
| H01 | 首次登录后有连续 setup journey | 已有 Account → Machine → Project → Workspace 的 authority 投影与单一下一步 | candidate | Founder 验证首次与重登恢复 |
| H02 | 首个 Owner 可安全从部署引导建立 | 已有 hash-only 安装授权、fragment 链接、Web 首建和永久关闭门 | candidate | Founder 在空库演练一次，确认 secret 不进日志/截图 |
| H03 | 机器接入后继续到 Project/Workspace | readiness 成功后可直接继续到 Project | candidate | 用真实新机器验证返回路径 |
| H04 | Project 首页是一站式开始工作 | 已有 Start/Continue/Automate action rail，并单独投影“我的现场环境”与团队自动路线 | candidate | Founder 判断主次及两类 Workspace 是否清楚 |
| H05 | 一次选择问清楚/现场做/自动做 | 已有统一 Start Work composer，共用一份意图输入 | candidate | 同一句意图复做三条线路 |
| H06 | 机器/Workspace/Agent 只在有歧义时选择 | manual 继承当前账号最近 bound Workspace；automatic 继承 Project 路线，歧义项进入高级披露 | candidate | 验证两条路线互不冒用，缺失/冲突时不猜测 |
| H07 | “今天”是行动入口 | 已重组为决定 / 继续 / 主线，resume 为有界只读投影 | candidate | 用真实 Session 检查排序与返回 |
| H08 | Task → 开始工作自动带入完整 Context | Task 详情已有单一开始/继续动作并继承 Project 路线 | candidate | 退出重登后恢复同一 Session |
| H09 | 自动配置是 Project 内三步向导 | Project 内已有 Workspace → 默认 Agent → 启用向导 | candidate | 验证每步预览、revision 与刷新 |
| H10 | 密码重置和设备丢失有用户闭环 | 已有中性申请、Owner 预览签发、一次性 grant、改密撤销全部旧会话 | candidate | 两个浏览器验证旧 session 真正失效 |
| H11 | 材料落点由用途选择并完成一次单写入 | Task 结果已有六种用途选择器；仅 Notebook 能携带来源进入可提交表单，其余目标目前只导航到 owner 读页面 | partial / deferred | 本产品阶段不补其他 owner workflow；保留为后续阶段显式缺口，不用导航冒充完成 |
| H12 | 一个 handbook 是唯一用户帮助入口 | 顶栏只有一个“使用手册”，按 28 个 Surface 深链到同源 `/handbook/*.html`；18 份页面由本目录随同一 immutable release 生成，旧材料和 GitHub 不再承担产品入口，缺失章节返回 `404` | candidate | 在 Today、Project、Start Work、连接与运行中心抽查章节映射、章末下一步与返回 Cockpit |
| H13 | 当前 Session 可完成时不制造 Task | “现场做”默认建立个人 Project Session；只有跨 Session 跟踪、交接或正式验收时才建立 Task | candidate | 同一句意图分别走直接与跟踪路径，核对 Task 数量与恢复位置 |
| H14 | Resident 澄清后无损回到同一工作意图 | Project 往返已有 24 小时有界的 clarify → discussing → ready handoff；任意持久 Resident Session 也可选择 Project 后转入同一 Start Work。Conversation 是恢复来源，浏览器状态只负责字段保真；返回后不预选执行方式 | candidate | Founder 验证刷新/关闭预览后的原 Session 恢复、零 Task、来源可见，以及随后三种执行选择只写一次 |
| H15 | Area、Goal 与 Focus 可按第 03 章在 Cockpit 治理 | 当前 Cockpit 只读 Area/Goal/Focus；Goal/Area upsert 与 Focus update 在 OC 模块存在，但没有完整 Panel/UI 旅程，Area budget/status 更是有意不允许普通 Tool 修改 | gap / deferred | 本产品阶段不实现；未来必须建立 Owner-only 协议，不能把 controller 字段塞进通用 intent |
| H16 | L1/L2/L3 都经过同一计划预览后一次确认 | Start Work 与 Resident 已共用 planning context、validate、完整预览、exact-digest commit 和 receipt 恢复；确认前零 Task，确认后一次幂等提交并打开 Root DAG | candidate | Founder 用线上 Review revision 验证 L1 与 L2/L3 的心智模型、刷新恢复和最终确认 |

## 实施顺序

每一批都必须形成“可见动作 → Panel/OC 传输 → Authority 终态 → 刷新恢复”证据。

### P1：首次使用与 Project 起步

- H01 首次使用检查单；
- H03 接机后的连续下一步；
- H04 Project readiness 与开始工作入口；
- H12 应用内 handbook 帮助入口。

### P2：统一开始工作

- H05 模式选择 composer；
- H13 现场工作与 Task 持久化分离；
- H14 Resident 澄清往返与同一意图恢复；
- H08 Task 一键进入 Context 现场；
- H09 Project 内自动执行向导；
- H06 默认路线与高级披露。

### P3：日常循环与恢复

- H07 “今天”行动首页；
- H10 密码/设备恢复；
- H11 统一材料落点；
- H02 首个 Owner Web bootstrap。

### P4：计划治理与后续阶段

- **本阶段**：H16 计划治理，L1/L2/L3 共用 validate → preview → exact-digest commit；
- **后续阶段**：H15 方向治理，把 Goal/Focus 普通协作写入与 Area Owner-only 控制分离；
- **后续阶段**：H11 完整落点，选择用途后进入真正可提交的 owner workflow，而不是停在只读页面。

P4 不是把更多字段堆进现有表单。它要复用已经存在的 Goal、Work planning、Memory、Project Knowledge 与 Team authority，只补窄传输、确认边界、来源 handoff 和刷新回读。Area budget/status 属于 Owner 控制器，不能为了快速接 UI 而复用任何 active 成员都可提交的 `/api/intent`。

## Founder Review 路径

实现批次完成后，在候选 Cockpit Next 只通过页面复做：

本轮 Founder Review 只验收桌面 Web（建议 1440px 或更宽）；手机与移动端布局不在当前产品阶段范围内。

1. 用新邀请激活账号，确认进入 setup journey；
2. 接入一台从未注册的机器，批准设备授权，确认 readiness；
3. 从完成页直接创建/选择 Project，并在真实仓库绑定 Workspace；
4. 从 Project 首页发起同一个意图，分别检查“先问清楚”“现场做”“自动做”三个分支；“现场做”再分别检查直接完成与启用跟踪；
5. 完成一次 Resident 澄清并返回同一 Project，确认目标、摘要和来源仍在，再选择执行形态；
6. 从 Task 一键进入现场，退出、重登并恢复同一 Session；
7. 创建 automatic Task，处理一次 HITL，接管后归还，检查证据完成；
8. 回到“今天”，确认待办消失、结果与下一步出现；
9. 将一条结果分别尝试保存，确认 destination chooser 能解释为什么去 Memory/Document/Knowledge/Team draft；
10. 模拟机器离线、Provider 不可达和 CAS 冲突，确认状态与恢复动作可信；
11. 在 Today、Project、Start Work、连接与运行中心分别打开帮助，确认进入 handbook 对应章节，并能从章末“下一步”继续完整旅程。

每步记录 `符合 / 有摩擦 / 错误`，并绑定上表 H-ID 与对应 E2E Case。一次性秘密只判断出现和消失，不截图。

当前 Founder Review 验收标为 `candidate` 的 H01–H10、H12–H14 与 H16。H11 只体验用途判断和 Notebook 写入，其他落点不进入本阶段验收；H15 完全延期，不要求 Founder 重复证明控件不存在。

### 当前 P1 候选体验（已发布到线上 Review revision）

当前工作树已经把 P1 收敛成四个可单独 review 的页面变化；它们不改变原有业务对象，也不引入另一份持久化 setup 状态：

- **H01**：激活成功后回到“今天”，按 Account → Machine → Project → Workspace 显示由权威事实投影的首次使用进度；只突出一个下一步，四项确认后自动退出；任一来源不可用时显示未知并允许重试。
- **H03**：机器 readiness 成功页沿用首次旅程投影：能消歧时直接继续到该 Project 的个人 Workspace，多个 Project 时选择，没有 Project 时创建；用户不再停在 Machine/Agent 库存页，也不被固定丢回列表。
- **H04**：Project 首页以“开始工作”为唯一新工作入口；“继续已有现场 / 配置自动执行”明确为已有工作的快捷方式，并把 Project 带入目标页面。
- **H12**：全局顶栏只有一个“使用手册”入口；它按当前 Surface 指向同源 `/handbook/` 下的稳定 HTML 章节，网页由 `docs/handbook` 唯一源生成并随 Cockpit 原子发布。
- **H07（部分）**：一级入口已从“消息”改名为“今天”；attention/resume/focus 的完整重组仍留在 P3。

建议 Founder 先走下面这条短路径判断产品方向，再进入后续 P2：

1. 用邀请链接激活用户，确认激活后不是回到旧深链，而是进入“今天”的首次使用进度；
2. 在进度中进入接机，完成后直接继续到 Project；
3. 打开一个 Project，确认“开始工作”是唯一的新工作入口，“继续已有现场 / 配置自动执行”不会与它争抢语义；
4. 分别打开一个主入口和两个已有工作快捷方式，确认 Project 已预填，且取消/返回后仍回到同一 Project；
5. 分别在“今天”、接机、Project、“开始工作”和运行中心点击顶栏帮助，确认依次进入 06、02、04、05、08 章，并能从章末“下一步”继续，而不是回模块菜单猜路径。

本批后端新增的只是只读 `/api/first-use` 投影：读取接机 readiness、可见 Project 和该 Project 的 Workspace 确认状态；不读取完整 Runtime Center 库存，不写入“用户做到第几步”。

### 当前 P2 候选体验（已发布到线上 Review revision）

P2 沿用现有 Project、Task、Task Context、Session 与 Runtime authority，没有建立新的工作对象：

- **H05**：Project 的“开始工作”展开同一份意图表单；目标只输入一次，再选择“先问清楚 / 现场做 / 自动做”这一条执行深度轨。
- **H05/H14（澄清往返）**：选择“先问清楚”只建立一份 24 小时内有效的浏览器会话 handoff；它依次记录 `clarify → discussing → ready`，Resident 回复后由用户明确带回原 Project。目标、完成标准、约束、澄清摘要与 Assistant Session 来源一并恢复；此时不预选执行方式，也没有创建 Task 或执行 Session。只有后续 Project 工作成功开始后才清除 handoff。浏览器 handoff 丢失时，原 Resident Conversation 仍可再次发起 Project 工作预览。
- **H14（任意对话转工作）**：任何已有回复的 Resident Session 都提供“转为 Project 工作”；用户先明确目标 Project，再把最后一轮目标、回复摘要和 Session 来源带入统一 Start Work。Project 列表不可达时不得猜测目标，也不得先创建 Task。
- **H05/H13（现场）**：“现场做”默认直接建立当前账号的个人 Project Session，不创建 Task；只有勾选“需要跨 Session 跟踪、交接或正式验收”时，才创建一个可恢复的根 Task，并把目标、完成标准与约束写入同一 Task Context。
- **H05（自动）**：“自动做”始终创建一个可恢复的根 Task，并把目标、完成标准与约束写入同一 Task Context；写入成功后进入该 Task，而不是另建一条浏览器状态。
- **H08**：完整任务详情只给“开始或继续工作”这一条主动作；进入人工执行 Task 后，Project、Task Context 和当前账号最近使用的 bound Workspace 自动继承。
- **H06**：当前账号 Workspace 所在机器上只有一个兼容 Agent 时直接成为“开始工作 · Agent”主动作；存在多个兼容 Agent 时必须明确选择，不能借用团队自动化 Runner 的默认 Agent。已有 Session 收在高级选择内。个人环境未确认或运行事实不可达时不猜测，保留 Task 并给出恢复入口；Project 自动路线不充当个人环境。
- **H09**：自动模式在写入前预览 Project Workspace → 默认 Agent 路线；路线未确认时仍可保存 automatic Task，但明确停在待配置状态。“配置自动执行”在 Project 内依次完成 Workspace、默认 Agent、开启三个有预览的 authority 写入；Runtime Center 只保留高级配置和诊断。

Founder 可用同一个 Project、同一句意图走下面的短路径：

1. 点“开始工作”，填写目标、逐行完成标准和约束，切换三个执行深度，确认输入不丢、路线预览随选择变化；
2. 选择“先问清楚”，确认 Resident 已带入 Project 与草稿；发送前刷新仍可恢复，Task 数量不变；发送后进入同一 Assistant Session，等待回复完成，再点击“回到 Project 选择执行方式”；
3. 确认回到原 Project 的同一 Start Work：目标、完成标准和约束无需重输，Resident 摘要与 Assistant Session 来源可见，三个执行方式均未被默认选中，Task 数量仍不变；然后选择“现场做”但不启用跟踪，确认直接进入个人 Project Session，Task 数量不变；从现场返回后仍回到同一 Project；
4. 用同一句意图再次选择“现场做”并启用跟踪，确认只新增一个 manual Task；即使团队自动路线未配置，打开它后仍使用当前账号的 Workspace；只有一个兼容 Agent 时直接开始，多个时必须明确选择；
5. 开始 Session 后退出再进入该 Task，确认可打开同一 Session，Task Context 仍在；直接 Project Session 也能从运行中心恢复；
6. 再创建一个 automatic Task：路线就绪时显示 Machine → Agent，未就绪时显示真实缺口和“创建，等待运行配置”；
7. 打开一条不是从 Project 发起的历史 Resident Session，选择“转为 Project 工作”，明确选 Project；确认最后一轮目标、回复摘要和 Session 来源进入同一预览，且此时 Task 数量不变。

这批把“新工作从哪里开始”与“已有工作去哪里继续”分开，但没有删除任务看板里的专家级创建器；后者仍用于直接拆执行 Task，不作为新用户的主路径。

### 当前 P3-H07 候选体验（已发布到线上 Review revision）

“今天”不再只是“消息”的改名：首页用固定三段回答“要决定什么 / 从哪里继续 / 为什么现在做”，然后才显示完整待办列表。

- **决定**只取尚未处理、真正需要人的事项，并把最高优先级一项作为单一入口；
- **继续**由 Panel 提供最多 4 条的只读 Session 投影，页面最多展示 3 条，携带原 Project、Task、Session 与 origin 返回现场；不向浏览器下发 Runtime 全量库存；
- **主线**只读取 Focus authority 的主线和第一个本周落点，不加载 Area/Goal/Project 全量列表；
- resume 来源失败时显示“继续位置暂时未知”，绝不显示“没有可恢复现场”；partial 同样显式标注；
- 新工作从当前注意力对应的 Project 直接进入统一 Start Work；没有稳定 Project 时先进入 Project 选择。

Founder 短路径：在“今天”依次打开第一项决定、第一条可恢复现场和方向依据；从现场返回后确认仍回到“今天”；断开 Runtime 来源后刷新，确认决定与主线仍可用，而继续栏只显示未知。

### 当前 P3-H11 部分体验（已发布到线上 Review revision）

完整任务详情新增“沉淀这件事的结果”，先问未来复用范围，再选择唯一正文 authority：Task Context、Notebook Source、Project Memory、Project Documents/Git、Knowledge candidate 或 Team draft。

- 选择器本身不写入，也不把同一正文复制到多处；
- Task Context 直接回到本次执行记录；
- Notebook 是当前唯一可从 chooser 直接写入的落点，并自动带入 `task://…` provenance；用户提交前仍为零写入，取消会清除 handoff URL；
- Memory 先进入既有项目结论，Documents 进入文种/存储策略，Knowledge 进入候选审核，Team 进入 draft；这些位置继续遵守各自 authority，不用前端假装已有统一写接口；
- 选择器在桌面任务详情窄栏中保持单列，不产生横向溢出。

Founder 短路径：打开任一完整 Task → 展开沉淀选择器 → 判断六种用途说明是否能做出唯一选择；进入 Notebook 后确认类型为“带出处的结论”、来源已预填且尚未写入；取消后 URL 与表单草稿退出。其他落点目前只检查分类和返回路径，不把导航当作写入完成。

### 当前 H16 线上候选体验

Review 地址只有 <https://oc.enjoyapier.cloud/>；当前 immutable revision 为
`review-handbook-31f97762-20260914b`。`oc-next.enjoyapier.cloud` 已退出 Nginx，不是备用入口。
实现代码尚未合入远端 `master`，这个 revision 只用于 Founder 体验与裁决。

按同一个 Project 依次走两次“开始工作”：

1. 输入一句目标和至少一条完成标准，选择“现场做”并开启跨 Session 跟踪，再选择“一个 Task 足够”。
2. 点击“预览单一 Task”。确认页面先展示 `VALIDATED PLAN · L1`、整件工作的目标/成功标准、唯一 Root、manual/automatic、精确写入集合和不可变回执说明；此时 Task 看板不应新增卡片。
3. 点击“返回修改”，确认原目标与完成标准仍在；再次预览后只点击一次“确认此计划并建立完整任务”，应直接打开新 Root Task。
4. 返回 Project 再开始一件明显需要多个 workstream 的工作，选择人工或自动偏好，再选择“先规划完整工作”。进入 Resident 后，输入框应已带入目标、完成标准、约束以及 `work/planning/plan-work`，并明确“确认前不得提交”。
5. 发送后等待 Resident 调用 `validate-plan`。终态预览应是 L2 或 L3，并完整列出所有 Task、真实依赖、最终 Root、Profile/Hand 分配、manual/automatic 与 capability gap；若候选无效，确认按钮必须禁用并显示全部问题。
6. 在确认前刷新页面，预览必须从 Conversation 的 Tool 结果恢复；浏览器 sessionStorage 只能恢复旅程绑定，不能成为 Plan authority。
7. 点击一次确认，Cockpit 必须提交预览中的 exact digest，并进入该计划唯一的 Root Task。若提交响应在网络中丢失，页面应先读取同 digest 的 immutable receipt，再恢复到原 Root，不制造第二组 Task。

记录三类判断：单 Task 也先预览是否显得多余；复杂工作由 Resident 规划是否自然；完整 DAG 的信息密度是否足以确认、又没有变成专家配置表。自动证据不能替代这三个产品判断。

### 当前 H12 同域 Handbook 候选体验

直接打开 <https://oc.enjoyapier.cloud/handbook/>。它和 Cockpit 属于同一个 canonical origin、同一个 immutable revision；网页正文只由 `docs/handbook` 构建，不在前端维护副本。当前阶段只按 PC Web 体验：

1. 在“今天”点击右上角“使用手册”，确认新标签直接进入“每天从‘今天’开始”，不是 GitHub、目录首页或第二个 OC 域名。
2. 回到 Cockpit，依次进入接机、Project、Start Work 和运行中心，再打开帮助；应分别进入 02、04、05、08 章。
3. 在任一章节确认左侧旅程轨道标出当前位置；右侧“本页内容”能跳到当前段落；章末“下一步”先给一个推荐动作，再给少量真实分支。
4. 从“下一步”或底部上一章/下一章继续两次，确认仍在同一套顺序、术语和事实中；点击“回到 Cockpit”返回唯一产品入口。
5. 把地址中的章节名改成不存在的值，确认得到 `404`，而不是看似成功的 Cockpit 登录页。

记录两类产品判断：当前页面直接进入对应章节是否比固定目录更省决策；左侧完整顺序、右侧页内目录和章末下一步是否足够但不过载。页面样式、链接和自动测试通过不能代替这两个判断。

### 后续阶段缺口（不要误记为本轮 Founder 体验失败）

- **H15**：空间目标页没有“新建 Goal / 新建 Area / 更新 Focus”动作。直接把现有 `/api/intent` 接成 Area 表单不合格，因为它不能安全调整 budget/status，也没有 Owner-only 身份裁决和全局 100% 预算预览。
- **H11**：结果选择器已经解决“应该去哪”，尚未完整解决“带着来源怎样在目的地只写一次”。Memory、Document、Knowledge candidate 与 Team draft 需要各自 owner 表单和 receipt；不得增加一个复制正文到六处的统一写接口。

Founder 已裁决 H15 与 H11（Notebook 之外）不进入当前产品阶段。它们继续保留在理想 handbook 和覆盖表中，避免未来把缺口遗忘或误报为完成；但不再阻断本轮 H16 Review、实现提交或 system E2E 升级。

### 当前 P3-H02/H10 候选体验（已发布到线上 Review revision）

这两条不是登录页上的装饰入口，而是 Account authority 新增的完整安全协议。`account.v2` 只追加三张授权/申请表，不改写历史 20 条 migration；bootstrap 与 reset 明文只在签发响应出现一次，数据库持久化只保留 SHA-256 hash。

- **H10 申请**：登录页“无法登录”只收账号 ID；已存在、未知、停用和格式错误均返回同一句中性结果。真实活动账号会在“系统 → 接入与权限 → 成员与权限”显示“请求恢复”。
- **H10 签发**：Owner 先看到后果预览，再确认签发 30 分钟链接；新签发会立即作废同账号旧链接，但不提前踢掉当前会话。链接只保存在页面内存，关闭后无法回读。
- **H10 完成**：重置 secret 放在 URL fragment，Cockpit 读取后立即清除；新密码成功落库时提升 session epoch、作废所有未完成 reset grant 和 request，并签发新浏览器会话。当前 Panel 同步清除本实例中该账号的身份缓存；其他实例最多遵循既有 60 秒撤销 SLA，Account authority 的下一次 token 校验则立即拒绝旧会话。停用账号不能靠改密恢复。
- **H02 首建**：空 Account authority 由本机 operator 签发 15 分钟 install-session 链接；Web 收集账号 ID、显示名和密码，成功后建立唯一 Owner、写安全 receipt，并因账号数不再为零而永久关闭。失效、已用和已关闭统一显示不可用。

空库演练先完成显式 SQL 初始化/升级与 Account authority 激活，再在私有主机运行：

```bash
uv run python -m oc_app.modules.account.adapters.users \
  --database /absolute/path/to/object.db \
  bootstrap-link --cockpit-url http://127.0.0.1:4173/app
```

命令只把明文链接输出到当前终端，不写 `.env`。远程部署可以把 `--cockpit-url` 指向已审核的 HTTPS Cockpit；该 URL 的 fragment 不会随首次页面请求发送给 Web Server。

Founder Review 分两段，且不要截取含 secret 的页面：

1. 在空测试 authority 签发 bootstrap link；打开后确认地址栏 fragment 立即消失，建立首个 Owner 后刷新原链接显示关闭，并确认普通登录可用；
2. 再次运行 `bootstrap-link`，确认返回 `bootstrap_closed`，不能建立第二个 Owner；
3. 用 Partner 浏览器从一个 Project 深链打开“无法登录”，提交真实 ID；再提交一个不存在 ID，确认两次文案完全一致；
4. 在 Owner 浏览器打开成员与权限，确认只有真实账号出现“请求恢复”；点“签发重置”，在确认前检查没有网络写入；
5. 确认签发并通过独立渠道打开链接，设置新密码；确认仍回到原 Project 深链；
6. 刷新同一 Panel 实例上的 Partner 旧浏览器，确认立即被要求重新登录；多 Panel 部署再确认其他实例不超过 60 秒撤销 SLA。旧密码、同一 reset link 和此前另签的一条 reset link 均不能再使用；
7. 停用该 Partner 后重复签发/消费，确认密码恢复不会绕过停用状态。

## 自动验证映射

| Handbook 段 | 现有 Journey | 需要新增或扩展的 Case |
| --- | --- | --- |
| 账号激活与恢复 | J01 | UI contract 已覆盖 bootstrap/reset；J01 的“账号 ID”定位、bootstrap/reset 与真实双浏览器 system E2E 待 Founder review 后一起固化 |
| 接机与程序授权 | J09、J10、J11 | 接机后连续 CTA；断点恢复 |
| Project 与材料 | J02 | Project readiness；Workspace 连续绑定；H15 方向治理待补 |
| 规划与人工 Task | J03 | Start Work 三分支；Task 一键进入现场；H16 已有本地与线上候选证据，待 Founder review 后固化 system Case |
| 自动执行 | J04、J12 | Project 内向导；默认路线少一步 |
| Resident 助理 | J05 | 对话转 Project work |
| 信息与知识 | J06、J08 | destination chooser 单写不变量；H11 非 Notebook owner workflow 待补 |
| Team | J07 | 从工作能力缺口到 draft 的连续路径 |
| 系统恢复 | J10 | unknown/unavailable 的就地修复与返回路径 |

运行入口保持唯一：`bash e2e/run.sh contract affected`；真实机器和模型语义再用 `full`。实现未覆盖前不得通过降低断言、mock 产品 API 或把目标流程改回现状来获得绿色。

## 全章验收矩阵

这张表防止只验收本轮新增控件、却漏掉完整用户旅程。`candidate` 只表示实现和局部自动证据已经存在；必须同时得到 Founder 可用性判断，并在其裁决后把稳定路径固化进对应 system Journey，才可改为 `accepted`。

| Handbook | 用户闭环 | 当前自动证据 | Founder 最短判断 | Review 后固化 |
| --- | --- | --- | --- | --- |
| 00 从这里开始 | 账号 → Machine → Project → Workspace → 首件工作 → 今天 | H01/H03/H04/H05/H08 UI contract | 用全新 Partner 从邀请开始，不借助内部 ID 完成一次 manual Task，再从“今天”恢复 | J01 + J02 + J03 跨 Journey 首次闭环 |
| 01 账号 | 邀请、登录、深链、退出、恢复 | J01；H02/H10 UI/Account contract | 两浏览器完成邀请、错误登录、深链恢复、退出、改密和旧会话撤销 | 扩展 J01 bootstrap/reset 双浏览器 Case |
| 02 接入机器 | Agent 引导、设备批准、readiness、撤销 | J09/C083；H03 UI contract；J11 real-agent | 新机器按页面一句话完成接入，确认成功页只给 Project 下一步；撤销后不可调用 | 扩展 J09 接机完成/断点恢复；J11 保留真实 Agent 证明 |
| 03 方向 | Area → Goal → Focus → Project 方向链 | J02/C010；Today focus 只读 contract；H15 gap | 当前只判断既有方向链是否可读；新建 Goal、调整 Focus 与 Area Owner 治理待实现后再验收 | 扩展 J02 Goal/Focus 写入、Area Owner-only 预算与返回路径 |
| 04 Project | 打开/创建/接管、Workspace、材料策略 | J02/C011–C012；H04/H09 UI contract | 新 Partner 无需分配即可打开团队 Project；创建与接管各走一次，刷新后目标、目录和文档策略仍唯一 | 扩展 J02 shared-team 可见性与 readiness/Workspace 连续绑定 |
| 05 选择工作方式 | 同一意图选择问清楚/现场/自动 | H05/H06/H13 UI contract | 同一句意图依次走三条线，再比较“现场直接完成/启用跟踪”，确认不重复输入且不制造多余 Task | 扩展 J03/J04/J05 的统一 Start Work 起点 |
| 06 每日循环 | 决定 → 继续 → 主线 → 新工作 → 收尾 | H07 UI/Panel contract | 制造一项 HITL、一个可恢复 Session 和一个 Focus，验证排序、返回与未知状态 | 扩展 J04/J05/J10 的 Today 汇合 Case |
| 07 规划与 Task | 直接完成、Root Task、DAG、Context、验收 | J03/C020–C025；H13 UI/Hands contract；H16 Panel 35/35、浏览器主路径 5/5、线上发布合同 2/2 | 用同一 Project 比较直接 Session、L1 单 Task 与 Resident L2/L3；确认前刷新且零 Task，确认后只出现一张完整 DAG | J03 加入 direct Project Session、统一 composer、planning digest/receipt commit 与默认路线 |
| 08 交互式工作 | 本机 Agent/Cockpit 启动、绑定、恢复、结束 | J03；J11 real-agent；H08/H13 UI contract | 从 Project 直接开始一次，再从 Task 开始一次；退出、重登、分别恢复，最后释放而不丢 Task | 扩展 J03；J11 保留真实 Session/模型/用量证明 |
| 09 自动执行 | Project 路线、automatic Task、HITL、接管/归还、验收 | J04；J12 real-agent；H09 UI contract | 在 Project 内三步配置，执行一次 HITL 与接管归还；人工不能绕过自动验收 | 扩展 J04 新向导；J12 保留跨机真实完成证明 |
| 10 Resident | 对话、批准、讨论转工作、Schedule、停止/恢复 | J05/C040–C043；H05 clarify contract | 从 Project 草稿进入对话，批准一次有后果动作，转成唯一 Project work 并恢复 Session | 扩展 J05 clarification handoff 与单写入 Case |
| 11 信息与知识 | 分诊、Notebook/Desk、Task Context、知识晋级 | J06 + J08；H11 partial UI contract | 当前验证用途选择与 Notebook 单写；其余目的地等 owner workflow 补齐后再逐项验证 provenance/receipt | 扩展 J06 destination chooser 与各 owner 单写；J08 保留 Desk 生命周期 |
| 12 Team | 能力全景、咨询、draft 审核、能力演进 | J07/C060–C064 | 从真实能力缺口进入 Team draft，拒绝一次、批准一次，确认都保留 receipt | 扩展 J07 从结果选择器进入 draft 的连续路径 |
| 13 恢复 | 登录、Machine、Workspace、Session、自动 Task、CAS、来源不可达 | J01/J04/J10；fail-closed UI contract | 逐个断开来源，确认“未知/不可达”不冒充空或成功，恢复后回到原对象 | 扩展 J10 深链原位恢复与 CAS Case |
| 14 Owner | 首建、邀请、能力权限、停用、重置、凭据台账 | J01 + J09；H02/H10 Account/UI contract | 空库首建，再完成邀请、收权、改密、停用、撤销凭据；新成员自动看到团队 Project，其他成员不受影响 | J01/J09 增加首建、shared-team、恢复和按账号撤销 |
| 15 速查 | 页面、命令、术语和 authority 与真实产品一致 | migration inventory、route fixtures、Help link contract | 从当前页面帮助进入对应旅程章节，再经章末下一步或索引抽查入口和术语，不出现第二套用户心智模型 | 将词汇/入口断言加入各 Journey，不单建功能字典测试 |

Founder Review 记录时每章只能选择：`符合`、`有摩擦`、`错误`、`未演练`。自动测试通过不能代填前两项；`未演练` 不能视为接受。

## Review 记录

| 日期 | Revision | 范围 | 自动证据 | Founder 结论 | 遗留 H-ID |
| --- | --- | --- | --- | --- | --- |
| 2026-09-13 | 工作树（未发布） | P1 + H07 命名 | Panel 23/23、Core 13/13、build/lint 通过；UI contract 新旅程与 66 个旧场景通过，4 个既有性能/刷新门禁未绿（Workbench 已在无本批改动的基线复现）；a11y 55/55（1 项加载时序单独复跑通过） | 待体验 | H02、H05–H11（H07 部分完成） |
| 2026-09-13 | 工作树（未发布） | P2 H05/H06/H08/H09 | lint、架构边界、CSS token、生产 build、diff check 通过；Core 13/13、迁移清单通过；统一开始工作与 Project 配置旅程 5/5；新增页面布局 2/2、桌面/手机 a11y 4/4 | 待体验 | H02、H07、H10–H11 |
| 2026-09-13 | 工作树（未发布） | P3 H07 | Panel 25/25（含 resume 排序/预算）；Today 行为与返回 4/4、fail-closed 1/1、布局 1/1、桌面/手机 a11y 2/2；最终整批回归待收口 | 待体验 | H02、H10–H11 |
| 2026-09-13 | 工作树（未发布） | P3 H11 | 单 authority 与 Notebook provenance 旅程 1/1；桌面/手机布局 1/1、a11y 2/2；Core 13/13、迁移清单通过、生产 build 通过 | 待体验 | H02、H10 |
| 2026-09-13 | 工作树（未发布） | P3 H02/H10 | Account recovery 领域 1/1、真实 Account HTTP（含空库 bootstrap）通过；Owner module contracts 18/18；Panel 26/26（含精确撤销缓存覆盖）、Cockpit 行为 3/3、布局 2/2、桌面/手机 a11y 4/4；迁移 append/并发/备份抽检通过，生产 build/lint 通过 | 待体验 | Founder 实机体验；review 后升级 system E2E |
| 2026-09-13 | 工作树（未发布） | P1–P3 浏览器收口与术语 | 本地适用 UI 场景 168 个：167 个在完整串行运行通过；唯一旧账号字段定位修正为“账号 ID”后定向 1/1，通过；release-quality 另行 4/4，Core 13/13。public-release 必须在已部署候选与期望 revision 上独立运行，不计入本地 UI server | 待体验 | Founder 按全章矩阵演练；随后升级 system E2E |
| 2026-09-13 | 工作树（未发布） | P2 H13/H14 直接现场与 Resident 工作转换 | Task Session 合同通过；Panel 30/30、Owner module 18/18、Core 13/13、迁移清单 28/67/55、生产 lint/build 通过；完整 Smoke 68/68，后续新增的 Project authority 不可达恢复与两个 H14 主路径定向 3/3；另有 M7 桌面/手机 a11y 2/2 和 Start Work 桌面/手机布局 1/1 | 待体验 | Founder 验证真实 Resident 回复质量、历史 Session 转换与直接 Project Session；review 后升级 system E2E |
| 2026-09-13 | Handbook v1.1（已被 2026-10-15 裁决取代） | 账号与 Project 访问心智模型 | 当时反查 Account permission policy、session/credential project projection 与 Work 共享团队合同，记录了旧的小型互信团队假设 | 已取代 | 以 ADR 0143 与 `tenant-access-v2` 为当前权威 |
| 2026-10-15 | tenant-access-v2 | 多用户数据隔离 | Account/AuthN 与 Authorization/AuthZ 分离；个人、Project、Tenant 三类 ResourceScope 统一裁决；既有前端信息架构不变，System 增加权限管理 | 已实现 | 按 tenant-access-v2 cutover runbook 完成迁移与发布验收 |
| 2026-09-13 | 工作树（未发布） | H01/H04/H06/H08 Workspace 语义收口 | Panel 30/30；Project Workspace、Task Session 与 Runtime Center 领域检查通过；生产 build/lint/CSS token 通过；Cockpit 完整流程 66/66；未绑定 Session 按账号 Host 隔离，Task-bound Session 保持团队可见 | 待体验 | Founder 分别用两位成员的机器核实个人 Workspace/未绑定 Session 互不冒用，并确认修改自动路线不影响另一人的 manual Session |
| 2026-09-13 | 工作树（未发布） | H05/H06/H13 现场工作与 Task 分离 | Project Session、Task Session、Runtime Center、Project Workspace 契约通过；Panel 30/30、Owner module 18/18、应用根 270 个 Tool 编译且新 Tool 可发现；Core 13/13、迁移 28 Surface/67 action/55 route、生产 build/lint 通过；Cockpit 完整 smoke 67/67 | 待体验 | Founder 用同一句意图比较直接现场与跟踪 Task，并以两个兼容 Agent 验证必须明确选择；review 后再升级 J03 system E2E |
| 2026-09-13 | Handbook v1.2 | Handbook → 实现反向覆盖审计 | 逐章反查 Cockpit、Panel 与 OC authority：H11 仅 Notebook 具备来源 handoff 与可提交表单；H15 领域命令未形成安全的 Cockpit 旅程，Area controller 不能复用通用 intent；H16 Work 已有 validate/commit/digest 领域能力但尚无 HTTP/Panel/UI 合同 | 待裁决 | H11 `partial`；H15、H16 `gap`。Founder 先评审现有 candidate 心智模型，再按 H16 → H15 → H11 补齐并升级 system E2E |
| 2026-09-13 | `review-h16-d5405937-20260913a`（线上 Review） | H16 L1/L2/L3 统一计划确认；本阶段范围裁决 | Work planning、HTTP 与应用根检查通过；Panel 35/35、Core 13/13、H16 浏览器 5/5、migration 28/71/57、生产 build/lint、公网桌面/手机发布合同 2/2、桌面/手机 a11y 67/67；全量 UI 行为/布局首轮 87/93，其中四项功能断言完成后仅耗时超阈值，另两项浏览器会话超时；确认遗留 system E2E 进程造成高负载并清理后，原六项保持原阈值定向 6/6；线上带鉴权 planning context 返回 `oc.planning-context/2`，Worker、Cron 与数据库 sidecar 复核稳定；服务器只启用 `oc-cockpit`，旧 `oc-next` 无 HTTP 响应；旧 system J01/J09 因仍定位“用户名”而停在已改名的“账号 ID”，按约定留待 review 后升级 | 待体验 | Founder 裁决 H16；H15 与 H11 非 Notebook owner workflow 延期，不阻断本阶段完成 |
| 2026-09-13 | Handbook v1.3 | 顺序目录升级为可连续执行的闭环旅程 | 00–15 共 16 个旅程/速查章节的最后一个二级标题全部为“下一步”；每章给出一个推荐动作和少量条件分支；相对 Markdown 链接检查通过，18/18 文件具备唯一 H1 | 符合 | 后续新增章节必须同时满足“完成标准 + 下一步”，不能只把页面功能写成孤立说明 |
| 2026-09-13 | `review-h16-f5ef9d68-20260913b`（已替代） | H12 上下文帮助 + H16 及此前候选 | Today、接机、Project、Start Work、运行中心的帮助链接映射行为 1/1；lint、架构边界、CSS token 与生产 build 通过；公网 revision 桌面/手机 2/2，Panel/Gateway local smoke 与 gzip 检查通过 | 待体验 | Founder 判断“当前页 → 对应手册章节 → 章末下一步”是否比固定目录入口更自然，并继续裁决 H16 |
| 2026-09-14 | `review-handbook-31f97762-20260914b`（当前线上 Review） | H12 同域唯一 Handbook + H16 及此前候选 | 18/18 Markdown 生成静态 HTML且不发布源文件；生成器 4/4、脚本单测总计 5/5、28 Surface 映射、Core 14/14、帮助旅程 1/1、production/Docker build、线上 PC public release 1/1；总览/06 章 marker、H1、revision、CSP 与 no-store 成立，缺失章节为 `404`；线上只启用 canonical `oc-cockpit`，`oc-next` 无 HTTP 响应 | 待体验 | Founder 按 PC 路径判断上下文直达、阅读信息密度与连续下一步，并继续裁决 H16；移动端不在本阶段范围 |
