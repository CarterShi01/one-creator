# Cockpit Next 系统 E2E 与 Founder 体验 Review

这份手册用于完成同一个闭环：先让 Playwright 像真人一样从 Cockpit Next 验证事实，再由 Founder 在候选环境复做关键路径，判断流程是否合理、可信和顺手。

## 0. 只验收当前产品

每个阶段开始前先做一次产品事实校准，证据优先级固定为：

1. 当前 revision 的 Cockpit 可见入口、Panel 路由、owner authority 与部署声明；
2. `e2e/coverage-manifest.json` 中仍可执行的 Journey/Case；
3. 标为 `status: current` 且与实现一致的设计文档；
4. handbook 和 runbook 只作为操作说明，若与前三项冲突就先修文档再验收。

`docs/archive/`、migration inventory、旧 `contract/full` 操作者入口、已经从当前导航消失的页面和旧名词只用于识别退役边界，不能成为通过标准。发现自动用例仍在走退役路径时，结论是“E2E 漂移”，不是产品失败，也不能为了让旧测试变绿而恢复退役功能。

本轮 Founder 递进验收按下表推进。一个阶段只有在“当前产品校准、自动正确性证据、Founder 体验判断、问题回归”四项都闭合后才进入下一阶段；表中的映射是起点，不代表现有覆盖已经充分。

| 顺序 | Founder 阶段 | 当前产品入口 | 现有系统 E2E 起点 | 当前审查状态 |
|---:|---|---|---|---|
| 1 | 项目管理 | 空间 → 项目 → 概览/材料 | J02 | 2026-09-22 revision `ed9671de` contract 预审通过；概览窄列、内部英文与保存动作首屏不可见已修复并回归 |
| 2 | 手机控制 | `/m` 消息、聊天、进行中、共享现场与语音 | J14 | 390px contract 预审通过；停止请求状态误导已修复并回归，语音真实设备/Provider 留到阶段 11 |
| 3 | 文档与笔记 | 项目文档、知识 → 笔记、Desk | J02、J06、J08 | contract 预审通过；Desk 搜索模式与回收恢复反馈、Information 分栏流水线已修复并回归 |
| 4 | 团队基础能力 | 成员与权限、团队全景 | J01、J07 | contract 预审通过；补齐成员表/Role 全景证据，修复键盘索引选择后详情落在视口外 |
| 5 | Task 协作 | 项目/全局任务看板、Root、DAG、Context | J03 | contract 预审通过；纠正 ready 语义，补齐两节点 DAG 与 Task Context 正文证据，修复任务索引加载态误导 |
| 6 | 自动化 | 项目自动路线、Attempt、Session、HITL | J04、J11、J12、J13 | 2026-09-22 J04/J13 contract 与 J11/J12 live/full 全部通过；三机语义/用量、双项目跨机自动闭环及清理均已接受 |
| 7 | 复杂团队能力 | Team Draft、taskset、provider、能力优化 | J07 | 2026-11-05 J07 已改为验证 Team 只消费 Reconciliation Draft；Session 来源采集已退役到 Agent → 知识同步 |
| 8 | 项目深度管理 | 意图、记忆、知识提升、执行材料 | J02、J03、J06 | 2026-09-22 contract 预审通过；新增 C013/C014 补齐意图图与项目记忆正文，知识提升和执行材料边界复核成立 |
| 9 | Goal 管理 | 空间 → 目标；Agent/authority 写入边界 | J02 | 2026-09-22 J02/C015 contract 通过；Agent 完整草案、Founder 单次批准、幂等 Authority 写入与 Goal owner 页刷新回读已接受 |
| 10 | Cron 定时任务 | 自动化 → Cron Hermes | J15 | 2026-09-23 J15/C140–C144 contract 通过；创建、运行产物、暂停/恢复、修改、删除与刷新清理已接受 |
| 11 | Hermes 外部媒体/IM/录音闭环 | 信息集成、消息分诊、移动语音、Notebook/Outbox | J06、J14 部分覆盖 | 2026-10-13 真实 Lark A/B 面、OAuth 滚动续期、腾讯 TokenHub ASR/TTS、手机物理麦克风转写、移动播报及聊天恢复体验均已闭合，Founder 实机验收接受 |
| 12 | 受治理的自进化闭环 | Agent 知识同步 → Team Draft → taskset/eval → apply receipt | J07 部分覆盖 | 2026-11-05 采集、Coverage 和 Draft 边界已实现；真实 Provider 的候选质量、held-out eval 与 canary 仍按独立验收，不冒充为自动修改 live prompt |

