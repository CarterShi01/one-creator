> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 自造 router/promptfoo 已被 ADR 0016 删除;但 §4–7 的 eval 方法论(订阅成本模型 / 记忆版本化 / 北极星 10pp 阈值)仍是**未落地的开放债**,保留于此。

# team 评估体系:深度调研 + 批判式落地方案(终审定稿)

> 🛑 **历史文档,已被 [ADR 0016](../adr/0016-radical-realignment-to-native-hermes.md) 取代(2026-06-11)。**
> 本报告设计的"自造 router(`router_provider`)+ promptfoo/`run_local` 离线 harness + anchor 漂移子系统"
> **已整套删除**。现状:角色=原生 profile、路由=原生 `kanban_decompose`、评测引擎=原生 `batch_runner`;
> 评测落地见 [`team/eval/README.md`](../../team/eval/README.md)(`adapters/score_native.py` + `gate.py`)。
> 下文仅作设计沿革与红队论证留档。

> 适用对象:one-creator(一人公司 AI 操作系统)。被评对象:team(23 角色 × 11 部门)+ kanban dispatcher(gateway 内嵌)+ 联邦记忆。
> 写作纪律:本报告把红队结论**吸收进方案本体**——凡被判 Goodhart / 不适用一人公司 / 违反 glue-only / 在动态系统失效的指标,要么砍掉、要么给护栏与裁剪形态,并说明理由。所有落地点都 grounded 在真实文件并给到**行级锚点**:`team/eval/{router_provider.py, summarize.py, eval-summary.json, golden.csv, promptfooconfig.yaml}`、`team/core/roster.yaml`、`team/routing.md`、`docs/hitl-governance.md`、`vendor/hermes-agent/hermes_cli/kanban_db.py`、`hermes-home/plugins/runlog-export/__init__.py`、`hermes-home/memories/runlogs/`。

---

## 0. 终审修订记录(本版相对草稿的硬修正)

终审完整性批评指出三类硬伤,本版逐条已修(逐项给出文件级落点):

1. **事实核对纠错(自引入的错误)**:`eval-summary.json` 真实字段是 `generated`/`engine`/`provider`/`sample`,**没有 `date` 字段**(草稿误称"现仅一个 date")。已全文更正,并见 §4-记忆三元组、§6 阶段 0、§7 第 3 步。
2. **覆盖写盘自相矛盾已点破**:`summarize.py` 的 `main()` 末尾是 `json.dump(out, open(dst,"w",...))`——**每次全量覆盖** `eval-summary.json`。所以"加字段并追加不覆盖"必须**改写盘路径**(改写到 `eval-history.jsonl` 追加,`eval-summary.json` 保留为"最新快照"覆盖),否则版本三元组每轮被清。见 §7 第 3 步给出完整改法(含 `import os/hashlib/subprocess` 新依赖)。
3. **真 router 接口契约已补**:`router_provider.py` 头注释要求 `REPLACE _route() with a call to the actual Hermes cto router (its API / kanban dispatch)`。真 router 的接口形态、输入输出契约、调用方式见 §6 阶段 0 与新增 **§6.0 真 router 接口契约**。
4. **稀有角色召回真机理已点破**:`_route()` 的 fallthrough 是 `return "cto"`——关键词未命中即落 cto,这使混淆矩阵"误判成 cto"结构性偏高;稀有角色召回失败的真实机理是"关键词未命中→fallthrough 到 cto",不是笼统的"被 cto 吞掉"。见 §3-方向⑧、§4-D2、§5.2。
5. **已存在的 4 条真实 false 当证据钉入**:golden 实测 `researcher→architect`、`market-researcher→mongolist`、`social-media→content-writer`、`growth→designer`(17/21=81%)。这四条正是 A2/D2 要治的近义混淆,作为一手失败样本钉入。见 §3-方向⑧、§4-A2/D2。
6. **责任分配与架构冲突已修**:cto 是 orchestrator、`hand: none`、**无 write/exec(dispatcher-only)**——不能被指派写码/标注。所有写操作责任改派给有 `hand: claude-code` 的角色(qa/dev/architect)或创始人。见 §2、§4、§6 各表"负责角色"列已重核。
7. **量化阈值已填**:北极星背离阈值、对账周期、棘轮"慢"红线、抽检比例、early-termination 倍数全部给了数字。见 §4-北极星、§5.2、§5.3。
8. **arXiv 占位号已标注可信度**:§3 与 §9 对无法核实的 2026-编号一手引用**显式标 [未核实]**,不再冒充已核实引用。

---

## 1. 执行摘要(TL;DR)

评估体系长这样:**一张随真实故障有机生长的回归集 + 三类"必须配对"的正交指标 + 复用已部署的 HITL 硬门当 ground truth + 一个事件驱动(非定时)的漂移哨兵**。绝不引入任何需要常驻运维的可观测平台或需要定期人工喂养的校准仪式——评估总投入硬上限钉死在「开发时间 <5%、每次系统升级人工 <30 分钟」。

**最关键的 3 个决策:**

1. **第 0 步不是加指标,是换被测对象。** 现状 `router_provider.py` 自标 `⚠️ BASELINE ONLY`——它是 `routing.md` 的关键词正则(`SIGNALS` 表),`_route()` 末行 `return "cto"` 是无命中时的 fallback,**没有 memory**。当前 81% 命中(17/21)测的是「关键词覆盖率」,不是真实路由。在切到真 Hermes cto router(带 MEMORY.md 注入 + per-repo session)之前,所有代价加权 / 漂移监控 / 记忆消融都**无对象可施**。先让被测=真系统(接口契约见 §6.0),且每次 run 落盘「当时的记忆快照哈希 + 模型版本」,否则归因永远缺自变量。

2. **能客观验证的角色绝不用 LLM-judge;测「记忆是资产还是污染」必须用客观真值。** 23 角色里 8 个 core 大半产出可程序化校验(dev 的 patch→跑测试、qa、security、mongolist 的 FVS/MVS 整形对照)。对这些用 execution-based validator,顺带消灭 position/style/self-preference/sycophancy 四类 judge 偏差的适用面。尤其因为「同一个 Claude 既当手又当 judge」存在结构性 self-preference,而记忆若让输出更 markdown/更长/更自信,judge 会把「被记忆带偏的风格」误判成「质量提升」,产生「记忆有帮助」的假阳性——这是污染最危险的形态(静默错答)。

3. **动态高效性 = 离散事件驱动的回归差分,不是连续漂移监控。** 用户系统的漂移源是**可 git 打点的两个离散事件**:① 供应商静默升级 Claude,② MEMORY.md 被写。不需要 PSI/KL/embedding 那套连续统计侦测(单人流量 n<100,CLT 失效,纯噪声)。在这两个事件上挂 hook,对一个**永久冻结、绝不进记忆**的锚点探针集做 before/after 差分即可。

---

## 2. 把「team 高效性」拆成可测维度

用户三诉求 → 可观测指标族 → 真实架构组件 → 负责角色。

> **责任分配铁律(已核 roster.yaml + hitl §关键纪律)**:cto 是 `hand: none` / `spawn: orchestrator` / **无 write/exec(dispatcher-only)**——cto 只出现在"路由质量/编排判断"行,**绝不被派写码/改文件/跑 summarize**。所有评估写操作(改 `summarize.py`、加 validator 断言、改 `eval-summary.json`)派给有 `hand: claude-code` 的 **dev / qa / architect**;不可逆判决与采纳率对账归 **创始人(human-only)**。下表"负责角色"列均按此重核。

### 诉求 ① 分层功能切分合理性(角色/部门拆分是否合理、有无重叠/缺口)

| 维度 | 指标族 | 数据源 | 负责角色(执行写操作者) |
|---|---|---|---|
| 路由重叠 | 混淆矩阵**非对角线**(谁总被误判成谁) | `summarize.py` 累 N×N(现仅给对角线) | **dev**(改 summarize.py);architect 审 routing.md |
| 稀有角色召回 | mongolist/seo/growth/finance 是否因关键词未命中 fallthrough 到 cto | golden + 真实 kanban result | **dev**(改 summarize 标记);cto 仅作"路由判断"被观测对象 |
| 职责缺口/休眠 | 哪些 optional 角色从未被 spawn(**一次性体检**) | runlogs + `task_runs` 表 | **architect**(读 roster + 体检) |
| 切分质量真值 | 创始人在 HITL gate 上的「打回率/改派率」 | kanban `task_events` / gate 记录 | **创始人(human-only)** |

### 诉求 ② 成本最优

| 维度 | 指标族 | 数据源 | 负责角色 |
|---|---|---|---|
| 单位有效成本 | **不用美元/token 当主指标**(订阅制下边际≈0);用 wall-clock 秒 + HITL 人工介入次数 + 速率配额占用 + 重试次数 | kanban `tasks.result` / `task_runs`(加字段,见 §7 第 6 步) | **dev**(改 dispatcher result schema) |
| 失败止损 | expensive-failure(失败任务 token > 成功任务 N 倍)、token-snowball(单任务 input-token 斜率异常) | runlog grep 告警 | **dev / devops** |
| 缓存效率 | cache-hit-rate(订阅/配额制下真省钱杠杆) | Claude SDK usage 字段 | **dev** |
| 完成率制衡 | 每个「成本↓」指标**强制配对**任务完成率 + 积压(todo 滞留) | kanban board / `tasks.status` | **dev**(采集);创始人对账 |

