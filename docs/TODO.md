# OC 开放事项台账(TODO)

> 项目级"挂着的事"单一清单 —— 已定但没做完 / 等某条件 / 等创始人拍板的开放项。
> 规矩:一项一行块,写清 **状态 · 归属 · 堵点 · 下一步 · 引用**;做完就删(不留已完成噪音,历史在 git)。
> 详情各归其位(ADR / runbook / design),这里只放指针 + 当前卡在哪。**不写真 IP/凭证**(见 [[dont-commit-ips-acl-to-git]])。

最近更新:2026-07-29

---

## Task Plane(ADR 0077 · P1-P5 已落,尚未部署)

- **A2A-native Task Plane 运行层待实施**:P0 已完成架构冻结——Task 升一级协议域,A2A 1.0 core
  原样采用,Brain MCP 承载 runtime(不新建服务),平级 Agent 的 self/peer 路径与 Hermes 可选协调并存,
  backend port/Infra provider/Brain adapter 三分归属,Cockpit“运行”迁 TaskProjection。
  P1 已建 `task/core + materialize`,pin A2A `v1.0.1` proto/hash 与 SDK oracle,并通过 schema、
  负例、生成漂移和官方 ProtoJSON fixture 门;它不改变生产运行路径。
  P2 已补 Infra schema/validator 与只读 resolver,声明 `infra://hermes-kanban` logical backend 和
  `brain-task-store` substrate;provider 健康由依赖确定性归并,容量无权威数字时为 unknown。
  P3 已建 neutral SQLite Store、policy、TaskAttempt lease/CAS、依赖传播、binding saga state、
  Artifact ref 门与 backup/restore/doctor。P4 已注册 scoped
  `task_send/get/list/cancel + claim/report/complete/artifact`,Team Agent authority、worker 失明、
  v1→v2 Store migration 与 A2A wire 门均有自测;backend 默认关闭。代码尚未部署到 Brain 实例。
  P5 以 Team 声明的 Agent capability 跑通 Claude Code self、Claude Code→Codex peer delegation、
  follow-up 新 Task/同 context 并行、旧终态不可回生、Brain restart 幂等恢复;测试硬阻断 hermes_cli。
  状态:P0-P5 完成·P6 待开工 · 归属:architect/dev · 堵点:Hermes binding saga/legacy coexistence ·
  下一步:P6 经唯一 Hermes 反腐层实现 find_by_created_by + Task↔Card 可恢复 binding,再开 backend 写路径 ·
  引用:[`docs/design/task-plane.md`](design/task-plane.md)、
  [ADR 0077](adr/0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md)、
  [`docs/briefs/task-plane-spec-and-implementation-plan.md`](briefs/task-plane-spec-and-implementation-plan.md)。
- **OC 自有 Task 命名整体迁移为 WorkItem（暂缓，本轮不改）**:WorkItem 已是产品/领域对象，A2A Task
  只是它的协议表示；当前代码仍保留了当初抽象 Task Plane 时引入的大量 OC 自有 `task` 命名，容易让人
  误判系统同时存在 WorkItem 与 Task。未来要一次性跨仓收口：`task/`、`brain-mcp/native/task`、
  `task_*.py`、Store/table、MCP 工具、OC URI/ref、projection/read-model 字段、Cockpit type/component/file、
  deep-link/query 与“Task Plane”文档名统一改为 `workitem`；Hermes vendor `tasks` 仅在 adapter 出口称
  `HermesCard`。**唯一保留 Task 的地方是 A2A protocol adapter/wire**：官方 `Task`、`TaskState`、
  `SendMessage`、ProtoJSON 字段与 conformance fixture 原名不动。迁移不得新增第二对象、第二 Store 或复制
  状态，始终保持 `1 WorkItem = 1 Brain-owned A2A Task representation`。
  状态:📌 已记·延后 · 归属:architect/dev · 堵点:需 one-creator + oc-cockpit 原子迁移并处理已部署后
  ref/DB/deep-link 兼容 · 下一步:部署前评估是否可直接 breaking rename；若已有真实数据/消费者则先做
  reader-first alias + DB migration，再删除所有 OC 自有 Task 兼容名 ·
  引用:[`docs/design/task-plane.md`](design/task-plane.md) §3/§4/§8.4。

---

## 基础数据存储与灾备（未来）