每轮结果写入本表的状态，并保留 run-id、Case ID 和当前 revision；不要使用笼统的“功能基本可用”覆盖尚未演练的阶段。

### 当前 Review 记录

2026-09-21 在 revision `87dcf4b3` 上执行 `e2e-20260921133440-a546bf6d`，J01/J02 共 2 条 Journey 自动通过且资源已清理。随后按截图和 timeline 预审发现：C011 实际是 Agent-only 创建边界而非浏览器创建；C010 没有走声明中的 Area/Goal 链且 fixture 显示 `Goals 0`；C012 只证明策略持久化，没有证明材料正文。对应 manifest、runbook 和 J02 路径已纠正。

Founder 预审暂不接受阶段 1：创建边界清楚；项目概览的四等分窄列导致中文标题过度换行并混入较多内部英文；文档规则的保存动作在六类规则之后，720px 高度首屏不可见，属于操作摩擦。扩展后的 J02 尚未完成回归，因为审查过程中工作树正在切换到 Message authority，新 migration 已删除前任收件表，但 seed/HTTP 尚未同步。禁止为旧 E2E 重建退役表；等切换闭合后按当前 Message 产品面重跑。

2026-09-22 拉取 Message production cutover 后，在 revision `ed9671de` 重跑 J02，C010/C011/C012 全部通过。随后将项目概览断点改为按工作区容器宽度裁决、将决策与项目事实标签本地化，并把文档规则保存动作移到首屏；生产构建与修复后的 J02 再次通过，阶段 1 本地 contract 预审接受。候选部署仍须由 Founder Receipt 独立签署，不能把 contract 结果冒充线上验收。

同日按最新 `/m` 实现新增 J14（C130–C133），在 390×844 Chromium 中真实经过 Account、Message、Resident、Runtime Center、Project Workspace、Omnigent Session 与 Speech capability。首轮自动链路通过后，截图发现“停止”请求已经返回 200，页面仍显示正在处理；手机聊天现已立即显示“停止请求已送达，正在等待运行结束”，修复后的 J14 再次通过。阶段 2 本地 contract 预审接受；真实麦克风采集、转写和外部媒体闭环不由无设备的 contract 冒充，将在阶段 11 使用真实 Provider 证据裁决。

阶段 3 使用 `e2e-20260922110657-e34a61bf`（J01/J06）与 `e2e-20260922110954-d1c11fcc`（J01/J08）完成公开 capability 回归，资源均为 0 且清理完成；J02 的项目文档策略已随阶段 1 回归。截图预审发现 Desk 搜索模式仍是浏览器默认按钮、回收恢复收据需滚动后才能看到，以及 Information 五阶段流水线打开详情时被抽屉遮挡。现已将文件模式本地化为分段控件、把可逆恢复收据移入首屏，并把 Information 详情改为不覆盖主区的 split 布局；J08、J06 精确 Journey 修复后均通过。阶段 3 本地 contract 预审接受，知识候选、项目文档、Notebook 原文与 Desk 文件都通过刷新后的 owner 页面回读；这仍不代表阶段 11 的真实外部媒体来源已经验收。

阶段 4 使用 `e2e-20260922113439-71d48dda` 完成 J01/J07，资源为 0 且清理完成。J01 证明 Partner 邀请、独立浏览器激活、权限先关闭后即时恢复；J07 的 C064 证明从当前 Team Role 图发现并打开真实 Tool 合同。首轮证据只留下 Partner 聊天页和 Tool 终页，无法直接审成员表与能力图，因而新增两个不含邀请码的 checkpoint。补强截图又发现从页面底部键盘索引选择 Role 后详情标题留在视口外；现已让 Role 选择自动把详情起点带入视口，并分别记录 Role 身份与目标 Tool，修复后的 J07 精确回归通过。阶段 4 本地 contract 预审接受；J07 的 Draft、taskset、provider candidate 与 learning 虽随 Journey 通过，但其产品体验结论留到阶段 7。