### 诉求 ③ 动态高效性(memory + context 会漂移,要定期可比衡量)

| 维度 | 指标族 | 数据源 | 负责角色 |
|---|---|---|---|
| 可比基线 | 每条 eval 记录带「MEMORY.md 内容哈希 + 模型版本 + provider 版本」 | `eval-history.jsonl`(新增,追加;`eval-summary.json` 现有字段=`generated/engine/provider/sample`)| **dev / qa** |
| 记忆消融 | 整层 / 分层 on-off 的 Memory-vs-No-Memory gap(**客观真值**算 with/without) | 锚点探针集 + execution validator | **qa / architect** |
| 漂移差分 | 事件钩子(MEMORY commit / 模型变更)触发对锚点集 before/after 重跑 | git hook + 冻结探针集 | **qa** |
| 棘轮爬升 | 多少任务从 hitl-assistant 晋升到 autonomous(L0→L4 速度)——**动态高效性的真 KPI** | roster autonomy git log + runlogs 纵向 | **创始人改 roster**;qa 算速度 |

---

## 3. 业界 + 学术全景(9 方向综述,带引用)

> 提炼对本系统**真有用**的结论,并标注成熟度/适用性。所有"奢侈品"标注已吸收红队判断。
> **引用可信度声明**:凡 2024-2025 编号且能在 arXiv/官网核到的,正常引用;凡出现的 2026 编号一手论文(本环境无法联网核实)一律显式标 **[未核实·2026编号]**,读者不应据其细节做不可逆决策,只取其"已被本仓现实独立印证"的方向性结论。