- **基础业务数据从 Git 文件迁到数据库 authority，并定时备份到 `oc-cockpit-bus`**:当前 Goal/Project/
  WorkItem/Team/Infra 等基础业务数据仍有相当部分以 YAML/JSON/Git 文件充当运行真相；未来应先盘点边界，
  再迁为数据库唯一 authority（SQLite/Postgres 按并发、部署与恢复实测选型），不长期双写。代码、协议、
  migration 与设计文档仍留主仓 Git；人读文件至多是数据库生成的 export/seed，不再被运行时反向当真相。
  定时灾备使用数据库原生的一致性 snapshot/logical dump（不得直接复制 live SQLite/WAL），附 schema version、
  manifest、checksum，压缩并在本地加密后推到私有 `oc-cockpit-bus` 的专用 backup 分支/路径；加密密钥留在
  Git 外，访问继续使用 repo-scoped deploy key。bus 在这里**只是一份离线备份介质**，不得恢复为 Cockpit
  在线读写主路、陈数据 fallback 或第二 authority。必须同时定义有界保留策略（日/周/月轮转与体积上限）、
  备份失败告警、定期 restore drill，以及恢复后 schema/行数/checksum/关键查询验收；Git 对大二进制与高频
  备份不合适，设计阶段需用真实数据量验证，超阈值时由对象存储承载 payload、bus 只存加密 manifest/ref。
  状态:📌 已记·待设计 · 归属:architect/infra-manager/dev · 堵点:数据域盘点、DB 选型、敏感度分级、
  RPO/RTO、保留周期与真实体积均未冻结 · 下一步:写 ADR/brief → 列出现有文件 authority 与迁移顺序 →
  做“一域数据库化 + backup → 空库 restore”狗粮试点，再决定是否吸收现有 `kanban.db` 无备份项。

---

## Semantic Catalog 权限模型（待重新调研）

- **重新审视 `private` 卡与 Founder/Partner 双生成物是否属于过度安全化遗留**:当前 Semantic Card 同时有
  `audiences` 与 `exposure(public/scoped/private)`，构建器再按接收者生成 Founder/Partner 两份目录，Partner
  包排除 private 卡并裁掉不可见关系。这个模型安全上保守，但可能把“内容敏感度、对象授权、接收者分辨率、
  运行时 scope”四件事重复表达，带来双 artifact、悬空关系、漂移门和理解成本；尤其静态 Catalog 本身已是
  消毒后的 metadata，而 Memory/runlog/Artifact 正文另有运行时授权读面，早期对安全的过度追求可能仍投影在
  这套概念里。**当前实现先保留，不凭直觉降级安全边界。**
  状态:📌 已记·待调研 · 归属:创始人 + architect · 堵点:真实威胁模型、静态卡敏感度分级与 Partner 产品边界
  尚未重新取证 · 下一步:盘点哪些卡确有不可披露内容 → 区分内容敏感度与对象 scope → 对比“单一 canonical
  Catalog + 每请求 policy 投影”和“构建期双生成物”的泄漏面、复杂度、漂移与 token 成本 → 用对抗测试验证后
  再写 ADR，决定保留、合并或删除 `private`/双生成器概念 ·
  引用:[ADR 0078](adr/0078-cockpit-local-semantic-catalog-runtime-context-and-action-registry.md)、
  [`docs/design/semantic-handbook.md`](design/semantic-handbook.md)。

---

## 目标层 / 组合层治理(ADR 0073-0075)

- **project-learner 的"判断质量"验收待补跑**:B1(goal 声明层)· B2(project-ops 机械脊柱)·
  B3(角色 + SOUL + cron 哨兵)已落地,但**本机没有 `hermes` 二进制**,
  凡要真跑 profile 的验收都没做 —— 现在只证明了它**不会乱来**(能力闸:`resolve_resources()=={}`),
  **没证明它说得对**(该合并的合了没、该闭嘴的闭了没、注入挡不挡得住)。
  状态:**已开单，球在核心机** · 归属:创始人（核心机）·
  堵点已消失（部署线 `2026-07-26-oc-cockpit-deploy/013` 已关单）·
  下一步:跑 `python3 tools/verify_goal_layer.py --json out.json` ——
  它把 brief §9.9 里**能被机器判的全部自动化了**（安全矩阵 / 能力闸负例 / 注入 / 静默路径），
  只剩判断质量六条特征与浏览器需人判 ·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md`](handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md)、
  [`docs/briefs/project-learner-spec-and-plan.md` §9.9](briefs/project-learner-spec-and-plan.md)。
- **S3/S4 拿不到真数字**（B5 已落地，**但真数据未验**）:看板已能按项目切
  （`kanban_tools.board_activity()` 聚合查询 + 快照 `boards` 顶层键），S3 不再永久降级。
  ★ 卡上没有时间戳（只在 `task_events`，且 `events_since` 是 oldest-first+LIMIT 拿不到"最近一次"）
  是当时才发现的，因此新增了聚合查询。
  开发机没有 `kanban.db`，**所以真数据下的读数一次都没看过**。
  状态:已实现·待验收 · 归属:创始人（核心机）·
  下一步:`verify_goal_layer.py` 的 **T1-C**（S3 不再降级 / boards 有 `last_move_at`）·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md`](handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md)、
  [`docs/briefs/project-instance-attribution-spec-and-plan.md`](briefs/project-instance-attribution-spec-and-plan.md)。