阶段 5 使用 `e2e-20260922114443-ec01ce34` 完成 J01/J03，资源为 0 且清理完成。首轮截图确认完整任务创建、状态推进、新浏览器恢复、依赖往返和归档均成立，同时发现原 checkpoint 把无依赖 Task 的派生 `ready` 错写成“待办”，两节点依赖刷新只在代码中断言而未留证，C023 也只读取详情查询而没有通过页面打开 Context 正文。J03 已改为明确断言“就绪”列、记录刷新后的两节点 DAG/直接上游、从“在记忆中查看”进入同一 Root Task 的事项说明并读取目标和完成标准。任务记录深链同时暴露索引未完成时页头误报“0 件已载入”，现改为如实显示“正在读取任务索引”；最终 J03 完整回归通过。阶段 5 本地 contract 预审接受；原始 `spec.md` 中的英文 Markdown 标题属于执行材料正文而非退役 UI，本轮未据此恢复旧页面或改写 authority 格式。

阶段 6 使用 `e2e-20260922120931-e0edd980` 完成 J01/J04，资源为 0 且清理完成；修复后的 J04 与 J13 又分别做了精确 contract 回归。J04 真实经过隔离 Prefect、Automation Worker、Runtime authority 与 wire-compatible Omnigent，证明 Runner 默认停用、实时能力匹配、固定 Workspace、默认 Agent、独立开启策略、唯一 Attempt/Session、CAS 接管/归还、findings、逐项 PASS 和 Root 完成。原证据只拍到 DAG 顶部或完成详情，现已把执行统计、控制版本、findings、`OC-ACCEPTANCE: PASS` 和横向完成列分别带入视口留证。J13 首轮截图又发现 execution target 只存在 URL/请求体且新 Session 瞬时误报不可见；现已显示只读“关联执行现场”typed ref，并在当前 turn 已启动时停止显示假未知状态，回归通过。

同日获得本 session 的候选环境与真实成本授权后，以 Founder `carter` 的短期 Account Session 在 `https://oc.enjoyapier.cloud` 精确执行 J11/J12。开始时核心机 `omnigent-host.service` 因 Server 重启后的连续重连耗尽而以成功状态退出，恢复既有 user service 后原 Host ID 重新 online；没有创建替代 Host 或更改 Machine 绑定。J11 最终用时 7.3 分钟并通过 C100–C105：核心 `codex-native` 使用显式 `gpt-5.6-sol`，15,793 tokens；北京与新加坡 Pi 分别使用 `brain-model`，11,072 与 8,532 tokens；三条语义答案、Host/Agent/Workspace、Machine/Harness 和运行中心对账均成立，随后三条 Session 全部结束。J12 最终用时 12.0 分钟并通过 C109–C113：`idea-factory` Task #124 只产生北京 `beijing-pi-hy3` 的一个 succeeded Attempt/Session，`algorithm_practice` Task #125 只产生新加坡 `singapore-pi-hy3` 的一个 succeeded Attempt/Session，两边都由模型写入唯一 marker findings 与 `OC-ACCEPTANCE: PASS`，最终 Task 与 Session 全部归档。

真实候选运行同时清除了几处被旧 Studio 结构带偏的 E2E：F9 用可访问 region 而不是已隐藏的普通标题；Host/Agent 图标 chip 用 accessible name 而不是空的可见文本；Codex 模型改走当前 Agent picker 内的 Models 分区；工作目录改走 `Open folder → 路径 → Use this folder`；远端 Agent inventory 等待可见 loading state 被真实 picker 替换；候选边缘的幂等只读 onboarding/runtime-center 请求允许有限重试；最后一条 Session 结束后空态不再强行清空已经消失的搜索框。所有写操作仍不自动重放，Host/Agent/模型在 Workspace 选择后再次核验，清理失败仍算测试失败。阶段 6 整体接受。

阶段 7 对 J07 的 C060–C063 做了逐图 Founder 审查。首轮合同虽然全绿，但截图暴露出取证假阳性：候选生成后仍停在启动表单、送审后只看到计数、Session 推荐转建设的两张图都只显示助手启动失败，无法从画面证明候选、待审 Draft 和建设来源。现已让 E2E 把真实候选卡、待审卡、Authority 回执和建设来源滚入视口，并把卡片状态明确为“候选待送审 / 尚未批准 / 尚未应用”和“待人工批准 / 尚未应用 Team 声明”。批准回执会明确说明尚未应用以及下一步 PR/apply，不再用卡片消失冒充上线。