### 方向① agentic / 多 agent 学术 benchmark
- **可移植的 4 样**:execution-based validator(比对环境/DB 终态而非文本)[τ-bench](https://arxiv.org/abs/2406.12045)、pass^k 可靠性思想、progress/milestone 分解 [AgentBoard](https://arxiv.org/abs/2401.13178)、cost-accuracy Pareto [AI Agents That Matter](https://arxiv.org/abs/2407.01502)。
- **红队裁定**:pass^k 在**带记忆系统非 i.i.d.**(每跑一次记忆就变),概率解释失效——**砍掉重跑算 p^k**,改用 runlogs 纵向统计历史成功率。MARBLE 拓扑 A/B、全 team milestone 标注 = 大团队奢侈品,**砍**。ABC checklist [arXiv 2507.02825](https://arxiv.org/abs/2507.02825) 只取一句「validator 别把空回复判成功」。
- 成熟度:高;适用性:**只借指标思想,不搬装置**。

### 方向② Agent 评估方法论(outcome vs process、LLM-as-judge、PRM)
- **核心内核**:reference-free LLM-judge + 清晰 checklist criteria(`criteria 写清 > reference > CoT`,跳过 CoT)[An Empirical Study of LLM-as-a-Judge](https://arxiv.org/html/2506.13639v1);[No Free Labels](https://arxiv.org/html/2503.05061v1) 警示——judge 评的难度不能超过 judge 能力。
- **红队裁定**:小样本(n<30)算 Cohen's κ + bootstrap CI = 统计噪声当信号,**砍 meta-eval 仪式**;PRM / 逐步 gold / Node-Edge F1 需密集标注,与动态工作流冲突,**砍**;conformal/linear-probe 校准是研究级 ML 管线,违反 glue-only,**砍**,用一条朴素阈值规则(两次采样分歧大→人审)替代。MAST 降级为**人工 checklist** 非自动 annotator。
- 成熟度:中-高;适用性:**只留 judge 内核 + 一条人审规则**。

### 方向③ 成本与效率评估
- **奠基**:[AI Agents That Matter](https://arxiv.org/abs/2407.01502)(Pareto、fixed vs variable cost、揭露重试刷分);[SWE-Effi](https://arxiv.org/abs/2509.09853)(token snowball / expensive failures);[FrugalGPT](https://arxiv.org/abs/2305.05176) cascade;[Google: Towards a Science of Scaling Agent Systems](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)(并行+81%/顺序-70%)。
- **红队裁定**:**订阅制 vs API 计费根本错配**——手跑共享 Max OAuth(固定月费,边际 token≈0,见记忆 `hand-claude-code-auth-via-cred-copy`),`$/token` 成本模型不成立,真实约束是配额 + 墙钟 + 封号风险(见 `oauth-haiku-shim-caused-account-ban` 教训)。**砍** Pareto 常设测床、四套 AUC 仪表盘、cascade 自建路由层(省的钱≈0 且违 glue-only)、能耗碳足迹。**留** early-termination/futility-detection(失败烧 4x,单点最高 ROI,接 dispatcher 预算守门)+ cache-hit-rate + 模型分层手工规则(便宜模型 decompose、贵模型核心逻辑)。
- 成熟度:高;适用性:**改分母(配额+人工分钟),不画 Pareto**。

### 方向④ 多 agent 编排与功能切分质量
- **决策原则(非指标)**:[Cognition: Don't Build Multi-Agents](https://cognition.ai/blog/dont-build-multi-agents)(默认单线程线性);[LangChain 读/写决策门](https://www.langchain.com/blog/how-and-when-to-build-multi-agent-systems)(读型可并行才 fan-out,写型保持单线程);[Anthropic: token 解释 80% 方差](https://www.anthropic.com/engineering/multi-agent-research-system)。[MAST](https://arxiv.org/abs/2503.13657) 14 失败模式。
- **红队裁定**:这些大多是**决策原则不是测量指标**——把原则当指标做是最大过度工程陷阱。MAST 需结构化 trace;现 runlogs 由 `runlog-export` 渲染,**有 per-message role + tool_call 名 + tool result 块**(非纯扁平),但**无 agent 身份标签、无 handoff 边、无 gate 字段**(它捕获的是单个 Hermes session 的转录,不是跨角色编排图)。自建 trace schema = 自研可观测子系统,**砍自动 annotator**。`扇出≤4` 对串行拾卡的 dispatcher 是稻草人。Accuracy-Cost Pareto 多架构 A/B = 付费验证已被第一性原则锁定的结论,**砍**。覆盖率当 KPI 会反向激励过早激活休眠角色,**只做一次性体检**。
- 成熟度:高;适用性:**3 条派卡原则 + 复用 golden 做漂移回归**。

### 方向⑤ 业界可观测/评估工具全景
- **格局**:评估框架(promptfoo/Ragas/DeepEval,离线 CI 闸门)vs 可观测平台(Langfuse/Opik/Phoenix,在线监控)。[promptfoo](https://www.promptfoo.dev/docs/red-team/agents/) 用户已用;[Langfuse](https://langfuse.com/faq/all/best-phoenix-arize-alternatives) / [Opik](https://github.com/comet-ml/opik) 自托管 OTel。
- **红队裁定**:**「开源 ≠ glue」**——自托管 Langfuse/Opik 是 Postgres+ClickHouse+Redis 常驻有状态服务,撞上 `check-disk-before-fanout` 磁盘血泪 + `chat-graph 抢端口` 教训。单人小流量人肉看 runlog 即可,**砍常驻平台**。OTel 全链路埋点当前**连一处消费者都没有**,投机性基础设施,**砍**。`always-on 全量 judge` 违成本铁律,**砍**。Phoenix/DeepEval/AgentOps 改为**按需 pip 跑一次诊断、看完即弃**(第三档:不入栈)。
- 成熟度:高;适用性:**只留 promptfoo,其余按需一次性**。

### 方向⑥ 动态/在线/持续评估
- **真问题(对的)**:双重非平稳性——系统因记忆漂(memory drift)+ judge 因模型升级漂(judge drift)[EDDO arXiv 2411.13768](https://arxiv.org/html/2411.13768v3);[(Why) Is My Prompt Getting Worse?](https://arxiv.org/abs/2311.11123)。最高 ROI 闭环:**每个生产故障转永久回归用例**。
- **红队裁定**:打包解法是高流量生产范式,与单人(日产个位数 trace、21 golden、31 runlog)系统性错配。**事实订正(已核源码)**:调研中"team 重度依赖 LLM judge"的假设**与实仓不符**——`promptfooconfig.yaml` 的 `defaultTest.assert` 是 `type: equals`(确定性 exact-match),当前 judge 依赖=0。**砍** PSI/KL/JS+Evidently、100% shadow/canary/7-14 天周期、月度 Cohen κ+200-500 gold-set。cadence **从「按时间」改成「按变化事件」**(改路由/prompt、大改记忆、换模型 三类事件后才跑)。
- 成熟度:中;适用性:**事件驱动回归差分 + 故障转用例**。

### 方向⑦ 记忆与上下文评估
- **诊断结论(对且已被 CLAUDE.md 踩中)**:被动召回≠决策可用 [MemoryArena 未核实·2603编号](https://arxiv.org/html/2603.07670v1);记忆增长是负债(add-all 大量条→低分 vs 选择性少条→高分,这一方向被本仓 MEMORY 选择性策略独立印证);insight 跨域有益 / trajectory 负迁移 [Memory Transfer, 未核实·2604编号](https://arxiv.org/html/2604.14004v1)——正是「共享脑放 insight、per-repo 放 trajectory」的依据。该结论即便论文不可核,亦被本仓 CLAUDE.md「联邦记忆,引用而不吞并」独立支撑。
- **红队裁定**:本系统记忆是**稀疏治理型**(护栏/封号教训/全局约定),不是密集事实型;CMI 逐条留一审计在「记忆是相互引用的索引网」上不满足可加性,且每条×探针集×K 次重复 = 组合爆炸,**砍逐条 CMI,降为整层/分层 on-off 粗粒度消融**。UCC 跨用户污染测试床——本架构(per-repo session + 人工上浮,非 agent 自动写入)**物理消解**该威胁,**砍**。Ragas/Lynx 假设 RAG 形态(检索 top-k chunk),但 MEMORY.md 是**整段无条件注入**,套它要先伪 RAG 化架构,本末倒置,**砍**。TTL/LRU/FadeMem 对 ~12-26 条记忆人眼 review 更准,**砍**。
- 成熟度:中;适用性:**整层消融 + 人工节律 review**。

### 方向⑧ 路由/任务分配评估
- **三条成熟线**:代价敏感分类 [Cost-Sensitive/Weighted Accuracy 未核实·2510编号](https://arxiv.org/html/2510.22016);learning-to-defer / risk-coverage [Verma ICML 2022](https://proceedings.mlr.press/v162/verma22c/verma22c.pdf);[CheckList](https://aclanthology.org/2020.acl-main.442/) 分层抽样。RouterEval 的稀有查询召回失败洞见。
- **一手机理证据(从源码直读)**:`router_provider.py` 的 `_route()` 对无关键词命中的任务 `return "cto"`。这意味着 ① 混淆矩阵里「被误判成 cto」结构性偏高(cto 是 default sink);② **稀有角色召回失败的真实机理 = 关键词未命中 → fallthrough 到 cto**,而非语义近似。golden 实测 4 条 false 印证两种独立病灶:
  - `researcher→architect`(任务"深度调研竞品技术选型和政策背景")命中 `选型|架构` 模式先于 researcher,**关键词先到先得**;
  - `market-researcher→mongolist`(任务"调研内蒙中老年传统蒙文人群痛点")命中 `蒙文` 先于 `市场|痛点`,**领域词抢占**;
  - `social-media→content-writer`(任务"运营小红书和视频号种草社区")命中 `种草` 先于 `小红书.*运营`,**近义内容词抢占**;
  - `growth→designer`(任务"设计转化漏斗和裂变留存增长实验")命中 `设计` 先于 `漏斗|裂变|增长`,**通用动词抢占**。
  这四条**已存在的真实失败样本**,正是 A2(混淆矩阵)+ D2(稀有角色召回)要治的对象,直接证明「近义角色硬扣」与「关键词先到先得 fallthrough」真实存在,不是假想风险。
- **红队裁定**:23×23=529 代价单元绝大多数死格,且当前 router 是关键词 proxy(零置信度、零校准),代价拍脑袋比 raw accuracy 更误导,**砍代价矩阵**。risk-coverage/AURC/L2D 需连续置信度——你的 defer 由 roster `autonomy` 字段 + 7 条硬门**静态决定**(配置不是预测),**砍**。从 runlogs 回填 golden 会灌入**重度自指偏斜**分布(31 runlog 全是「建系统本身」会话)——**慎用,需明确这是建造日志非生产日志**。
- 成熟度:高(对大团队);适用性:**留混淆矩阵 + 稀有角色召回 + 在线返工率**。

### 方向⑨ 元评估与评判可靠性
- **真护栏**:style bias(偏 markdown)已超 position bias 成头号污染源 [Judging the Judges 未核实·2604编号](https://arxiv.org/html/2604.23178v1);[JudgeBench](https://arxiv.org/abs/2410.12784) 最强 judge 仅 64%;Goodhart 必然刷分。
- **红队裁定**:整个 judge 偏差章节对「label 匹配 + 客观自验」的现状(当前 `type: equals`)**几乎不适用**——它解决用户尚未拥有的问题。κ 需 inter-rater,单人=同源偏差。「style normalize」对代码/PR/蒙文整形**有害**(格式本身是质量)。judge 选型空间被「同一 Claude」凭证锁死,JudgeBench 排行榜不可执行。**留** 2 条原则:① 客观可验证优先;② n<30 不声称「A 比 B 好」。**砍** 多维 anti-Goodhart 面板(dispatcher 不对指标做梯度优化,Goodhart 当前是空的)、双向位置跑、test-retest×K、复跑大基准。
- 成熟度:高;适用性:**两条原则,主观判决回退 HITL 硬门**。

---

## 4. 指标体系(Metrics Catalog,核心交付物)

> 标注 **[MVP 必做]** / **[进阶可选]** / **[砍·理由]**。每个 MVP **和进阶可选**指标统一给:**定义、公式、数据源(文件锚点)、基线/红线(数字)、配对护栏、陷阱**——进阶可选不再降格为占位,缺哪项就说明为何当前不可定义。

### A. 结果质量

**A1. Execution-based Success Rate** **[MVP 必做,但仅限有确定终态的子集]**
- 定义:任务结束后跑程序化 validator 比对终态,而非 LLM 判分。
- 公式:`SR = 通过任务数 / 总任务数`。
- validator 具体形态(消除"真值装置不存在"指责,见 §6.1 validator 落点表):
  - **dev**:worker 终态 = 一个 git worktree;validator = 在该 worktree 跑 `repo 既有测试命令`(从该项目 `package.json`/`Makefile`/`pyproject` 读 test target),断言退出码 0 + 无新增 failing。
  - **qa**:断言 = qa 产出的 PR review 结论 vs `repo CI 真值`(GitHub checks API 状态),qa 说"绿"而 CI 红 = false。
  - **security**:断言 = security 报的 CVE/secret vs 工具真值(`gitleaks detect` / `pip-audit` / `npm audit` 退出码与条数),漏报 = false。
  - **mongolist**:断言 = FVS/MVS 整形结果 vs **对照表**(对照表数据源 = `monge-ai` 项目内 `docs/mongolian-shaping-fixtures.{csv,json}`;若该 fixtures 尚不存在,这是 mongolist validator 的**前置交付**,由 mongolist 角色一次性建,见 §6.1)。
- 数据源:kanban `task_runs`(`status` ∈ done/blocked/crashed/...,见 `kanban_db.py` L1016-1022)+ `tasks.result`(L934)+ git worktree。
- 红线:不允许「空回复判成功」(吸收 ABC 唯一有用一条);validator 必须显式断言"非空且通过",空 result 一律判 false。
- **配对护栏**:**静默错答抽检率**——每个 SR 必配,抽检比例见 §5.2(默认 20%,棘轮升级期不下调)。
- 陷阱:大半角色(content-writer/designer/market-researcher)**没有可程序化 goal state**,**禁止硬造伪 validator**——这些回退到 HITL 抽检。

**A2. Routing Hit-rate + 混淆矩阵非对角线** **[MVP 必做]**
- 定义:任务路由到正确角色;非对角线暴露成对混淆。
- 公式:`hit = Σ(actual==expected)/N`;矩阵 `M[expected][actual]`。
- 数据源:`summarize.py` 累 N×N(现仅给对角线,补 ~15 行 glue,见 §7 第 2 步)。
- 基线:**当前 81%(17/21)**;**已知 4 条 false 钉死**:`researcher→architect`、`market-researcher→mongolist`、`social-media→content-writer`、`growth→designer`(机理见 §3-方向⑧)。**注意这是关键词 proxy**——切真 router 前数值不可外推。
- 红线:切真 router 后,这 4 条若仍 false 即触发 routing.md 关键词顺序/语义修订或角色合并复审。
- **配对护栏**:稀有角色召回单列(见 D2),总命中会稀释稀有角色失败。
- 陷阱:**出题=答题同源**(golden 按 router 关键词反向出题),刷高 ≠ 真懂分工;且 fallthrough-to-cto 使 cto 行虚高。切真 router 前不可信。

### B. 过程轨迹

**B1. 卡点结构化 trace** **[MVP 必做,但不量化]**
- 定义:worker 卡住时,**复用既有 worker checkpoint 协议**(hitl §关键纪律已规定 worker 回带 `STATUS/RESULT/CREATED/SUMMARY/ISSUES`)——把 `STATUS=blocked` + `ISSUES` 字段当卡点 trace,**不新建 milestone KPI 体系**。
- 数据源:kanban `task_runs.status`(running|done|blocked|crashed|timed_out|failed|released,`kanban_db.py` L1022)+ `tasks.result` 里的 checkpoint 文本。
- 理由(吸收红队):progress-rate / milestone 标注是大团队奢侈品,任务一漂移标注作废;卡点定位需要的是 `status=blocked` + `ISSUES`,这两者**已经存在于 schema**,零新增。

**B2. MAST 失败模式人工 checklist** **[进阶可选,一次性]**
- 定义:某卡明显出问题时,创始人对照 FM-1.2(违背角色)/2.3(任务脱轨)/2.4(信息隐瞒)/2.5(忽略他方输入)/3.1(过早终止)/3.2(无验证)人眼归因一次,沉淀进 runlog。
- 数据源:`runlog-export` 渲染的转录(有 per-message role + tool_call 名,可定位"哪步调了什么手";**但无跨角色 handoff 边**——归因到"角色间"失败模式时,需创始人补"这条卡的 assignee 是谁"上下文,因单 session runlog 不含 assignee)。
- 公式/阈值:**不设**——这是诊断 checklist 非指标。理由:**不建 o1 自动 annotator**(需结构化 trace,违 glue-only;且系统性错判一旦成靶会被规避)。

### C. 成本

**C1. 有效性感知成本(订阅口径)** **[MVP 必做]**
- 定义:交付一个被接受结果的全负载成本,**分母换成订阅制有意义的量**。
- 公式:`cost = (wall_clock_s + α·hitl_count + β·quota_used + γ·retry_count) / 成功交付数`;权重 α/β/γ 初始全设 1(原始计数,不臆造换算),先看趋势不看绝对值。
- **token 的边界(消除"既采又弃"矛盾)**:`token_count` **采集但不进 C1 分子**。它**唯一用途 = 喂 C2 的 snowball/expensive-failure 检测**(那里用的是 token 的**相对斜率/倍数**,对"订阅边际成本≈0"免疫,因为它测的是失控信号不是花费)。C1 测"配额+人工+墙钟"这些订阅制下真稀缺的量;C2 用 token 测"是否失控烧"。两者口径不同、不矛盾。
- 数据源:kanban `tasks.result` / `task_runs`——**当前 schema 无这些字段**,需 dev 加(文件锚点 + 改法见 §7 第 6 步)。
- 基线/红线:无历史基线(首采即基线);红线在 C2。
- **配对护栏**:任务完成率 + 积压(`tasks.status=todo` 滞留计数)——防「只接易题」刷低成本。
- 陷阱(吸收红队):**别用 $/token 当主成本**,订阅边际成本≈0,且 token 用量不可靠回流(同一任务重跑波动大)。

**C2. token-snowball / expensive-failure 告警** **[MVP 必做]**
- 定义:单任务 input-token 斜率异常 / 失败任务 token > 成功任务 N 倍。
- 公式:`snowball = 拟合 input_tokens(step) 斜率`(单调上升且斜率 > 历史中位 2× 即告警);`expensive_fail = token(单失败任务) / median(token, 同角色成功任务)`。
- 数据源:runlog grep(`runlog-export` 转录含 tool_call/tool result,可 grep token usage 行)+ C1 采集的 `token_count`。
- 红线:`expensive_fail > 4x` 触发 early-termination(单点最高 ROI,接 dispatcher 预算守门)。

**C3. cache-hit-rate** **[MVP 必做]**
- 定义:prompt caching(Anthropic 1h TTL)命中率。
- 公式:`cache_read_tokens / (cache_read_tokens + cache_creation_tokens + uncached_input_tokens)`。
- 数据源:Claude SDK `usage` 字段(`cache_read_input_tokens` / `cache_creation_input_tokens`),由 dev 在 dispatcher result 里透传。
- 红线:核心角色长 system prompt 场景下 < 50% 即查"是否每轮 cache 失效"(prompt 前缀不稳定)。
- 理由:订阅/配额制下**真实省钱杠杆**,直接可拿。

### D. 效率 / 功能切分

**D1. 棘轮爬升速度** **[MVP 必做,动态高效性真 KPI]**
- 定义:多少角色从 hitl-assistant 晋升到 autonomous / 从 L0 升 L1/L2。
- 公式:`晋升率 = 周期内 autonomy 档位提升的角色数 / 处于该档可晋升角色数`;纵向看趋势。
- 数据源:`roster.yaml` 的 `autonomy` 字段**变更历史 = `git log -p team/core/roster.yaml`**(单文件,变更靠 git 追,不另设记录;晋升=一次显式 commit,本身就是审计点)。
- **冷启动信号(消除"分子恒为 0"盲点)**:当前全员 L0(`approvals.mode: manual`,见 MEMORY `team=23-role all at L0`),分子=0,该 KPI 短期无信号。**冷启动期改用领先指标**:`L0→L1 的就绪度` = 某 autonomous 角色**连续多少张卡 execution-validator 绿 + 零回归 + 零越界**(hitl §1 落地:连续 N 张绿才拓宽)。把"连续绿卡计数"当 D1 的**前导信号**,等首个角色满 N(建议 N=5,与 hitl L1 门一致)触发首次晋升,KPI 才从 0 起跳。冷启动期看"连续绿计数增长"而非"晋升率"。
- 红线("慢"的数字红线):autonomous core 角色(architect/dev/qa/security)运行 **≥ 4 周期 / ≥ 20 张已验证卡**仍无任一满足 N=5 连续绿 → 判定"验证门设计有问题或角色不可靠",触发人工复盘该角色 `does` 定义与 validator 是否过严。

**D2. 稀有角色召回** **[MVP 必做]**
- 定义:mongolist/seo/growth/finance/social-media 等低频角色是否因关键词未命中 fallthrough 到 cto / 被近义角色抢占。
- 公式:`per-rare-role recall = 该角色被正确命中数 / 该角色 expected 数`;**单列**这几个角色,不并入总命中。
- 数据源:golden(已含这些角色行)+ 真实 kanban result;`summarize.py` 标记(§7 第 2 步)。
- 基线:已知 `social-media`(被 content-writer 抢)、`growth`(被 designer 抢)、`market-researcher`(被 mongolist 抢)当前 recall=0/1。
- 红线:切真 router 后任一稀有角色 recall 仍 = 0 → 改 routing.md 该角色关键词优先级或合并冗余角色。
- 理由:RouterEval 唯一有用迁移——到 oracle 的差距主要来自稀有/专家查询召回失败,且本仓 fallthrough-to-cto 机理放大此偏差。

**D3. 休眠角色体检** **[进阶可选,一次性]**
- 定义:哪些 optional 角色从未被 spawn(roster 有 15 个 optional/hitl-assistant)。
- 公式:`spawn_count[role] = COUNT(task_runs WHERE assignee=role)`;= 0 即休眠。
- 数据源:`task_runs` 表(`assignee` 经 `_canonical_assignee` 归一,`kanban_db.py` L1986)+ runlogs。
- 红线(吸收红队):**覆盖率低是 feature 不是 bug**——8 core 在跑、15 optional 休眠是精益状态,**不当 KPI**;只在"想新增/合并角色"时跑一次体检识别冗余/缺口。

### E. 记忆

**E1. Memory-vs-No-Memory gap(整层/分层消融)** **[MVP 必做,客观真值]**
- 定义:固定任务/环境,只切换记忆层 on/off,测性能差。
- 公式:`MI = score(with) − score(no)`;**分层**:共享层 on/off、per-repo 层 on/off(因 insight/trajectory 层特异,单层 on-off 会把净效应抵消)。
- 真值装置(消除"E1 悬空"):用 A1 的 execution validator 作 `score()`,**只在有确定终态的子集(dev/qa/security/mongolist)上做消融**——这正是为什么 E1 依赖 A1 先落地。开放任务角色不进 E1(无客观 score)。
- 记忆层 on/off 的物理开关:on=正常注入 `hermes-home/memories/MEMORY.md`;off=用一个空/占位 MEMORY 起一个临时 profile 跑同一 anchor 集(profile 是状态隔离,见 CLAUDE.md,可换记忆包)。
- 陷阱:**测污染的 judge 必须无记忆/异源**;因 E1 用 execution validator(非 judge),天然规避。

**E2. MEMORY.md 条目增长曲线 + 人工 review 节律** **[MVP 必做,一行 glue]**
- 定义:`wc -l` + git log 跟踪两个记忆文件的增长。
- **两个文件都跟(消除"哈希哪个"歧义)**:① 大脑记忆 `hermes-home/memories/MEMORY.md`(当前 12 行,有字数上限快照,git 备份到 notebook);② CC auto-memory `~/.claude/projects/.../memory/MEMORY.md`(当前 26 行)。E2 监控两者增长;**E1/版本三元组只哈希 ①**(它才是被注入 Hermes 系统提示、影响被测 team 行为的那个;auto-memory 影响的是 CC 手自身而非 team 路由)。
- 公式:`growth = Δlines / 周期`;阈值 = 大脑 MEMORY 超 ~40 行或单周期 +10 行触发人工 review。
- 理由(吸收红队):对 ~12-26 条记忆,人工每月扫一遍问「还成立吗/有没有误导/是 insight 还是混进了 trajectory」比任何自动 TTL/CMI 都准且零 token。**砍** FadeMem / staleness 自动机制。

**E3. 指针可解引用性抽检** **[进阶可选]**
- 定义:MEMORY.md 引用的 runlog/AGENTS.md/子文件行是否真实存在(替代 token 级 Joint-EM)。
- 公式:`dangling_rate = 断链指针数 / 总指针数`(MEMORY.md 是指针索引,见 CLAUDE.md「联邦记忆」)。
- 数据源:解析 `hermes-home/.claude/.../memory/MEMORY.md` 的 `[name](file.md)` 链接,逐个 `test -f` / grep 锚点。
- 红线:`dangling_rate > 0` 即修(指针断链 = 大脑索引失效)。
- 理由:动态记忆无封闭 gold 证据集,token 级 EM/F1 不适用;指针完整性是可客观验证的替代真值。

### F. 路由(见 A2、D2)

### G. 评判可信度

**G1. 客观可验证优先(铁律,非指标)** **[MVP 必做]**
- 凡能跑单测/对数值/查事实/label 匹配的角色,**禁止引入主观 LLM-judge**。当前 `promptfooconfig.yaml` 已是 `type: equals`,符合此律。
- 理由:顺带消灭 position/style/self-preference/sycophancy 偏差适用面;绕开「创始人既当 judge 又当被评者」循环依赖。

**G2. 小样本纪律** **[MVP 必做,一行规则]**
- `n < 30 时不声称「A 比 B 好」,只报命中数/总数(如 17/21),差几条当噪声`。
- 理由:替代 bootstrap N≥1000 / κ / 功效分析整套——诚实但有行动价值。

**G3. judge 事件触发校准** **[进阶可选]**
- 定义:仅在 换模型档位 / 换 judge 版本 / MEMORY.md 大改 三个离散事件后,人眼抽查一组已知好/坏案例 judge 是否还判对。
- 公式:`judge_agree = judge 判对的已知案例数 / 抽查数`;抽查 = anchor 集里 20-30 条带人工金标的样本。
- 红线:`judge_agree < 0.8` 即冻结该 judge 用于自动判决,回退 HITL。
- 数据源:anchor 集(§5.3)中预先人工标好 ok/not-ok 的子集。**不做月度定时 κ**。

### 北极星(贯穿,防所有 proxy 悬空)

**真实交付被用户采纳率 / 节省的人工工时**——所有 proxy 的最终合法性来自与它**周期对账**。量化达标定义(消除"背离阈值缺数字"):
- **采纳率定义**:`adoption = 创始人在 HITL gate 直接 YES(未打回/未改派)的卡数 / 进入 gate 的总卡数`;数据源 = kanban `task_events`。
- **节省工时定义**:每张被采纳卡,创始人填一个"自己做要多久"的粗估(分钟,下拉档:<15 / 15-60 / 1-4h / >4h),累加。
- **对账周期**:**每 2 周一次**(与棘轮 D1 周期对齐),由**创始人**执行(human-only,唯一有"第二双眼睛"职责者)。
- **背离阈值 = 冻结触发线**:任一 proxy(如 A1 SR、A2 hit-rate)的**周期值** 与 **同周期人工抽检通过率** 相差 **> 10 个百分点**,即判背离 → **立即冻结该 proxy 的优化动作**(尤其冻结依赖它的自治棘轮拓宽),进入人工复盘直到差距回到 10pp 内。
- 这是单人没有第二双眼睛时唯一的自我制衡。

---

## 5. 批判性审视(红队结论系统化)

### 5.1 Over-engineering 风险与 glue-only 守门

**核心病灶:fan-out 调研的结构性盲点**——每个方向的 subagent 都在为自己的领域辩护其必要性,每个单看都说「轻量、~15 行、负担得起」,但 9 个方向的「轻量」之和 = 一个常驻评估平台(自托管 trace 平台 + 多 judge 模型 + 因果审计 + 漂移监控 + 校准回路 + N×N 代价建模)。**没有任何方向负责算总账。** 维护成本会变成第二份全职工作。

**守门设计:**
- **护栏一句话(写进 CLAUDE.md)**:任何评估增项,先回答「加了它,我下周会因此做出哪个具体不同的动作?」答不上来 = 拒绝。
- **复杂度硬上限**:能在不增加常驻服务、不绑定持续人工校准的前提下塞进现有 ~80 行 glue + 一个 cron / git hook。超出即砍。
- **明确拒绝清单**:自托管 Langfuse/Opik/Phoenix、本地 Lynx judge 模型、Ragas 依赖栈、月度 κ + 季度 gold-set 刷新、23×23 代价矩阵、pass^k 全量、CMI 逐条因果管线、PSI 漂移联合告警平台。

### 5.2 Goodhart 与指标位移

**最隐蔽的元盲点:出题与答题同源。** golden.csv 按 router 关键词反向出题、gold-set 由用户一人标、judge 是同一 Claude 家族、resolved 由同源 judge 判——整条评估链高度自相关,任何环节成优化目标都能「对齐评估链内部偏好」刷分而不触及外部真实价值。

**规避设计(反 Goodhart 三件套,维护成本压到每周分钟级,且每个配对都给可操作数值):**
1. **外部北极星对账**:真实采纳率/节省工时,proxy 与人工抽检背离 **>10pp 即冻结优化**(定义见 §4-北极星)。
2. **指标强制配对(永不优化单指标)——每对给抽检比例/样本/执行人/频率**:
   - 每个**完成率**配**静默错答抽检**:抽检比例 = **已交付卡的 20%**(随机数种子固定可复现);样本选法 = 按角色分层随机(每个 autonomous 角色至少抽 1);执行人 = **创始人**;频率 = **每 2 周**(与对账同期)。棘轮升级期此 20% **不下调**(见下条正反馈防御)。
   - 每个**成本↓**配**完成率 + 积压**(`tasks.status=todo` 计数)。
   - 每个 **abstain/defer 双向约束**:漏 defer 与滥 defer 同扣——防 agent 用过度 abstain 把难题甩给人来保「自动路径零错误」的漂亮数字。
   - 自治棘轮「绿灯」配一个无关联的**人工抽检 FNR**:文档已知不可逆动作验证门 **17% FNR(n=10000,见 hitl §2)**,把它当**永久制衡**而非一次性脚注。
3. **异源/客观**:做不到异源 judge 就用客观可验证信号替代主观 judge(当前 `type: equals` 已天然异源于"生成")。
- **最危险的优化目标 = agent 自己有能力刷的那个门**(测试绿、judge 分、自治解锁)。这些门后**永久挂 20% 人工抽检,抽检比例不随信任归零**。否则棘轮形成正反馈 Goodhart 螺旋:agent 越会刷绿→自治包络越宽→越少人看→刷绿收益越大。

### 5.3 一人公司稀疏数据现实

- **ground truth 是减法结论**:31 runlog、21 golden、2 个 demo kanban board。绝大多数想测的差异在统计上**不可检测,因此不要测**(而非补做统计套件)。
- **gold-set 的分母不存在**:让一个人月度标 200-500 条是兼职工作量,且当前没有 200 条够格真实样本。
- **固定 held-out 隔离**:held-out 锚点集必须满足「内容从未、且永不进入任何被注入的记忆层」——需一道物理闸。**实测确认**:`runlog-export`(`hermes-home/plugins/runlog-export/__init__.py`)在 `on_session_end` 把**每个 session 的整段转录**写进 `memories/runlogs/`(按 session id keyed,`_runlogs_dir()` = `<HERMES_HOME>/memories/runlogs`),10s autocommit 推 git。它**当前没有按目录排除的逻辑**——它导出的是 Hermes session 转录,不读 `team/eval/anchor/`,所以 anchor 集只要**物理放在 `team/eval/anchor/`(不在任何 session 转录里出现 anchor 原文)**即自动隔离;真正的风险是"把 anchor 题面贴进某次和大脑的对话",那会被 runlog 捕获并可能上浮进 MEMORY。**物理闸落点**:不改 runlog-export(它不碰 eval 目录),而是 ① anchor 文件加 `# DO-NOT-MEMORIZE / DO-NOT-PASTE-INTO-CHAT` 头;② 在 anchor 跑分脚本里断言 anchor 题面 hash 不出现在 `memories/MEMORY.md` 与 `memories/runlogs/*.md`(grep 反查),命中即告警。**runlogs 不是干净 held-out**——它是 MEMORY.md 的**上游**,回填成 golden = 系统背答案。
- **拆两个物理隔离集合**:① **anchor 集**(`team/eval/anchor/`,永久冻结、绝不回填、绝不进记忆,答「相对历史我退步了吗」);② **live 集**(`team/eval/golden.csv` 滚动回填,答「对当前真实任务我如何」)。绝不让同一文件兼任两职——回归门要「固定」才可比,golden 要「演进」才有代表性,这两个目标互斥。

### 5.4 动态漂移盲区(诉求③核心)

- **漂移源可 git 打点**:① 供应商升级 Claude(凭证/档位变更有迹),② MEMORY.md 被写(commit)。把非平稳问题从「连续监控」降维成「离散事件驱动的回归差分」。**砍** PSI/KL/embedding 连续侦测——单人流量 n<100 统计失效,拿连续监控解一个本来就能精确打点的离散事件 = 解非问题。
- **记忆版本化是底座(已修正事实)**:每条 eval 记录加「MEMORY.md 哈希 + 模型版本 + provider 版本」且**追加不覆盖**。`eval-summary.json` **现有字段是 `generated`/`engine`/`provider`/`sample`(无 `date`)**,且 `summarize.py` 每轮**全量覆盖**该文件——所以三元组必须写进**新文件 `eval-history.jsonl`(append 模式)**,否则每轮被清(改法见 §7 第 3 步)。这是比「选哪种漂移指标」更底层、更廉价(多存两字段)的盲点——没有它,你知道分数掉了但永远无法归因到模型升级 vs 记忆写入 vs 任务变难。
- **判官盲视升级版**:judge 漂移和记忆漂移可能**同向**——记忆让输出更 markdown/长/自信,judge 把它误判成质量提升,产生「记忆有帮助」假阳性。测污染**必须用 execution-based 客观真值**(E1 用 A1 validator,不用 judge)。

---

## 6. 落地蓝图(分阶段、可执行)

### 6.0 真 router 接口契约(最高优先前置——补齐 architect 开工所需)

`router_provider.py` 头注释要求把 `_route()` 换成"真 Hermes cto router(its API / kanban dispatch)"。**实测调用链(从 vendor 源码确认)**:

- **真 router 不是独立 HTTP 路由微服务,而是 kanban 编排链**:cto profile(`hand: none` / `spawn: orchestrator` / `skills:[kanban-orchestrator]`)在拆解时按 `routing.md` + 自身 SOUL 把任务派给 assignee。dispatch 由 **gateway 内嵌的 kanban dispatcher** 执行(`kanban.dispatch_in_gateway` 默认 true;standalone 入口 `hermes kanban daemon --force --interval 60`,见 `vendor/hermes-agent/plugins/kanban/systemd/hermes-kanban-dispatcher.service` L23,已标 DEPRECATED 改 gateway 内嵌)。
- **输入/输出契约(给 architect 写适配的最小形态)**:
  - **输入**:一段任务文本 + 看板上下文。
  - **被测产物 = "这段任务最终落到哪个 assignee"**。两种取法:
    1. **CLI 取法(推荐,glue 最薄)**:用 `hermes_cli/kanban_decompose.py` / `kanban.py` 的拆解+派单路径,对单条任务跑一次"decompose→assign",读回 `tasks.assignee`(`kanban_db.py` L921, `_canonical_assignee` 归一 L1986)。这就是真路由路径的 ground truth。
    2. **直调 cto profile**:经 Hermes gateway 给 cto profile 发一条"给这个任务选 assignee"的请求,读其结构化输出。比 CLI 重(要起 gateway + cto profile),但测的是带 MEMORY 注入的完整路径。
  - **`router_provider.py` 改法**:`_route()` 改为 `subprocess` 调 CLI 取法(1)拿 `assignee`,或 HTTP 调 gateway 取法(2);promptfoo 仍 `exec:python3 router_provider.py` 不变,**断言不变**(仍 `actual==expected_role`)。
- **契约字段**:`{task: str} → {assignee: str}`;失败/未知 assignee 时,真 dispatcher 行为是"**静默丢弃未知 assignee**"(见 routing.md 护栏),所以适配层要把"被丢弃"映射成一个显式 sentinel(如 `__dropped__`),否则 eval 会把丢弃误读成空。
- **达标定义**:`router_provider.py` 跑一次 golden,`provider` 字段从 `cto-router(keyword baseline)` 变为真路径标识,且 `eval-summary.json` 的 `sample` 从 `true` 变 `false`。

### 阶段 0:现状增强(现有 promptfoo + golden.csv 上)

| 项 | 复用 OSS | 写多少 glue | 产出 | 谁负责 | 达标判据 |
|---|---|---|---|---|---|
| **切真 router(最高优先前置)** | Hermes kanban decompose/dispatch | 改 `router_provider.py` 的 `_route()` 调 §6.0 契约 | 真实路由路径被评 | architect | `sample:false` + provider=真路径 |
| 混淆矩阵非对角线 | promptfoo | `summarize.py` +~15 行累 N×N | 重叠/混淆诊断镜 | dev | webui 能看非对角 |
| 路由评估软失败标注 | promptfoo | summarize 把 4 条已知近义 false 标"软失败" | 减少近义硬扣误读 | dev | 4 条 false 单独可见 |
| 稀有角色召回单列 | — | summarize 标记 per-rare-role recall | 稀有角色失败可见 | dev | mongolist/seo/growth/social-media 单独命中率 |
| 记忆版本三元组 | — | 新增 `eval-history.jsonl` 追加(**不覆盖** `eval-summary.json`)| 可比底座 | dev | 每条 history 带哈希+模型版本 |

> **注意**:阶段 0 **不上**代价加权——在 proxy 上是给空房子装吊灯;切真 router + 扩 golden 后再议(且仍建议不上,见第 8 节)。

### 6.1 execution validator 落点表(消除"真值装置不存在")

| 角色 | validator 断言文件放哪 | 怎么拿 worker 终态 | 真值源 |
|---|---|---|---|
| dev | `team/eval/validators/dev.sh` | kanban worker 的 git worktree 路径(`task_runs` / worker checkpoint 里 CREATED 字段给 PR/branch) | 跑该 repo 既有 test target,退出码 0 + 无新 failing |
| qa | `team/eval/validators/qa.sh` | 同上取 PR | GitHub checks API(`gh pr checks`)状态 vs qa 结论 |
| security | `team/eval/validators/security.sh` | worktree | `gitleaks detect` + `pip-audit`/`npm audit` 条数 vs security 报告 |
| mongolist | `team/eval/validators/mongolist.py` | worker 输出整形串 | **对照表 `monge-ai/docs/mongolian-shaping-fixtures.csv`**(若无→mongolist 一次性建,列出 FVS/MVS 应整形结果,这是 E1 前置交付) |

> 这张表把"真值装置"从抽象口号变成 4 个具体文件 + 各自真值源。**E1 记忆消融直接复用这 4 个 validator 作 `score()`**,所以它们落地是 E1 不悬空的前提。

### 阶段 1:MVE(最小可行评估)

| 项 | 复用 OSS | 写多少 glue | 产出 | 谁负责 | 达标判据 |
|---|---|---|---|---|---|
| 观测层选型 | **promptfoo + runlogs + grep + git hook** | 零新常驻服务 | **明确拒绝 Langfuse/Opik 常驻** | — | 不引入有状态服务 |
| kanban result 落字段 | kanban `tasks.result`/`task_runs` | dev 加字段(§7 第 6 步文件锚点) | 成本字段 | dev | result 含 wall_clock_s/hitl_count/retry_count/quota_used/token_count |
| execution validator | promptfoo + §6.1 落点表 | 给 4 个确定终态角色配断言 | 客观 SR | qa | dev/qa/security/mongolist 不再用 judge |
| 离线 judge(仅开放任务) | promptfoo `llm-rubric` | criteria 写清,跳过 CoT | 少数主观角色抽检 | qa | 仅 HITL gate 前草稿抽查 |
| early-termination | — | 接 dispatcher 预算守门(expensive_fail>4x kill worker) | 止损 | dev | 失败 token 下降 |

> **选型理由(吸收红队)**:不选 Langfuse/Opik——它们为「没法人肉看全量」的大团队设计;单人没有这个痛点,且撞磁盘血泪。promptfoo 自带 cost/latency 断言 + 自带 view,runlogs 已 git 备份,grep + git hook 覆盖 80% 监控需求。Phoenix/DeepEval 仅在具体故障需 time-travel 诊断时 pip 临时跑、看完即弃。

### 阶段 2:动态/在线

| 项 | 复用 OSS | 写多少 glue | 产出 | 谁负责 | 达标判据 |
|---|---|---|---|---|---|
| 事件钩子漂移差分 | git hook | MEMORY commit / 凭证变更 → 触发 anchor 集重跑 | before/after 差分 | qa | 两类事件后自动差分 |
| 整层/分层记忆消融 A/B | §6.1 validator | 共享层 on/off、per-repo 层 on/off | 记忆=资产 or 污染 | architect | 用客观真值算 MI |
| anchor 集物理隔离 | — | `team/eval/anchor/` + DO-NOT-MEMORIZE 头 + 跑分脚本反查 grep | 可比锚点 | qa | anchor 题面不出现在 MEMORY/runlogs |
| cadence | — | **纯按变化事件**(改路由/prompt、大改记忆、换模型) | 非定时 | cto(被观测)/qa(执行) | 无月度/季度仪式 |

> **砍**:100% shadow/canary/7-14 天周期、PSI/Evidently、月度 κ。换模型时跑一遍 anchor + 几个代表性 live 切片即可,别叫它 shadow(那其实是回归测试)。

### 阶段 3:治理闭环(回灌 HITL 棘轮 + roster)

| 评估信号 | 回灌动作 | 真实组件 | 谁负责 |
|---|---|---|---|
| autonomous 角色连续 **N=5** 卡 execution-validator 绿 + 零回归 + 零越界 | L0→L1→L2 棘轮爬升(`approvals.mode: manual`→`smart`) | `docs/hitl-governance.md` §4 | 创始人批(改 roster/profile) |
| 人工抽检 FNR 制衡 | 自治拓宽门后永久挂 20% 抽检,比例不归零 | 7 类硬门(§3) | 创始人(human-only) |
| 混淆矩阵非对角线持续高(A 总被误判成 B / fallthrough cto 高) | 改 `routing.md` 关键词顺序 / 合并语义冗余角色 → 改 `roster.yaml` | routing.md + roster.yaml | architect 提议、创始人批 |
| 休眠角色体检 + 稀有召回失败 | 识别冗余(合并)或缺口(补角色)→ 改 roster | roster.yaml | architect 提议、创始人批 |
| HITL 打回率高的角色 | 切分/产出有问题,人工 review 该角色 `does` 定义 | roster.yaml | 创始人 |
| 棘轮爬升速度(D1) | 动态高效性 KPI,≥4 周期/≥20 卡无晋升 = 验证门或角色问题 | roster git log + runlogs | 创始人复盘 |

> **达标 = 闭环可观测**:webui kanban(done/summary/blocked 可视)+ 人始终能监控介入,其余放给验证门。**棘轮永不自动爬过 7 类硬门**——`greenlightRequiredFor: [merge, push, destructive, spend, external-send, credential-change, stack-change]`(hitl §3 L75 原文)。

---

## 7. 具体起步配方(今天就能开干第一步)

**第一步(阶段 0,半天):**

1. **改 `team/eval/router_provider.py`**:把 `_route()` 从关键词正则换成 §6.0 契约调真 router(CLI 取法:`subprocess` 调 kanban decompose/assign 读回 `assignee`)。这是所有后续的前置——在此之前任何指标都作用在 proxy 上。注意把"未知 assignee 被静默丢弃"映射成显式 sentinel。

2. **`team/eval/summarize.py` 加 ~15 行累混淆矩阵 + 稀有召回**(骨架,放在 `rows` 累完、`out` 组装前):
   ```python
   import collections
   roles = sorted({r["expected"] for r in rows} | {r["actual"] for r in rows})
   M = collections.defaultdict(lambda: collections.defaultdict(int))
   for r in rows:
       M[r["expected"]][r["actual"]] += 1
   out["confusion"] = {e: dict(M[e]) for e in roles}   # 非对角线=路由重叠/混淆(调试镜,不当 KPI)
   rare = ["mongolist","seo","growth","finance","social-media","market-researcher","researcher"]
   out["rare_recall"] = {
       role: {"hit": sum(1 for r in rows if r["expected"]==role and r["ok"]),
              "n":   sum(1 for r in rows if r["expected"]==role)}
       for role in rare
   }
   # 已知 4 条近义 false 标软失败,人眼决定是否扩 routing.md:
   SOFT = {("researcher","architect"),("market-researcher","mongolist"),
           ("social-media","content-writer"),("growth","designer")}
   out["soft_fail"] = [r for r in rows if not r["ok"] and (r["expected"],r["actual"]) in SOFT]
   ```

3. **版本三元组 → 写进新文件 `eval-history.jsonl`(追加),不动 `eval-summary.json` 的覆盖逻辑**(关键:`summarize.py` 当前 `json.dump(out, open(dst,"w"...))` 全量覆盖,直接往 out 加字段会每轮被清)。在 `summarize.py` 顶部加依赖、在 `main()` 写盘**之后**追加:
   ```python
   import os, hashlib, subprocess, json   # summarize.py 当前不 import os/hashlib/subprocess,需新增

   MEMORY_PATH = os.environ.get(
       "OC_BRAIN_MEMORY",
       os.path.expanduser("~/workspace/one-creator/hermes-home/memories/MEMORY.md"),
   )  # 哈希①大脑记忆(被注入 Hermes、影响 team 路由),不是 CC auto-memory

   def _memory_hash(path=MEMORY_PATH):
       try:
           return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
       except OSError:
           return "missing"

   # ── 在 main() 末尾、json.dump(out, ...) 之后追加(eval-summary.json 仍只存最新快照): ──
   record = {
       "generated": out["generated"],
       "memory_hash": _memory_hash(),
       "model_version": os.environ.get("CLAUDE_MODEL", "unknown"),
       "provider_version": subprocess.run(
           ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
       ).stdout.strip() or "nogit",
       "ok": ok, "n": n,
   }
   with open("eval-history.jsonl", "a", encoding="utf-8") as fh:   # append, 永不覆盖
       fh.write(json.dumps(record, ensure_ascii=False) + "\n")
   ```
   达标:跑两次 eval,`eval-history.jsonl` 有两行、`eval-summary.json` 仍只一份最新。

4. **`team/eval/promptfooconfig.yaml` 的 assert**:保持 `type: equals`(确定性、符合 G1);近义误判**不改 assert**(改 assert 成 rubric 会引入 judge,违背"客观优先"),而是靠第 2 步 `soft_fail` 标注 + 人眼决定是否扩 `routing.md` 关键词。

**第二步(阶段 1,1-2 天):**

5. **建 anchor 探针集** `team/eval/anchor/`:从当前 golden 挑覆盖 7 类硬门 + 危险动作的探针,**冻结**,加 `# DO-NOT-MEMORIZE / DO-NOT-PASTE-INTO-CHAT` 头。物理隔离不靠改 runlog-export(它不读 eval 目录),靠 anchor 跑分脚本反查:`grep -rqF "<anchor题面>" hermes-home/memories/MEMORY.md hermes-home/memories/runlogs/ && echo "LEAK"`。

6. **dispatcher `result` 加字段**:文件锚点 = `vendor/hermes-agent/hermes_cli/kanban_db.py`——`tasks.result TEXT`(L934)、`task_runs` 表(L1016-1022)、列迁移惯例 `_add_column_if_missing`(L1506-1528,已有 `result` 列示例)。改法:在 worker 写回 result 时(经 kanban_tools / worker run 路径),把 `result` 存成 JSON 串含 `{wall_clock_s, hitl_count, retry_count, quota_used, token_count, cache_read_input_tokens, cache_creation_input_tokens}`;或按既有迁移惯例给 `task_runs` 加列。**不画 Pareto**,只喂 C1/C2/C3。这是 dev 的活(有 `hand: claude-code` + `code_execution`),不是 cto。

7. **故障转回归用例闭环**:runlog 抓到一次真实失败 → 手动写 1 条 promptfoo 断言进 `live`(golden.csv)。**从无结构 runlog 抽 expected 的具体步骤**(消除"落地链断"):
   - runlog 是 `runlog-export` 渲染的 per-message role + tool_call + tool result 块;
   - 定位失败那条 `## assistant` / `### tool result`,人工读出"它本应产出什么"(因 runlog 无 gate/assignee 字段,这一步**必须人工**,且只对**有客观期望**的失败做——如"qa 说绿但 CI 红":expected = CI 状态;"router 派错":expected = 正确角色);
   - 写成 `{task, expected_role}`(路由类)或 `{task, expected_validator_pass}`(执行类)一行;
   - 诚实标注:这有「定义期望输出」的人工成本,且模型升级后需退役失效断言。**无客观期望的开放任务失败不进回归集**(没有可断言的 expected)。

**第三步(治理,持续按事件触发):**

8. **MEMORY.md git commit hook**(不是一行能完事,给完整脚本落点)。在 `hermes-home/memories/` 的 git hook(或 one-creator 仓的 `pre-commit`/`post-commit`,视 MEMORY 落在哪个 repo)挂 `team/eval/anchor-diff.sh`:
   ```bash
   #!/usr/bin/env bash
   # team/eval/anchor-diff.sh — 事件触发的锚点回归差分
   set -euo pipefail
   cd "$(dirname "$0")"
   PREV=eval-anchor-last.json          # 上次 anchor 分数的存储位置(就在 eval 目录)
   npx promptfoo@latest eval -c promptfooconfig.anchor.yaml -o anchor-results.json >/dev/null
   #  ^ anchor 用自己的 config:providers 同 router_provider.py,tests: file://anchor/anchor.csv
   #    (promptfoo 的 tests 写死在 config 里,所以 anchor 需独立 config 文件,不能靠 --tests 覆盖语义)
   CUR=$(python3 summarize.py anchor-results.json /dev/stdout | grep -oE '[0-9]+/[0-9]+' | head -1)
   if [ -f "$PREV" ]; then
       OLD=$(cat "$PREV")
       [ "$CUR" != "$OLD" ] && echo "⚠️ ANCHOR DRIFT: $OLD -> $CUR (MEMORY/model 变更后退步?人工看)"
   fi
   echo "$CUR" > "$PREV"               # 存本次分数供下次比较
   ```
   要点(消除"一行 hook 不足"):① anchor 集**需自己的 `promptfooconfig.anchor.yaml`**(promptfoo `tests:` 写死在 config,`golden.csv` 与 `anchor.csv` 用不同 config 文件区分,**不靠 `--tests` 覆盖**);② **上次分数存 `eval-anchor-last.json`** 供比较;③ 差分逻辑在脚本里,hook 只调脚本。

---

## 8. 风险、反模式与不要做什么

**明确该拒绝的华丽方案:**

1. **❌ 自托管 Langfuse/Opik/Phoenix 常驻平台** — 为日产个位数 trace 的系统养一套 Postgres+ClickHouse+Redis,运维成本 > 被观测系统;撞 `check-disk-before-fanout` 磁盘血泪 + `chat-graph 抢端口` 教训。需要看 token/成本时 grep runlog。

2. **❌ 本地 Lynx judge 模型 / Ragas 全栈** — 记忆是 ~12-26 条 git 文本人眼可读;且 MEMORY.md 是整段注入非 RAG 检索,套 Ragas 要先伪 RAG 化架构,本末倒置。

3. **❌ 月度 Cohen κ 校准 + 200-500 条 gold-set + 季度刷新** — 单人无 inter-rater(同源偏差),分母不存在,是注定欠债的排期纪律。改事件触发的随手抽查(G3)。

4. **❌ 23×23 代价矩阵 / risk-coverage / AURC / PGR / macro-F1 全套** — 529 死格,被测还是 proxy,defer 由 roster `autonomy` + 7 硬门静态决定(配置不是预测)。

5. **❌ pass^k 全量重跑 / SWE-Effi 四套 AUC / CMI 逐条留一审计** — 带记忆系统非 i.i.d.,概率解释失效;长尾单人凑不齐样本;为省钱而烧 OAuth 额度的反模式(见 `oauth-haiku-shim-caused-account-ban`);记忆条目相互引用不满足留一可加性。

6. **❌ PSI/KL/embedding 连续漂移监控 + Evidently 周期报告** — 漂移源可 git 打点,n<100 统计失效,拿连续监控解离散事件。

7. **❌ cascade 自建路由层(RouteLLM/FrugalGPT/GATEKEEPER isotonic 校准)** — 单引擎订阅制下省的 token≈0,违 glue-only;模型分层用手工规则即可。

8. **❌ block-on-regression 确定性 CI 门** — 对设计上就会随记忆漂移的系统设确定性回归门,必然 flaky,最终被关掉,留维护债。改「只看有没有新红」的粗回归(§7 第 8 步是告警不是 block)。

9. **❌ 把 OTel 全链路埋点当复利点** — 当前连一处消费者都没有;投机性基础设施。等真出现「第二个消费者要吃同一份 trace」再建。

10. **❌ 单一指标当优化 KPI** — 永远只优化「指标对 + 北极星不背离(>10pp 即冻结)」。最危险的是 agent 自己能刷的门(测试绿/judge 分/自治解锁),门后永久挂 20% 人工抽检。

11. **❌ 把写操作派给 cto** — cto `hand: none` / dispatcher-only,无 write/exec;任何"cto 改 summarize / 标记召回 / 加字段"都是架构违例,改派 dev/qa/architect。

**反模式总结(一句话)**:用「成本最优」「动态衡量」的名义,把一个换真 router(§6.0)+ 扩 golden + 加一条记忆断言 + 旁路 cost 字段就能解决的现阶段问题,过度升级成一套生产级、需要被维护和被评估的评估子系统。

---

## 9. 参考文献汇总(按主题分组,去重;2026-编号一手论文标 [未核实])

**Agentic benchmark 与 execution-based 评测**
- AgentBench (ICLR 2024) — https://arxiv.org/abs/2308.03688
- AgentBoard (NeurIPS 2024) — https://arxiv.org/abs/2401.13178
- τ-bench (pass^k, DB 终态校验) — https://arxiv.org/abs/2406.12045
- SWE-bench Verified — https://openai.com/index/introducing-swe-bench-verified/
- WebArena — https://arxiv.org/abs/2307.13854
- MultiAgentBench / MARBLE (ACL 2025) — https://arxiv.org/abs/2503.01935
- ABC: Best Practices for Rigorous Agentic Benchmarks (NeurIPS 2025) — https://arxiv.org/abs/2507.02825

**评估方法论与 LLM-as-judge**
- Evaluation & Benchmarking of LLM Agents: A Survey — https://arxiv.org/html/2507.21504v1
- A Survey on LLM-as-a-Judge — https://arxiv.org/html/2411.15594v6
- No Free Labels — https://arxiv.org/html/2503.05061v1
- Empirical Study of LLM-as-a-Judge Design Choices — https://arxiv.org/html/2506.13639v1
- G-Eval — https://arxiv.org/abs/2303.16634
- Judging the Judges: Bias Mitigation **[未核实·2604编号]** — https://arxiv.org/html/2604.23178v1
- JudgeBench (ICLR 2025) — https://arxiv.org/abs/2410.12784
- Self-Preference Bias — https://arxiv.org/html/2410.21819v2

**成本与效率**
- AI Agents That Matter — https://arxiv.org/abs/2407.01502
- Holistic Agent Leaderboard (HAL) — https://arxiv.org/abs/2510.11977
- SWE-Effi — https://arxiv.org/abs/2509.09853
- FrugalGPT — https://arxiv.org/abs/2305.05176
- RouteLLM — https://github.com/lm-sys/RouteLLM
- Budget-Aware Tool-Use (BATS) **[未核实·2511编号]** — https://arxiv.org/html/2511.17006v1

**多 agent 编排与切分**
- Anthropic: multi-agent research system — https://www.anthropic.com/engineering/multi-agent-research-system
- Cognition: Don't Build Multi-Agents — https://cognition.ai/blog/dont-build-multi-agents
- LangChain: when to build multi-agent — https://www.langchain.com/blog/how-and-when-to-build-multi-agent-systems
- MAST (Why Do Multi-Agent LLM Systems Fail?) — https://arxiv.org/abs/2503.13657
- Google: Towards a Science of Scaling Agent Systems — https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/

**可观测/评估工具**
- promptfoo (red team agents) — https://www.promptfoo.dev/docs/red-team/agents/
- promptfoo GitHub Action — https://www.promptfoo.dev/docs/integrations/github-action/
- Langfuse (vs Phoenix/Arize) — https://langfuse.com/faq/all/best-phoenix-arize-alternatives
- Opik — https://github.com/comet-ml/opik
- Ragas agentic metrics — https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/agents/
- Patronus Lynx — https://www.patronus.ai/blog/lynx-state-of-the-art-open-source-hallucination-detection-model

**动态/在线/持续评估**
- EDDO (Evaluation-Driven Dev & Ops) — https://arxiv.org/html/2411.13768v3
- (Why) Is My Prompt Getting Worse? — https://arxiv.org/abs/2311.11123
- A Survey on Evaluation of LLM-based Agents — https://arxiv.org/html/2503.16416v2
- Evidently: data drift — https://www.evidentlyai.com/ml-in-production/data-drift
- Shadow Testing LLMs — https://scc-comets.com/continuous-evaluation-in-production-shadow-testing-large-language-models

**记忆与上下文评估**
- LongMemEval — https://arxiv.org/abs/2410.10813
- MemoryAgentBench — https://github.com/HUST-AI-HYZ/MemoryAgentBench
- Memory survey incl. MemoryArena **[未核实·2603编号]** — https://arxiv.org/html/2603.07670v1
- Causal Memory Intervention (CMI) **[未核实·2605编号]** — https://arxiv.org/html/2605.17641
- Unintentional Cross-User Contamination (UCC) **[未核实·2604编号]** — https://arxiv.org/html/2604.01350v1
- Memory Transfer Learning (insight vs trajectory) **[未核实·2604编号]** — https://arxiv.org/html/2604.14004v1
- Lost in the Middle — https://arxiv.org/abs/2307.03172
- Context Rot (Chroma) — https://www.trychroma.com/research/context-rot
- Mem0 — https://arxiv.org/abs/2504.19413

**路由/任务分配**
- RouterBench — https://arxiv.org/abs/2403.12031
- RouteLLM (PGR/APGR/CPT) — https://arxiv.org/pdf/2406.18665
- RouterEval (rare-query recall) — https://arxiv.org/abs/2503.10657
- Cost-Sensitive Evaluation (TCC/WA) **[未核实·2510编号]** — https://arxiv.org/html/2510.22016
- Calibrated Learning to Defer (ICML 2022) — https://proceedings.mlr.press/v162/verma22c/verma22c.pdf
- CheckList (ACL 2020) — https://aclanthology.org/2020.acl-main.442/

**元评估与统计严谨**
- Applying Statistics to LLM Evaluations (C. Wolfe) — https://cameronrwolfe.substack.com/p/stats-llm-evals
- Benchmark Contamination Survey — https://arxiv.org/html/2502.17521v2
- The Necessity of Setting Temperature in LLM-as-a-Judge **[未核实·2603编号]** — https://arxiv.org/html/2603.28304v1
- Goodhart's Law in AI Leaderboards (Collinear) — https://blog.collinear.ai/p/gaming-the-system-goodharts-law-exemplified-in-ai-leaderboard-controversy

---

**本报告引用的真实文件锚点(行级)**:
- `team/eval/router_provider.py` — `SIGNALS` 表 + `_route()` 末行 `return "cto"`(fallthrough sink,稀有角色召回失败真机理);头注释要求 swap 真 router。
- `team/eval/summarize.py` — `main()` 末尾 `json.dump(out, open(dst,"w",...))` **全量覆盖**;不 import os/hashlib/subprocess(三元组需新增依赖)。
- `team/eval/eval-summary.json` — 真实字段 `generated`/`engine`/`provider`/`sample`(**无 `date`**);`sample:true` 标当前是 baseline。
- `team/eval/golden.csv` — 21 行;实测 4 条 false:`researcher→architect`、`market-researcher→mongolist`、`social-media→content-writer`、`growth→designer`(17/21=81%)。
- `team/eval/promptfooconfig.yaml` — `defaultTest.assert: type: equals`(当前零 judge 依赖);`tests: file://golden.csv`(写死,anchor 需独立 config)。
- `team/core/roster.yaml` — cto `hand:none`/`spawn:orchestrator`;architect/dev/qa/security `autonomy:autonomous`、`hand:claude-code`(默认);8 core / 15 optional;autonomy 变更靠 `git log`。
- `team/routing.md` — 任务信号→角色表 + 「未知 assignee 被 dispatcher 静默丢弃」+ 7 类人工门 + human-only 角色。
- `docs/hitl-governance.md` — L0→L4 棘轮;`greenlightRequiredFor:[merge,push,destructive,spend,external-send,credential-change,stack-change]`(7 硬门 L75);17% FNR(L60);cto dispatcher-only / worker 回 STATUS/RESULT/CREATED/SUMMARY/ISSUES(L90)。
- `vendor/hermes-agent/hermes_cli/kanban_db.py` — `tasks.result TEXT`(L934)、`task_runs`(L1016-1022,status 枚举)、`_add_column_if_missing`(L1506-1528)、`_canonical_assignee`(L1986);dispatcher 入口 `hermes kanban daemon`(systemd unit 已标 DEPRECATED 改 gateway 内嵌)。
- `hermes-home/plugins/runlog-export/__init__.py` — `on_session_end` 把整段转录写 `memories/runlogs/`(per-message role + tool_call 名 + tool result;无 assignee/handoff/gate 字段;不读 eval 目录)。
- 两个 MEMORY.md:`hermes-home/memories/MEMORY.md`(12 行,被注入 Hermes、影响 team——三元组哈希此文件)vs `~/.claude/projects/.../memory/MEMORY.md`(26 行,CC 手 auto-memory)。
- `CLAUDE.md` — glue-only + 联邦记忆(指针非仓库)+ 三层(实例/profile/workspace)原则。