- **阻塞根源:全仓没有 per-project token 成本源**。B5 实施时核实:`usage/sweep.py` 的两个探头
  (`hermes_usage_scrape` = skill 激活计数 · `gateway_scrape` = 网关 prometheus)与 `otel_ingest`
  (只折叠 skill 事件)**都不是 token、也都没有 project 维度**。
  所以 S4 的注意力份额现在只能跑 `cards-only` 基准(按卡动估算,已在输出里显式标明精度低),
  而不是设计的 `cost+cards`。
  状态:待设计 · 归属:architect · 堵点:需要一个**带 project 属性的用量探头**(新工作,不在 B5 范围)·
  下一步:先想清楚 token 在哪一层能被归到项目(手侧 OTLP? 网关？卡侧？)·
  引用:[`docs/briefs/project-instance-attribution-spec-and-plan.md` §1.3](briefs/project-instance-attribution-spec-and-plan.md)。
- **阈值未经真实数据校准**:`project/project-ops/thresholds.yaml` 的 7 个阈值是**拍的**
  (idle 30/90 · mismatch 15/30 · blocked 14 · 归属 20%)。第一版必然要么太吵要么太哑。
  状态:待观察 · 归属:创始人 · 堵点:B5 已落地,现在缺的是**时间** —— 核心机连续跑 4-6 周 ·
  下一步:按实际噪声率调一次(**改 yaml 不改代码**)。
  ⚠️ 判据要先定,否则"感觉太吵"会变成随手改阈值:
  **高频误报**(标了 high 但你看完什么都不做)→ 调松;**漏报**(你自己发现的问题它没标)→ 调紧 ·
  引用:ADR 0074 §五代价 3。

---

## 记忆横切面(未建 · ADR 0076 概念层已命名)

- **记忆这一层整体未建**。概念层已给它命名并标"待建"
  ([`docs/design/concept-hierarchy.md`](design/concept-hierarchy.md) §2:三域向上溢出成消息、
  向下沉淀成记忆,一出一进两个横切面),但**实现整体延后**(创始人 2026-07-27 定:先写清意图与目标,
  后面再讨论形态)。缺口有三条硬证据:① `BrainSnapshot.learning` 编译到 `CockpitSnapshot` 时被整个丢掉;
  ② `memory` 是意图 target 却不是频道(**能写不能看**,唯一的写读不对称);
  ③ 双向 bus 的 scope 就是 `team + memory`,两者平级但只有 team 有频道。
  状态:待讨论 · 归属:创始人 + architect · 堵点:形态未定(独立 tab vs 横切)+ §3.1 的 cron 可观测前置未做 ·
  下一步:按 brief 讨论定形态 → 先补 cron 进 doctor → 再落 runlog ·
  引用:[`docs/briefs/memory-plane-intent-and-goals.md`](briefs/memory-plane-intent-and-goals.md)。
- **`runlog-export` 未实现,而 CLAUDE.md 曾声称它存在**(`runlogs/` 自动抽取 + 自动 git)。
  2026-07-27 已把纲领改标"待建"并指向 brief —— **纲领里的错误信息比缺失更危险**,
  它会让读的人(和 agent)按"已经在自动归档"来推理。
  状态:已止血(文档已更正),实现待做 · 归属:architect · 引用:同上 brief §4.2。