产品侧同时补上了 Session 学习到建设记录的可见因果链：建设页保留推荐理由、Founder 判断理由、判断人、原始 Session 证据、建设记录 ID 和版本；Team Hermes 未连接时改为“建设记录已保存；团队助手未启动”，并给出连接执行 Provider 后继续的下一步，不再把协作者不可用误读为建设记录失败。修复后的 J07 用时 2.8 分钟，C060–C064 全部通过，最终截图逐张复核成立。阶段 7 本地 contract 预审接受；这里的 `mock` 只证明 taskset、受限预算、候选与两次人工治理边界，真实 Provider 的自进化质量和应用回执仍留在阶段 12，未被本阶段冒充验收。

阶段 8 重新盘点 J02/J03/J06 后发现，原 J02 只证明“意图 / 记忆”标签存在，并未打开真实索引和正文，隔离 Authority 也没有相应事实；旧绿灯不足以验收项目深度管理。现按当前产品新增 C013/C014：隔离项目拥有合法的 4 节点 Project Intent 图（根意图、约束、待验证前提、证据）与一份 Project Memory，浏览器分别经过 metadata 索引、按需正文、URL 深链和整页刷新恢复。过程中修复通用可访问索引的长标签与 Authority ref 叠字，并把意图状态从内部枚举本地化为“已确认 / 待确认 / 未验证”。修复后 J02 用时 2.0 分钟并通过 C010–C014。

J06 用时 2.0 分钟，C053 从 Task `findings.md` 候选、Founder 策略与保存位置审阅，到批准后中央产品文档可读且正文携带 Promotion、Task、findings 溯源，画面证据成立。J03 用时 3.1 分钟，C023 从执行 DAG 进入同一 Root Task 的六类材料；原截图未直接证明“任务记录不等于长期事实”，现把这条边界置于正文选择前单独留证，并把事项说明标题、Authority ref、目标与完成标准共同带入视口。阶段 8 本地 contract 预审接受：意图与项目记忆为 Authority 只读事实，执行材料只有经过知识提升的人工门禁才进入长期项目文档。

阶段 9 沿当前 Agent-first 产品边界扩展 J02/C015，而没有恢复已经不存在的浏览器 Goal 编辑器。Resident 接收 `/ocgoal` 后先给出包含 Area、horizon、why、success 和 owner 关系的完整草案，并明确“尚未写入 Authority”；只有 Founder 点击单次批准后，Agent 才通过认证 MCP 执行 `goal/upsert-goal`。同一 `request_id` 的重放返回 deduped 且 revision 不增加，防止审批重试生成重复 Goal；此前 `/ocgoal` 指令要求 request ID 但工具合同未接收该字段，现已补齐实体、命令、能力工具和领域回归。写入后的 Goal owner 页显示本地化状态并经整页刷新恢复。修复后的 J02 用时 2.6 分钟并通过 C010–C015，阶段 9 本地 contract 预审接受。

阶段 10 新增 J15/C140–C144，使用隔离但真实走线的 Schedule Provider 协议双替代来验证独立 Cron Hermes：先辨认实例、时区、ticker 与空态，再创建自包含工作日任务、回读完整意图、二次确认立即运行并打开含 token/Session 的完整产物，随后暂停、刷新恢复、恢复、修改节奏，最后删除并再次刷新确认不存在幽灵排期。首轮运行暴露 Schedule authority 未初始化；后续又发现 Provider 的成功运行/删除结果缺少统一 `ok: true`，导致 Panel 把成功误判为拒绝，以及拥有 `schedule.manage` 的不同 principal 可越过资源 owner 边界。现已补齐隔离初始化、应用层成功契约和 fail-closed owner 比对，并加入领域回归；页面的内部运行状态和 `local` 结果去向也已本地化。

Founder 逐图复核时没有以绿灯代替证据：运行产物最初位于内部滚动区下方，删除后用例又只断言“按钮不存在”，加载页也会假通过。现将产物滚入视口，并要求整页刷新后明确显示 Authority 回读的“当前没有任务”。最终 J15 用时 2.0 分钟，C140–C144 全部通过，阶段 10 本地 contract 预审接受；它证明 OC 到 Cron Provider 的协议与治理闭环，不冒充候选环境中的真实长期 ticker 已跨时间触发。

