> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../../design/`](../../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 1:N 调研合成 + 对抗评审。

# 1:N 建模 — 业界研究 + 草稿综合 + 对抗评审(WF1)

> 来源:workflow `oc-1n-modeling`(7 agent / 49 万 token)。5 路并行业界研究 → 草稿综合 → 对抗评审。
> ⚠️ 本文件的 Hermes 论断部分来自**源码猜读**,已被 [hermes-official-capability-map.md](hermes-official-capability-map.md)(官方文档)校准;草稿综合已被 [README.md](README.md)(最终模型)取代。**保留此文件是为了研究可追溯 + 对抗评审的价值**(评审抓到的真问题已并入 README 的修正)。

## 5 路研究 takeaway

1. **hermes-substrate**:Hermes 原生给了 1:N 大半骨架(共享看板单写者 + decompose 按 description 路由 + build_worker_context 交接 + MCP 执行器正交 + 两层记忆 + out-of-band 学习回路);三缺口=学习闭环默认不收 N 手经验(skip_memory)、执行器假设同质(无能力矩阵)、skill 未正交。
2. **meta-orchestration**:业界对「一脑 N 工具、能力重叠选谁」收敛到三件套——tool-RAG 检索候选 + 分层 division→hand 路由 + **history-aware 打分**(用成功历史而非纯描述,字面就是 OC「脑持有我用每个工具的记忆」);OC 纯描述路由已被自身 eval + 业界双重证伪。
3. **skill-team-harvest**:OC 已有半条能力累积引擎(cron 刷新 + advisor 图谱 + reference/ 纪律);缺前端 harvest(扫 registry/marketplace.json/agentskills.io)+ 中段 eval 安全门(实测 36% skill 带注入)。〔★被官方文档校准:harvest/扫描/治理 Hermes 原生都有,见 README〕
4. **tool-driving-tiers**:把「4 层手 + 7 类载体」统一成『工具能力注册表 + 5 层自动度阶梯(MCP-native→CLI-wrap→API/SDK→computer-use/桥→memory-only)』,每工具一条带 downgrade 链的 driver ladder,identity_class(cookie 冒充红线)优先于 driver_layer。
5. **federated-memory**:北极星记忆复利那半,OC 已有两根 scope 轴 + reflux 闭环;缺第三根正交轴——per-TOOL procedural 记忆(plain-md+git 可移植,选中手时注入 + 投影成各工具本地 dotfile)。〔★评审质疑第三轴伪正交;官方校准=可经 context-file/MemoryProvider 实现,见 README〕

## 对抗评审(最有价值的部分,已并入 README 修正)

### 最强反对意见
1. **route-rank 接缝是虚构的**:vendor `kanban_decompose.py` 事实=decompose 是**单次 aux-LLM 调用同时做拆+按 description 派**,路由就是 decompose 本身。「前插一层」不存在,真做要 patch vendor prompt 构造或后置重写 assignee——动摇映射表「✅纯复用 decompose」那行。〔修法:history 信号作**候选加权注入** decompose 的 prompt 上下文(数据注入非新控制流);或换 kanban_decomposer aux model slot。〕
2. **capability-engine 是风险收益比最差且与北极星弱相关**:harvest+mcp-scan+LLM-judge+混淆矩阵+license+provenance 是四五个子系统,而 N 现在个位数。在无需求压力时造最重的轮子,违 glue-only。LLM-judge 判注入误负风险高。〔修法:砍到只剩 harvest 脚本+人审;★官方校准:Hermes 原生有 skill 扫描器+trust 分级+tap/hub,连 harvest 都不用自建。〕
3. **TOOL 记忆第三轴可能伪正交**:「CC headless OAuth 过期」属 TOOL 还是 GLOBAL?写入路由靠 LLM 分类,而模型自己证明 LLM 分类不可靠;错分→污染。〔修法:只做读路径(按 roster 注入 scope 收窄),写仍默认 project + 确定性规则(绑 tool endpoint→TOOL),不引入新 LLM 分类失败面。〕
4. **identity 红线无法被 LLM 路由真正 enforce**:route-rank/decompose 都是 LLM,没有硬约束保证「绝不把小红书派给 a-cu」。封号不可逆(oauth-shim 已害账号被 ban 一次)。〔修法:**确定性硬门**——在派卡/spawn 的确定性代码路径加 assert,命中红线 tool 且目标层<5 直接拒绝降级,不经 LLM。★官方校准:挂 pre_tool_call hook(可 BLOCK)。〕
5. **65-70%<门归因可能错**:MEMORY 写真因=角色设计重叠(gtm/researcher),非缺历史。先上 route-rank 是给设计债打止疼针;history re-ranker 在两个语义等价座位间照样瞎选。〔修法:先用 checkup 混淆矩阵做角色去重(零代码)单独跑 gate,坐实「角色可分」前提再评估 route-rank。〕
6. **reflux 喂 USER.md 会反向污染用户模型**:Hermes 把 cron/subagent 设 skip_memory 是刻意防 user-representation 污染;reflux 绕过它把 N 手执行摘要当「用户的话」喂用户表征,语义错配。〔修法:reflux 只喂 background_review 的 skill 蒸馏(造可移植 SKILL.md),用户模型深化交 Honcho/人交互。〕

### 失效模式
路由接缝虚构(patch vendor 维护债)· 归因错误(先 route-rank 不先角色去重)· 红线 enforcement 纸面纪律 · 记忆污染(reflux 喂 USER.md)· 三轴 LLM 分类失败 · 安全门 LLM-judge 误负 · procedural 记忆过时固化。

### 锁死风险
route-rank 长进 vendor fork 不可移植 · TOOL slug 绑 transport 则换接入层断链(应绑稳定工具身份)· catalog provenance sha 维护不严滑向吞并 · reflux 把手经验和用户画像纠缠难拆 · 注入逻辑硬编码非数据驱动。

### 使命契合度
高且诚实。**最强部分**=不锁死底座选择(plain-md+git 拒 Letta/Mem0 DB、拒 CrewAI/AutoGen 只抄模式、协议三角 adapter 墙)。三处张力:① route-rank 实际要 patch vendor 比声称重;② capability-engine 时序错(N 个位数时造最重轮子);③ reflux 喂用户模型语义错配+数据锁死。修正后达优秀。

### Cut list(砍/推迟)
- 砍 capability-engine 自动 EVAL 安全门(mcp-scan+LLM-judge),N 个位数全人工审。〔★官方:骑原生扫描器〕
- 砍/推迟 reflux 喂 USER.md;只喂 skill 蒸馏。
- 砍 TOOL 记忆写路径 LLM 三轴分类;只保读路径 scope 注入。
- 砍 route-rank「decompose 前独立阶段」叙事,改候选加权注入。
- 推迟运行时自动升降级、Honcho 并发深化、tool-RAG 向量索引(BM25/描述够用到 N 撞墙)。

### Do-first(最高杠杆小工程)
1. **identity 红线确定性硬门**(pre_tool_call/派卡处 assert,不靠 LLM)——封号不可逆,ROI 最高、工程量极小。
2. **角色去重**(checkup 混淆矩阵,零新代码)再跑 gate——可能省掉大部分 route-rank 工程。
3. **TOOL 记忆读路径**(memory_tools 加 scope,slug 绑稳定工具身份,roster/persona 注入时按手收窄)——纯扩字段、避开写路径分类失败面。

### Verdict
**批准方向,重排执行**,不要照搬阶段图。核心诊断已核实正确(memory 缺 TOOL 轴 / 路由是纯描述单 LLM / capability cron 只刷新已声明 / reflux 已 live)。三处必先修:route-rank 不是干净接缝(先角色去重)· 红线必须硬门 · 砍 capability-engine 安全门 + reflux 别喂用户模型。关键文件:`brain-mcp/memory_tools.py`、`brain-mcp/reflux.py`、`team/tools.yaml`、`team/core/roster.yaml`、`vendor/hermes-agent/hermes_cli/kanban_decompose.py`。