- **记忆污染少一层缓解**。ADR 0075 §6.2 的三层是 ① 能力闸 ② SOUL 写死 ③ 定期清理;
  原计划的第四层"公网来源天然隔在 runlog 侧"随记忆层一起延后了。
  故在分级建起来之前,`profile_ask` 产生的 profile 记忆**必须**纳入 `records_sweep` 的定期清理,
  且要能按来源(座舱 vs 本地)区分 —— 这条是 ③ 从"锦上添花"升级成必做项。
  状态:待做 · 归属:architect · 堵点:无 · 下一步:`records_sweep` 加座舱来源识别 ·
  引用:[`semantic-handbook.md`](design/semantic-handbook.md) §6.1 ·
  [ADR 0075](adr/0075-cockpit-bot-synchronous-profile-ask-capability-gate.md) §6.2。

---

## records 工作面收尾(ADR 0061)

- **CI 引用完整性检查常驻化**:G4 两次抓到"CI 引用了 install 没拷的文件"(0057 两件 + ops-doc.schema),
  该把"workflow 引用的每个脚本/schema 必须存在"做成 selftest/CI 常驻检查而非一次性回归。
  状态:待评估 · 归属:architect · 下一步:评估进 selftest_doc_lifecycle 还是 install 后自检 · 引用:狗粮 G4 完成记录(git 历史 docs/work/0061-records-work-plane/)。
- **docs/product/ 根出生**:spec 的 prd_ref 现为 warn 引导;首条 PRD(write-prd)立起后 validator 转硬门。
  状态:待做 · 归属:pm(创始人)· 引用:ADR 0061 后果/idp-standards-layer §3.1。
- **真孤儿检测(卡已关 work 文档还活)**:需联看板状态,gen-work-index/sweep 均只做本地可判定部分。
  状态:待设计 · 归属:architect · 引用:ADR 0061 ⑨/records_sweep.py docstring。