阶段 11 首先追溯 2026-09-14 的语音开发记录与提交：当时明确没有可调用的真实 Speech key，自动验证只使用 fake/capturing provider；当前研究文档也仍把真实设备验收列为未完成。原实现只接 OpenAI audio 协议，没有腾讯 TokenHub 适配，因此“当时已经用腾讯云 audio API 完整测过”没有代码或会话证据支持。现已增加 TokenHub 原生 JSON 适配（混元同步 ASR 与 MiniMax 同步 TTS）和 fail-closed provider factory；现有 hy3 TokenHub key 能列出语音模型，但 ASR/TTS 实调均返回 HTTP 402，故没有把它伪装成已配置能力，仍需腾讯云账户开通实际音频额度。

当前 Mobile Next 又暴露两个最新产品缺口：三 Tab `/m/chat` 没有桌面已有的回复播报入口，且双层 Session API envelope 被误解包，导致已有对话显示为空。现已在 assistant 消息内补上紧凑的 40px 播报/暂停控件，并修正 Session 恢复；目标 UI contract 与生产构建通过。该证据只证明浏览器调用当前 Speech 合同，不冒充真实 Provider 或物理麦克风。

飞书凭据泄露事件已按安全事件处理：OrgBot-v1 的 App Secret 在开放平台立即轮换，经一次性 RSA 公钥通道回写本机；OAuth 成功后 Windows 临时脚本、状态、密文、剪贴板以及 Linux 密文和 RSA 私钥均已清除。Secret 与用户 token 同时从 Docker `Config.Cmd` 移入 lark-mcp 原生环境变量，常规 argv 诊断不再泄露。

Lark B 面现已闭合。24 个官方工具冻结为 `info-interaction-officer` 的 typed Tool，经 `AgentGatewayChannel → /bindings/lark → lark-mcp` 单 target 路由，System 运行态为 ready（24 declared / 24 observed）。审查中发现此前所谓 user 主日历成功实际被双层 MCP envelope 的假成功掩盖：lark-mcp 返回内层 `isError: true`，旧 Channel 只看外层；同时 Agentgateway 的入口 Bearer 被 leaf 误认成用户 token，而 lark-mcp 0.5.1 的 Streamable transport 在没有 Bearer 时又用 `undefined` 覆盖环境 token。现已让 Channel 识别通用 `isError` 和 Lark 嵌套 `errorMessage`，Lark target 转发前移除入口 `Authorization`，并对固定 0.5.1 镜像施加精确、构建时 fail-closed 的 `USER_ACCESS_TOKEN` fallback 补丁。重新 OAuth（含 `offline_access`）后，刷新脚本真实滚动 access/refresh 两枚 token、强制重建 leaf；随后同一路径再次成功读取 tenant 群列表和 user 主日历。小时级 crontab 已安装，不再拿一次短期 access token 冒充长期能力。

Lark A 面也已用真实飞书群完成。LangBot 创建并绑定只含 `one-creator/oc-forward` 的无模型 transport pipeline；由于 LangBot 插件子进程清空继承环境，Information Hermes key 和目标群改由 Compose secret 文件注入。`MongoAI讨论群` 中带真实 `@OrgBot-v1` 的消息 `OC-FEISHU-E2E-20261013-E` 进入 Information，事件 `info_0fad994474fcf4c998fe3558` 依次经过 received、enriched、triaged、actioned、delivered；Outbox `delivery_901ae9c9a8a694b197269362` 发送 `OC-FEISHU-E2E-PASS-20261013-E`。飞书 API 回读确认回复的 `parent_id` 与 `root_id` 都等于原消息 `om_x100b63d4dd9208bcc25f1e7a6e89cc8`，不是另开消息冒充原线程。

腾讯 TokenHub 真实音频能力随后在明确费用授权下完成开通：`hy-asr-3.0-preview` 与 `minimax-speech-2.8-turbo` 均显示运行中、按 Token 计费；新建的 `one-creator-speech` 专用 Key 只允许这两个服务，并限制为每日 100K tokens。服务端 capabilities 回读 provider、ASR/TTS model 与 voice 均正确。真实适配器先合成 54,708-byte MP3，再准确转写为“你好，这是一段阶段11语音验收测试。”；产品 HTTP 边界的首轮回放则发现共享 Host 把 MCP 专属 Content-Type 规则错误施加给二进制 API，导致 `audio/mpeg` 在到达 Speech route 前返回 400。现已把 JSON-only 校验限定为 `POST /mcp`，仍保留共享 Host/Origin 防护，并加入二进制 Host 回归。重启生产容器后的 `/v1/speech/synthesis → /v1/speech/transcriptions` 真实闭环返回 200：生成 51,828-byte MP3，并准确转写“你好，这是修复后的完整语音链路测试。”。

Windows Edge 的 Founder `/m/chat` 已真实进入录音动作，但该远程桌面同时停止了 `AudioEndpointBuilder` 与 `Audiosrv`、未枚举出音频端点，当前用户也无权启动系统服务，因此浏览器正确失败且没有上传空音频；这不能算物理麦克风证据。该尝试还暴露原提示把权限、无设备和系统不可用统一显示成“无法启动麦克风”，现已按浏览器标准错误分类为权限、无设备、占用/系统音频和启动中断四类可执行提示，生产前端构建通过。阶段 11 当前只剩在具有真实麦克风的手机上完成采集、转写和播放体验验收，不能用合成音频回放或无音频端点的远程桌面冒充。

手机首次真实录音已成功经过浏览器采集与产品 HTTP 边界，但 TokenHub 返回空文本，页面如实报 `speech provider returned an empty transcript`，因此仍未签署物理设备通过。`auto/zh` 对照排除了语言参数；差异集中在移动 Safari 的 `audio/mp4` 容器声明。TokenHub 适配器现仅在 `m4a` 得到合法空响应时以 `mp4` 声明重试一次，正常请求不增加费用，并有精确回归覆盖。排查期间控制台的 API 示例把专用 Key 完整渲染进自动化输出，旧 `one-creator-speech` 已立即停用；替代 `one-creator-speech-r2` 仍只允许两项语音服务、每日 100K tokens，真实 TTS→ASR 轮换验证通过，服务已切换，临时私钥、密文与剪贴板均清除。

后续 iPhone 实机排查先修正生产容器未正确读取根项目环境导致的 Provider 401，再将单次录音约束统一为 240 秒、10 MB。移动 Safari 录音不再把分片容器直接冒充完整文件发送，而是在浏览器端解码后规范化为 16 kHz、单声道、16-bit PCM WAV；真实手机语音最终返回有效转写。消息内播报随后改为持续可见的 ChatGPT 风格动作，并在真实 Edge 中验证播报、暂停、继续和自然结束。移动聊天同时补齐当前标题、最近聊天抽屉、新建、搜索、时间分组与会话选择，过滤内部 system/tool 消息并稳定页面滚动结构。2026-10-13 Founder 完成手机复做后确认整体通过，阶段 11 接受。

阶段 12 不沿用阶段 7 的 mock 结果冒充真实自进化。原计划要求真实 Provider 从 Session 证据生成受限候选，经人工审核后实际应用 Team 声明，再由新 Session 验证行为变化并留下可追溯应用回执。由于本轮尚未形成足够明确的实验对象和成功标准，Founder 于 2026-10-13 决定将其延期到独立实验，不作为本轮阶段 1–11 发布收口的阻塞项。

## 1. 从唯一入口选择回归范围

在仓库根目录执行：

```bash
# 日常开发：根据 Git diff 选择最小完整 Journey 集
bash e2e/run.sh check

# 最低关键链路
bash e2e/run.sh check --feature manual-work

# 主动验证一个用户功能，或先查看 planner 为什么会选择它
bash e2e/run.sh check --feature automation-control
bash e2e/run.sh check --plan

# 当前可执行的全部 Journey
bash e2e/run.sh check --all
```

候选环境真人验收使用 `bash e2e/run.sh review`；它保留线上数据，并通过
`bash e2e/run.sh status` 找到 run-id，确认后执行 `bash e2e/run.sh cleanup <run-id>`。`contract/full`、
area/Journey/Case 选择是迁移期维护者接口，不是日常 Founder 流程。

`contract` 构建并提供生产版 Cockpit Next，启动隔离的 Panel、OC App、Prefect Server/Worker、Information Delivery Worker 和确定性外部 Provider wire。自动 Task、Resident 与 Information Officer 的外部动作都使用运行时 Hand 凭据经认证 MCP 进入产品边界。它使用临时数据根和合成凭据，不读取仓库 `.env`，也不调用付费模型；浏览器不拦截产品 API。

## 2. Journey 目录