- **substrate 推导的"真相侧"问题**:registry 的 local_workdir 是容器句柄(/workspace/*、/one-creator),
  host 与容器视角都推导不出真相(live 实测:容器把 t2 的 one-creator 看成 t0)。现状:server 只信声明、
  host drift 检查对不可达路径跳过、本轮四项目人工取证写死。终态:推导跑在路径真实的一侧(容器内 ensure
  钩子或双句柄声明 host_workdir/container_workdir)。状态:待设计 · 归属:architect · 引用:reachability.py docstring。
- **存量项目补装 records 承载**:本机 creator-mesh/oc-e2e-demo/agentic-infra 未接入;容器侧项目逐个 install-context(幂等)。
  状态:待创始人拍板批量补装 · 引用:狗粮 G4 完成记录。

## idea-factory 数据通路

### idea-top3-to-cto 每日 cron(注册与否)
- **状态**:⏸ 等创始人拍板(A 先不注册 / B 照常注册 / C 先修北京)
- **归属**:创始人决策
- **堵点/why**:北京 idea-factory 的 top-3 是陈数据(2026-06-15,未再生成)。W4 已按 payload date
  生成稳定 run-id，同一份陈数据重试只复用同一 WorkItem，不会重复建卡；但注册 cron 仍只会反复读到无新价值的数据。
- **下一步**:定 A/B/C;若 A/C,待北京生成恢复后 `hermes cron create ... --script idea-top3-cron.sh`。
- **引用**:`workflows/scripts/idea_top3_to_workitem.py` · `workflows/scripts/idea-top3-cron.sh`

### 北京侧 top-3 生成 cron 恢复
- **状态**:🔴 未做(数据不新的根因)
- **归属**:创始人 / 北京暴露机(CC 够不到)
- **堵点/why**:北京 idea-factory 的当天榜生成 cron 近期没在跑;下游一切(消毒代理/workflow)拉到的都是陈数据。
- **下一步**:登北京暴露机确认/拉起生成 cron。
- **引用**:`docs/design/dify-integration.md` §4a

---

## L3 / 安全分区

### L3 proxy 主机防火墙 egress-only(可选加固)
- **状态**:☐ 未做(非阻塞,纵深加固)
- **归属**:创始人(需 root/网络权限:动网络栈)
- **堵点/why**:主隔离已由 tailnet ACL 提供(`L3→大脑` default-deny);L3 ufw 当前 inactive。加主机层 egress-only(只准出向北京、deny 核心内部)是纵深加固,但错规则会锁死 SSH,需谨慎。真 IP/端口走 gitignored baseline.local。
- **下一步**:按 runbook §3c 在 L3 配 ufw egress 白名单 + 负向验证。
- **引用**:`docs/l3-dmz-proxy-deployment-runbook.md` §3c · `docs/core-zone-firewall-baseline.local.md`(gitignored)

### 私域 Dify 去留
- **状态**:⏸ 等创始人拍板
- **归属**:创始人决策
- **堵点/why**:它当初为"安全中转"引入,但该角色已归瘦 Python 消毒代理(小 TCB 更安全)。私域 Dify 只剩"叶子 LLM 工作流→MCP tool"这一甜区价值(可视化调 prompt / RAG / 分支)。有此类叶子流需求→留并正名为"核心区叶子工具工作室";无→下线(canary 已证接线,flows 在 git,重起成本低)。
- **下一步**:定"近期有没有一条要用可视化/RAG 的单工具流";据此留/下线。
- **引用**:memory「DMZ消毒proxy的安全边界」· `docs/design/dify-integration.md` §4

### notebook / studio 暴露形态按穿透分级复核(ADR 0082)
- **状态**:☐ 未做(判据已立,现存暴露未逐条对齐)
- **归属**:创始人 + architect
- **堵点/why**:ADR 0082 按「写入内容可控性」判档。notebook 的笔记正文**无中介**地被大脑/手直接读取(= 向 agent 注入指令),且 Space Lua = 代码执行 → 当前落**私域不可控面**;studio 是大脑完全控制台,同档。`docs/remote-access.md` 现行程序给的是「应用密码 + IP 白名单/mTLS」的**补偿控制**。需核实 `notebook.enjoyapier.cloud` 当前是否仍启用,再决定:退回 tailnet-only、还是补齐前置(关 Lua / 只读暴露 + `approvals.mode: manual`)后降到可控面。
- **下一步**:①在核心机核 `nginx -T` 实际启用的 site 清单 ②按判据逐面记档 ③不满足即下线站点(保留 conf 可回滚)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) · [`docs/design/system-topology.md`](design/system-topology.md) §7 · [`docs/remote-access.md`](remote-access.md)

### Hermes cron 的 job payload 锁成模板闭集(ADR 0082 前置)
- **状态**:☐ 未做
- **归属**:architect
- **堵点/why**:cron 条目本身结构化(形可控),但**定时直接触发、无人在环**—— 若 payload 允许自由 prompt,该字段实为不可控面。未锁前 cron 整面按不可控处置,不得穿透。
- **下一步**:盘 `hermes-home/cron/jobs.json` 现有 7 job 的 payload 形式;能否收成模板闭集。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §4

### 私域不可控面(chat / founder-ambient / 记忆写入)—— 本轮只标记不做
- **状态**:📌 已记·创始人裁定本轮不做
- **归属**:创始人
- **堵点/why**:这些面的写入是**自由文本、即时、无中介**地成为 agent 的指令与身份。一次成功的 prompt injection 会污染此后**所有**任务的行为,且事后极难发现与回滚。**不接受「先开着以后再收窄」**。
- **下一步**:不做。将来要做的前置 = 把写入从「自由文本直连上下文」改造成「经中介的可审写入」(提案 → 人确认 → 落盘的两段式,或对外来内容做出处标注与信任分层)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §8

---

## team 注册表清理

### 两条 session skill 入册/物化收尾
- **状态**:☐ 代码已入库待落地收尾(`claude-code-sanitize` 已注册并绑 security; `deploy-beijing-exposed` 仅提交 skill 本体,未进 active resource registry)
- **归属**:team-builder / security / devops / 创始人
- **堵点/why**:`deploy-beijing-exposed` 是部署类手艺,触碰硬门⑦,需决定是否绑定 `devops`、是否限定 `project:idea-factory`、以及北京 EXPOSED 区运行栈变更的人工 YES;当前不应以孤儿 resource 形式留在 `resources.yaml`。`team/.gen/profiles/security` 现为 root-owned,普通用户无法重生成,导致本机 `validate_roster --regen` 仍会读到旧 security resources.json。
- **下一步**:① 给 `deploy-beijing-exposed` 定 owner/scope 后再注册并绑定;② 修正/确认 `/learn` 写入器输出当前 `labels.kind` 资源形状;③ 处理 `team/.gen` 权限或用 root 重生成;④ 跑 `python3 team/materialize/model/validate_roster.py --regen`;⑤ 经硬门确认后再 `team/materialize/install/install-team.sh` 物化。
- **引用**:`team/core/skills/claude-code-sanitize.md` · `team/core/skills/deploy-beijing-exposed.md` · `team/core/resources.yaml` · `team/core/roster.yaml`


### canary 接线验证件下线(throwaway,验完删)
- **状态**:☐ 未做(接线已验完,可清)
- **归属**:CC(创始人确认后)
- **堵点/why**:`mcp-canary` 角色 + `dify-canary` 资源 + agentgateway `/mcp-canary` 路由 = 当初验"网关→L3 私域 Dify"接线的一次性件,已验通。留着是注册表噪音。**但**若"私域 Dify 去留"定为保留,dify-canary/mcp-canary 可能转正,故先等那条决策。
- **下一步**:待"私域 Dify 去留"定案 → 删 canary 三件(roster 角色 / resources 资源 / config.yaml 路由)+ 重生成 .gen。
- **引用**:`team/core/roster.yaml`(mcp-canary)· `team/core/resources.yaml`(dify-canary)· `external/gateway/agentgateway/config.yaml`(/mcp-canary)

---

## 从 research 归档收割的待办(ADR 0057 P3.4)

### notebook 自动化 Phase A 的 durable creds 续期(硬前置)
- **状态**:☐ 未做(挂 notebook-fold cron 前的硬前置)
- **归属**:CC / 创始人
- **堵点/why**:per-profile 手的 OAuth token ~8–24h 过期,headless `claude -p` 不自动续 → 定时 out-of-band 跑会 401 静默失败(2026-06-08 实测)。挂 cron 前必须先有续期机制:每次 cron 前 re-copy 宿主新鲜 creds 进 `hermes-home/profiles/notebook-manager/claude-code/.credentials.json`。
- **下一步**:① 解决 durable creds 续期 → ② 写 cron brief 喊 notebook-manager `wiki-fold`(低频)→ ③ 接 wiki-ingest/save。
- **引用**:`docs/research/notebook-learning-loop.md`(已收割,原文归档)· 记忆 `hand-claude-code-auth-via-cred-copy`

### (条件性)迁 Mac 本地部署的一次性待办
- **状态**:⏸ 冻结(当前决策=暂不迁,见 `docs/research/deployment-mac-local-migration-assessment.md`)
- **堵点/why**:仅当"24×7 在线"约束改变、决定迁 Mac 时才激活;当前不适用。
- **下一步**:若将来决定迁移,按该评估档 §八 清单执行。

> 注(P3.4 triage):`docs/research/super-team-blueprint.md` 里的 seat-validator/gen-profiles.py 待办**已过时**(seat-validator 方案已废弃,见记忆 `routing-surface-is-description-owns-retired`;gen-profiles.py 现存于 `team/materialize/compile/hermes/`),不收割。

---

## 基础设施(建议3 遗留)

### kanban.db 无备份(看板/卡/事件唯一真相只活在本机盘)
- **状态**:☐ 已知不做(创始人定夺 2026-07-03:忽略不计,留台账)
- **堵点/why**:`hermes-home/.gitignore` default-deny 未白名单 kanban.db;盘坏=看板状态蒸发(记忆/skill 有 git 备份不受影响)。修 = 备份 cron 加一行 sqlite `.backup` 或白名单放行。
- **下一步**:哪天在乎了再做;或随 infra doctor(system.yaml 清单)一并声明其"无备份"状态。
- **引用**:`hermes-home/.gitignore` · `hermes-home/scripts/backup.sh`

### 飞书 lark-refresh token 过期(refresh token expired)
- **状态**:☐ 未做(2026-07-03 迁移实测时发现;非阻塞——未在 live crontab,不自动失败)
- **归属**:创始人(需重新授权)
- **堵点/why**:`external/mcp/lark/lark-refresh.sh` 跑出 `code=20037 The refresh token has expired`。飞书 refresh token 有有效期,过期后需重新走一次授权拿新 token。当前无自动刷新在跑(该脚本不在宿主 crontab),飞书通知/lark-mcp 若依赖此 token 的能力可能受影响。
- **下一步**:重新授权飞书应用拿新 refresh token → 更新根 `.env` 的 LARK 凭证 → 手动跑一次 `bash external/mcp/lark/lark-refresh.sh` 确认 → (可选)挂宿主 crontab 定时刷新。
- **引用**:`external/mcp/lark/lark-refresh.sh` · 根 `.env`(LARK_*)· docs/hand-lark.md