| Journey | Founder 完成的业务目标 | 重点 Review |
|---|---|---|
| J01 | 错误登录关闭失败、深链恢复、退出、邀请与成员权限 | 身份、范围和权限后果是否清楚 |
| J02 | 从方向进入 Agent 已创建的项目，确认创建边界、维护长期材料策略，并在 Founder 批准后写入 Goal | Area/Goal/Project 关系、Agent-only 创建边界、Goal 写入治理与材料归属 |
| J03 | 创建人工 Task，推进状态、查看 DAG/Context、归档 | 看板、完整任务和执行 Task 是否容易区分 |
| J04 | 配置自动执行，形成 Prefect Attempt/Session，接管、归还并自动完成 | 自动化落点、控制权、证据和完成可信度 |
| J05 | 在 Resident 助理中完成会话、批准、真实 Notebook 写入、澄清、排队、插入和停止 | 连续工作现场、有后果动作边界与 owner 页面结果 |
| J06 | 分诊外部信息，观察 Officer 富化、判断、Outbox 送达与回执，再快速记录、审核知识并读取 Notebook 原文 | 来源、个人判断、Officer、可靠送达和长期知识归属 |
| J07 | 审核 Team Draft、taskset、provider candidate 与学习建议 | 建议、验证、批准和应用是否分层 |
| J08 | 新建目录、上传、阅读、移动、回收和恢复文件 | 路径、etag、回收可逆性与刷新恢复 |
| J09 | 签发一次性程序配置、关闭秘密、撤销和设备授权 | 一次性秘密与长期台账是否明确分离 |
| J10 | 查看来源/存储健康、连接诊断和双 Role Map | unknown/unreachable 不冒充健康，声明与运行面不混淆 |
| J11 | 从执行现场进入核心 Codex、北京 Pi、新加坡 Pi | 三台机器精确落点、真实语义回复、模型标识与非零 token |
| J12 | 在两个项目分别发起北京/新加坡 Pi 自动 Task | Project→Runner→Machine 不回退；findings、PASS、Attempt、Session 构成闭环 |
| J13 | 从桌面消息或执行现场进入 Resident 对话 | 同一 Founder、PC 深链、Task/Session 上下文与后续控制路径一致 |
| J14 | 在 390px 手机指令台从消息进入对话，并新建 PC 共用的 Project Session | 当前 `/m` 三入口、上下文刷新恢复、共享 Session 精确落点与语音 fail-closed |
| J15 | 安排、运行、暂停/恢复、修改并删除一项 Cron Hermes 工作 | 调度实例身份、自包含任务、完整产物、持久状态与清理是否可信 |

机器清单以 `e2e/coverage-manifest.json` 为准；不要用页面点击数或一个笼统百分比代替 Case 的业务义务。

## 3. 先审自动证据

每轮结束都会生成：

```text
output/playwright/system/
  founder-review.md
  stack-process-tail.json
  report/index.html
  test-results/<journey>/
    timeline.json
    01-*.png
    trace.zip          # 失败时
    video.webm         # 失败时
```

按以下顺序判断：

1. 先看命令退出码和 HTML 报告，不把失败 Journey 送去发布验收；
2. 按编号查看截图，确认动作前后页面身份、范围和状态；
3. 查看 `timeline.json` 中的可见结论、HTTP method/path/status 与脱敏 authority 摘要；
4. 失败时打开 trace，对齐页面、请求与首个不成立的不变量；
5. 自动化/启动问题再看 `stack-process-tail.json`，它只保存隔离进程的脱敏尾日志；
6. 打开 `founder-review.md`，确认每个 Checkpoint 只出现一次。

若 artifact 出现真实 Cookie、Authorization、密码、token、完整 prompt/transcript 或 Provider 原文，立即停止传播并按泄露事件处理。`output/` 只留本机且已 gitignore。

## 4. Founder 在 Cockpit Next 亲自复做

使用 Founder 本人的正常 Cockpit 身份和专用验收项目。`release` 与 `review` 必须是同一个 Founder principal；二者
只在数据是否自动清理上不同。先在 `founder-review.md` 选择本轮 Journey，然后只通过页面操作：

1. 从正常登录入口进入，确认当前身份、项目范围和构建版本；
2. 按清单中的“自动可见结论”复做业务动作，不调用 API/MCP/数据库捷径；
3. 每个关键写入后整页刷新；涉及身份恢复时退出并重新登录；
4. 对每个 Checkpoint 填写 `符合 / 有摩擦 / 错误` 和一句原因；
5. 一次性秘密只判断呈现和消失，不截图、不复制进 Receipt；
6. 将问题写回对应 Case ID，并回填到其所属用户功能。修复后用 `bash e2e/run.sh check --feature <feature>`
   重跑完整 Journey；维护者仍可在迁移期使用精确 Case 选择定位。
7. 最后填写 Founder Acceptance Receipt 的总结、阻断项、非阻断摩擦、Review 人和时间。

J04 人工 Review 特别检查：

1. 新 Runner 默认 disabled，Machine → Hand → Agent 关系是否易懂；
2. Workspace、默认 Agent 与“开启自动化”是否是清晰的三个边界；
3. automatic Task 进入 DAG 后，Attempt、Session、运行状态是否能被非实现者理解；
4. “人工接管/归还自动控制”的后果与反馈是否足以防止并行误操作；
5. 自动完成后，Task 状态、succeeded Attempt、`findings.md` 与逐项 `acceptance.md` 是否共同构成可信交付；
6. 返回项目看板后，Root Task 是否位于“完成”列且刷新仍成立。

J11/J12 人工 Review 还要检查：从 Cockpit 进入 Studio 的身份交接是否自然；选择 Machine、Agent、Workspace 时
是否足以避免误选；真实回复返回后 Cockpit 是否能恢复相同 Session；automatic Task 是否明确显示唯一 Attempt、
Session、执行机器、模型发布的 findings 与逐项 PASS，且北京任务没有跑到新加坡（反之亦然）。

## 5. 候选环境自动验证

只有目标是可清理的专用环境、Provider 费用和数据边界已经确认时，才运行 `full`。所有真实值只经当前进程或 secret store 注入：

```bash
export OC_E2E_COCKPIT_ORIGIN='https://candidate.example'
export OC_E2E_SESSION_TOKEN='<short-lived token from secret store>'
export OC_E2E_PROJECT='<dedicated test project>'
export OC_E2E_CORE_HOST_ID='<current core Host id>'
export OC_E2E_BEIJING_HOST_ID='<current Beijing Host id>'
export OC_E2E_SINGAPORE_HOST_ID='<current Singapore 2 Host id>'
export OC_E2E_CODEX_AGENT_ID='<registered Codex agent id>'
export OC_E2E_PI_AGENT_ID='<registered Pi agent id>'
export OC_E2E_CORE_WORKSPACE='<core test workspace>'
export OC_E2E_BEIJING_WORKSPACE='<Beijing test workspace>'
export OC_E2E_SINGAPORE_WORKSPACE='<Singapore test workspace>'
export OC_E2E_BEIJING_PROJECT='<Beijing canary project>'
export OC_E2E_SINGAPORE_PROJECT='<Singapore canary project>'
export OC_E2E_BEIJING_RUNNER='<Beijing Pi runner>'
export OC_E2E_SINGAPORE_RUNNER='<Singapore Pi runner>'
bash e2e/run.sh release
```

公开的 `release/review` 不接受普通测试账号替代 Founder Session，也不接受账号密码或本地登录回退；
`OC_E2E_SESSION_TOKEN` 必须来自已完成 WorkOS 登录的短期 Founder Account Session。不要把真实值放进命令参数、仓库文件、截图或 CI 日志。`full` 中创建的资源必须带本轮唯一
标识并可归档/释放；清理失败就是测试失败。Contract 产生的
确定性 Agent 回执只证明协议装配，不得用于签署 J11/J12 或任何模型语义验收。

## 6. 发布接受标准

候选发布同时满足：

- 受影响 Journey 自动全绿，关键发布至少通过 smoke；
- 浏览器没有产品 API mock，关键动作真实经过 Next → Panel → OC App → authority；
- 写入结果经 reload、重登或新 context 恢复；
- 没有重复 Attempt/Session、未解释的 cleanup 或敏感 artifact；
- `founder-review.md` 的阻断项为空，所有摩擦都绑定 Case ID；
- 本地 diff 和待提交文件通过凭据扫描，不包含真实账号、token 或运行制品。

详细架构、选择规则与迁移门见 [`docs/design/80-verification/e2e.md`](../design/80-verification/e2e.md)。
